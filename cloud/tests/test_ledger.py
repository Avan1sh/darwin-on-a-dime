import json
import random
import threading
import time
import unittest
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from unittest.mock import patch

import boto3
import jsonschema
from botocore.exceptions import ClientError, EndpointConnectionError, ReadTimeoutError
from moto import mock_aws

from cloud import check_models, prices
from cloud.ledger import AlreadyExists, CannotAfford, Ledger, MoneyOnHold, RunStopped, create_table
from cloud.metered import CallModel, ModelFailed, most_input_tokens

DOLLAR = 10**12
SCHEMA = json.loads((Path(__file__).parents[2] / "contracts/ledger_entry.schema.json").read_text())
NOTHING = {"input_tokens": 0, "output_tokens": 0, "billed_ms": 0}
GENOME = {"model": "nova-micro", "max_output_tokens": 200}


class OneAtATime:
    """DynamoDB runs transactions as if one at a time. The simulator needs a lock for that."""

    def __init__(self, client):
        self.client, self.lock, self.exceptions = client, threading.Lock(), client.exceptions

    def __getattr__(self, name):
        def call(**request):
            with self.lock:
                return getattr(self.client, name)(**request)

        return call


class BadNetwork:
    """Passes requests on, but `fault(number, name)` can break any of them.

    It returns None, "refused" (throttled), "not sent" or "no answer", which means that the
    change was made and the reply was lost. It can also raise, as if the worker died.
    """

    def __init__(self, client, fault):
        self.client, self.fault, self.exceptions, self.count = client, fault, client.exceptions, 0

    def __getattr__(self, name):
        def call(**request):
            self.count += 1
            fault = self.fault(self.count, name)
            if fault == "refused":
                raise ClientError({"Error": {"Code": "ThrottlingException", "Message": ""}}, name)
            if fault == "not sent":
                raise EndpointConnectionError(endpoint_url="x")
            try:
                return getattr(self.client, name)(**request)
            finally:
                if fault == "no answer":
                    raise ReadTimeoutError(endpoint_url="x")

        return call


class WorkerDied(BaseException):
    pass


class FakeBedrock:
    """Plays back a list of replies and errors."""

    def __init__(self, *script):
        self.script, self.requests = list(script), []

    def converse(self, **request):
        self.requests.append(request)
        step = self.script.pop(0)
        if isinstance(step, Exception):
            raise step
        text, tokens_in, tokens_out = step
        content = [{"reasoningContent": {"reasoningText": {"text": "hmm"}}}, {"text": text}]
        return {
            "output": {"message": {"content": content}},
            "usage": {"inputTokens": tokens_in, "outputTokens": tokens_out},
        }


def refused(code):
    return ClientError({"Error": {"Code": code, "Message": ""}}, "Converse")


class LedgerCase(unittest.TestCase):
    def setUp(self):
        mock = mock_aws()
        mock.start()
        self.addCleanup(mock.stop)
        client = boto3.client(
            "dynamodb", region_name="us-east-1", aws_access_key_id="test", aws_secret_access_key="test"
        )
        create_table(client, "ledger")
        self.client = OneAtATime(client)
        self.ledger = self.new_run("r1", limit=1000)

    def new_run(self, run_id, limit):
        ledger = Ledger(self.client, "ledger", run_id, sleep=lambda seconds: None)
        ledger.open_run(limit)
        return ledger


class LedgerTests(LedgerCase):
    def test_money_moves_from_reserve_to_settle_to_finish(self):
        self.ledger.open_agent("a", 500)
        job = self.ledger.open_job("a", "i1")
        job.reserve(50)  # compute
        job.reserve(100)  # model call
        self.assertEqual(self.ledger.agent("a"), self.ledger.agent("a") | {"available": 350, "held": 150})
        job.settle(100, 30)
        entry = job.finish(20, 70, 0, NOTHING)
        jsonschema.validate(entry, SCHEMA)
        self.assertEqual((entry["model_cost_pusd"], entry["balance_after_pusd"]), (30, 520))
        self.assertEqual(self.ledger.agent("a"), self.ledger.agent("a") | {"available": 520, "held": 0})
        # The reward does not give the run more real money to spend.
        self.assertEqual(self.ledger.run(), self.ledger.run() | {"unspent": 950, "held": 0})

    def test_an_agent_that_cannot_pay_goes_bankrupt_and_stays_bankrupt(self):
        self.ledger.open_agent("a", 100)
        job = self.ledger.open_job("a", "i1")
        with self.assertRaises(CannotAfford):
            job.reserve(101)
        with self.assertRaises(CannotAfford):
            job.reserve(1)
        self.assertEqual(job.finish(0, 0, 0, NOTHING)["status"], "bankrupt")
        self.assertEqual(self.ledger.run()["unspent"], 1000)

    def test_money_held_by_another_job_does_not_bankrupt(self):
        self.ledger.open_agent("a", 100)
        first, second = self.ledger.open_job("a", "i1"), self.ledger.open_job("a", "i2")
        first.reserve(80)
        with self.assertRaises(MoneyOnHold):
            second.reserve(80)
        first.settle(80, 10)
        second.reserve(80)
        self.assertEqual(self.ledger.agent("a")["status"], "alive")

    def test_a_job_cannot_wait_for_money_it_holds_itself(self):
        self.ledger.open_agent("a", 100)
        job = self.ledger.open_job("a", "i1")
        job.reserve(80)
        with self.assertRaises(CannotAfford):
            job.reserve(80)

    def test_the_limit_and_the_stop_button_blame_no_agent(self):
        self.ledger.open_agent("a", 5000)
        job = self.ledger.open_job("a", "i1")
        with self.assertRaises(RunStopped):
            job.reserve(1001)
        job.reserve(100)
        self.ledger.stop()
        with self.assertRaises(RunStopped):
            job.reserve(1)
        job.settle(100, 40)  # a call that was already made is still charged
        self.assertEqual(self.ledger.run()["unspent"], 960)
        self.assertEqual(self.ledger.agent("a")["status"], "alive")

    def test_nothing_is_paid_twice(self):
        self.ledger.open_agent("a", 500)
        job = self.ledger.open_job("a", "i1")
        for again in (lambda: self.ledger.open_job("a", "i1"), lambda: self.ledger.open_agent("a", 9)):
            with self.assertRaises(AlreadyExists):
                again()
        job.reserve(100)
        job.settle(100, 10)
        with self.assertRaises(ValueError):
            job.settle(100, 10)
        job.finish(5, 20, 0, NOTHING)
        for again in (lambda: job.finish(5, 20, 0, NOTHING), lambda: job.reserve(1)):
            with self.assertRaises(ValueError):
                again()
        self.assertEqual(self.ledger.agent("a")["available"], 505)

    def test_a_paused_job_goes_on_and_gets_one_entry_for_all_its_tries(self):
        self.ledger.open_agent("a", 500)
        used = {"input_tokens": 9, "output_tokens": 2, "billed_ms": 100}
        for close in ("pause", "finish"):
            job = self.ledger.open_job("a", "i1")
            job.reserve(100)
            job.settle(100, 30)
            job.reserve(10)
            entry = job.pause(4, used) if close == "pause" else job.finish(4, 50, 0, used, correct=True)
        self.assertEqual((entry["model_cost_pusd"], entry["compute_cost_pusd"]), (60, 8))
        self.assertEqual(entry["balance_after_pusd"], 500 - 68 + 50)
        self.assertEqual(job.totals, job.totals | {"input_tokens": 18, "output_tokens": 4, "billed_ms": 200})
        self.assertEqual(self.ledger.run(), self.ledger.run() | {"unspent": 932, "held": 0})
        with self.assertRaises(AlreadyExists):
            self.ledger.open_job("a", "i1")

    def test_a_penalty_can_bankrupt_an_agent_but_spends_no_real_money(self):
        self.ledger.open_agent("a", 100)
        first, second = self.ledger.open_job("a", "i1"), self.ledger.open_job("a", "i2")
        entry = first.finish(10, 0, 300, NOTHING)
        jsonschema.validate(entry, SCHEMA)
        self.assertEqual((entry["penalty_pusd"], entry["balance_after_pusd"], entry["status"]), (300, -210, "alive"))
        self.assertEqual(self.ledger.run()["unspent"], 990)
        with self.assertRaises(CannotAfford):
            second.reserve(1)
        self.assertEqual(self.ledger.agent("a")["status"], "bankrupt")

    def test_the_agent_s_totals_explain_its_balance(self):
        self.ledger.open_agent("a", 500)
        job = self.ledger.open_job("a", "i1")
        job.reserve(100)
        job.settle(100, 30)
        job.finish(5, 40, 0, NOTHING)
        self.ledger.open_job("a", "i2").finish(6, 0, 120, NOTHING)
        agent = self.ledger.agent("a")
        totals = {"model_cost": 30, "compute_cost": 11, "rewards": 40, "penalties": 120}
        self.assertEqual(agent, agent | totals | {"available": 500 - 30 - 11 + 40 - 120, "held": 0})
        self.assertEqual(agent["holds"], {})


class BadNetworkTests(LedgerCase):
    """One job with two model calls costs 20 + 30 + 7, earns 90 and loses 10, whatever the network does."""

    def play(self, run_id, fault):
        ledger = self.new_run(run_id, 1000)
        ledger.open_agent("a", 500)
        ledger.client = BadNetwork(self.client, fault)
        paid = 0
        try:
            job = ledger.open_job("a", "i1")
            job.reserve(50)
            for cost in (20, 30):
                job.reserve(100)
                paid += cost  # the model has run, so AWS will bill this
                job.settle(100, cost)
            return ledger, paid, job.finish(7, 90, 10, NOTHING)
        except WorkerDied:
            return ledger, paid, None
        finally:
            ledger.client = self.client

    def requests_in_a_job(self):
        seen = []
        self.play("count", lambda number, name: seen.append(name))
        return len(seen)

    def test_any_single_fault_changes_nothing_for_the_agent(self):
        requests = self.requests_in_a_job()
        for fault in ("refused", "not sent", "no answer"):
            for broken in range(1, requests + 1):
                with self.subTest(fault, broken=broken), patch("builtins.print"):
                    run_id = f"{fault} {broken}"
                    ledger, _, entry = self.play(run_id, lambda number, name: fault if number == broken else None)
                    agent, run = ledger.agent("a"), ledger.run()
                    self.assertEqual((agent["available"], agent["held"], agent["holds"]), (523, 0, {}))
                    self.assertEqual((entry["model_cost_pusd"], entry["balance_after_pusd"]), (50, 523))
                    self.assertEqual(ledger._read("job#a#i1")["state"], "finished")
                    # The run may keep some money aside, but never forgets a cost.
                    self.assertEqual(run["unspent"] + run["held"], 1000 - 57)
                    self.assertGreaterEqual(run["held"], 0)
                    if fault != "no answer":
                        self.assertEqual(run["held"], 0)

    def test_a_worker_that_dies_at_any_point_never_frees_money_that_was_spent(self):
        for moment in range(1, self.requests_in_a_job() + 1):
            for reached in (False, True):  # did the last request still arrive?
                with self.subTest(moment=moment, reached=reached):

                    def die(number, name):
                        if number == moment + reached:
                            raise WorkerDied

                    ledger, paid, _ = self.play(f"{moment} {reached}", die)
                    agent, run = ledger.agent("a"), ledger.run()
                    self.assertLessEqual(run["unspent"], 1000 - paid)
                    self.assertLessEqual(agent["available"], 500 - paid + agent["rewards"] - agent["penalties"])
                    self.assertEqual(agent["held"], sum(agent["holds"].values()))
                    self.assertEqual(
                        agent["available"] + agent["held"],
                        500 - agent["model_cost"] - agent["compute_cost"] + agent["rewards"] - agent["penalties"],
                    )

    def test_opening_twice_because_of_the_network_is_not_a_second_job(self):
        self.ledger.open_agent("a", 500)
        self.ledger.client = BadNetwork(self.client, lambda number, name: "no answer" if number == 1 else None)
        self.ledger.open_job("a", "i1")
        with self.assertRaises(AlreadyExists):
            self.ledger.open_job("a", "i1")

    def test_a_paused_job_is_reopened_once_when_the_answer_is_lost(self):
        self.ledger.open_agent("a", 500)
        self.ledger.open_job("a", "i1").pause(4, NOTHING)
        # Request 1 is refused because the job exists, 2 reads it, and 3 reopens it.
        self.ledger.client = BadNetwork(self.client, lambda number, name: "no answer" if number == 3 else None)
        self.assertEqual(self.ledger.open_job("a", "i1").totals["compute_cost"], 4)
        with self.assertRaises(AlreadyExists):
            self.ledger.open_job("a", "i1")


class ManyJobsAtOnceTests(LedgerCase):
    def test_jobs_of_one_agent_that_end_together_are_all_saved(self):
        class OverANetwork(OneAtATime):
            """Takes a few milliseconds, so jobs read a balance before others change it."""

            def __getattr__(self, name):
                call = super().__getattr__(name)

                def slow(**request):
                    time.sleep(0.005)
                    return call(**request)

                return slow

        count = 30
        ledger = Ledger(OverANetwork(self.client.client), "ledger", "r1")
        ledger.open_agent("a", 500)
        jobs = [ledger.open_job("a", str(number)) for number in range(count)]
        for job in jobs:
            job.reserve(10)
        together = threading.Barrier(count)

        def finish(job):
            together.wait()
            return job.finish(1, 5, 0, NOTHING)

        with ThreadPoolExecutor(count) as pool:
            entries = list(pool.map(finish, jobs))
        agent = ledger.agent("a")
        self.assertEqual((agent["available"], agent["held"]), (500 + count * 4, 0))
        # Every job saw a different balance, so none overwrote another.
        self.assertEqual(sorted(e["balance_after_pusd"] for e in entries), [504 + 4 * n for n in range(count)])


class CallModelTests(LedgerCase):
    def setUp(self):
        super().setUp()
        self.ledger = self.new_run("r2", limit=DOLLAR)
        self.ledger.open_agent("a", DOLLAR // 100)
        self.job = self.ledger.open_job("a", "i1")

    def caller(self, *script):
        self.bedrock = FakeBedrock(*script)
        return CallModel(self.bedrock, self.job, GENOME, sleep=lambda seconds: None)

    def spent(self):
        agent = self.ledger.agent("a")
        self.assertEqual(agent["held"], 0)
        return DOLLAR // 100 - agent["available"]

    def test_a_call_is_charged_its_real_tokens(self):
        call_model = self.caller(("ready", 1200, 150), ("again", 100, 10))
        self.assertEqual(call_model("Read this"), "ready")
        self.assertEqual(self.spent(), 1200 * 35_000 + 150 * 140_000)
        call_model("Check this")
        self.assertEqual((call_model.input_tokens, call_model.output_tokens), (1300, 160))
        self.assertEqual(self.bedrock.requests[0]["modelId"], "amazon.nova-micro-v1:0")
        self.assertEqual(self.bedrock.requests[0]["inferenceConfig"]["maxTokens"], 200)

    def test_a_busy_model_is_tried_again_and_charged_once(self):
        busy = refused("ThrottlingException")
        self.assertEqual(self.caller(busy, busy, ("ready", 10, 2))("Hi"), "ready")
        self.assertEqual(self.spent(), 10 * 35_000 + 2 * 140_000)

    def test_a_refused_call_is_free(self):
        with self.assertRaises(ModelFailed):
            self.caller(refused("AccessDeniedException"))("Hi")
        self.assertEqual((self.spent(), len(self.bedrock.requests)), (0, 1))

    def test_a_call_that_may_have_run_is_charged_in_full(self):
        most = prices.model_cost("nova-micro", most_input_tokens("Hi"), 200)
        for number, code in enumerate(("ModelTimeoutException", "InternalServerException", "SomethingNew"), 1):
            with self.assertRaises(ModelFailed):
                self.caller(refused(code))("Hi")
            self.assertEqual((self.spent(), len(self.bedrock.requests)), (number * most, 1))

    def test_a_broken_connection_is_charged_in_full_and_not_repeated(self):
        with self.assertRaises(ModelFailed):
            self.caller(ReadTimeoutError(endpoint_url="x"))("Hi")
        self.assertEqual(self.spent(), prices.model_cost("nova-micro", most_input_tokens("Hi"), 200))
        self.assertEqual(len(self.bedrock.requests), 1)

    def test_a_poor_agent_never_reaches_the_model(self):
        self.ledger.open_agent("poor", 1)
        self.job = self.ledger.open_job("poor", "i1")
        with self.assertRaises(CannotAfford):
            self.caller()("Hi")
        self.assertEqual(self.bedrock.requests, [])

    def test_a_run_of_parallel_jobs_stops_at_five_cents(self):
        limit = DOLLAR // 20
        ledger = self.new_run("r3", limit)
        genome = {"model": "nova-2-lite", "max_output_tokens": 300}
        for agent in range(8):
            ledger.open_agent(str(agent), DOLLAR)
        compute = prices.compute_cost(512, 6000)
        real_bill, bill_lock, entries = [0], threading.Lock(), []

        class Bedrock:
            def converse(self, **request):
                tokens = random.randint(800, 1400), random.randint(50, 300)
                with bill_lock:
                    real_bill[0] += prices.model_cost("nova-2-lite", *tokens)
                return FakeBedrock(("{}", *tokens)).converse()

        def work(number):
            job = ledger.open_job(str(number % 8), str(number))
            try:
                job.reserve(compute)
                CallModel(Bedrock(), job, genome, sleep=lambda seconds: None)("x" * 1500)
            except (RunStopped, MoneyOnHold) as stopped:
                job.finish(0, 0, 0, NOTHING)
                return type(stopped)
            entries.append(job.finish(prices.compute_cost(512, 2000), 0, 0, NOTHING))

        with ThreadPoolExecutor(8) as pool:
            list(pool.map(work, range(120)))
        # Parallel jobs may all end up waiting for each other's money near the limit.
        # One job at a time never waits, so this always reaches the limit itself.
        number = 120
        while work(number) is not RunStopped:
            number += 1
        spent = sum(e["model_cost_pusd"] + e["compute_cost_pusd"] for e in entries)
        run = ledger.run()
        self.assertEqual((run["held"], limit - run["unspent"]), (0, spent))
        self.assertEqual(sum(e["model_cost_pusd"] for e in entries), real_bill[0])
        self.assertLessEqual(spent, limit)
        self.assertGreater(spent, limit * 0.9)


class PriceTests(unittest.TestCase):
    def test_the_plan_s_example_job(self):
        # docs/PLAN.md: 1,200 tokens in, 150 out, 2 s on 512 MB costs $0.44 for 5,760 jobs.
        job = prices.model_cost("nova-micro", 1200, 150) + prices.compute_cost(512, 2000)
        self.assertEqual(round(5760 * job / DOLLAR, 2), 0.44)

    def test_the_model_check_uses_the_same_prices(self):
        # check_models.py is a single file for CloudShell, so it carries its own copy.
        self.assertEqual(check_models.MODELS, prices.MODELS)


if __name__ == "__main__":
    unittest.main()
