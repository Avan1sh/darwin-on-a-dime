import json
import os
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

import jsonschema
from botocore.exceptions import ClientError, ReadTimeoutError

from agents.evolution.bench import Bench
from agents.invoices.generate import make_invoice
from cloud import handler, prices
from cloud.ledger import AlreadyExists, MoneyOnHold, RunStopped
from cloud.runner import run_job
from cloud.tests.test_ledger import DOLLAR, SCHEMA, FakeBedrock, LedgerCase, refused

RESULT_SCHEMA = json.loads((Path(__file__).parents[2] / "contracts/job_result.schema.json").read_text())
GENOME = {
    "genome_id": "g1", "parent_ids": [], "generation": 0, "model": "nova-micro", "prompt_id": "p1", "examples": 0,
    "input_mode": "full", "checking_step": False, "max_output_tokens": 200, "memory_mb": 512,
}
INVOICE, ROW = make_invoice(0)
GOOD = json.dumps(ROW["answer"])
REWARD = 10**9
PENALTY = 3 * REWARD


def ask_once(genome, invoice, call_model):
    return json.loads(call_model(invoice["text"]))


def ask_twice(genome, invoice, call_model):
    call_model(invoice["text"])
    return json.loads(call_model(invoice["text"]))


class Clock:
    """Time that only moves when told to: by sleeping, or `step` seconds per model call."""

    def __init__(self, step=0.5):
        self.now, self.step = 100.0, step

    def __call__(self):
        return self.now

    def sleep(self, seconds):
        self.now += seconds


class RunnerTests(LedgerCase):
    def setUp(self):
        super().setUp()
        self.clock = Clock()
        self.ledger = self.new_run("r9", DOLLAR)
        self.ledger.open_agent("a", DOLLAR // 100)

    def run_job(self, *script, solve=ask_once, agent="a", invoice=INVOICE):
        self.bedrock = FakeBedrock(*script)
        converse = self.bedrock.converse

        def slow(**request):
            self.clock.now += self.clock.step
            return converse(**request)

        self.bedrock.converse = slow
        result, entry = run_job(
            self.ledger, self.bedrock, solve, agent, GENOME, invoice, ROW["answer"], REWARD, PENALTY,
            self.clock, self.clock.sleep,
        )
        jsonschema.validate(result, RESULT_SCHEMA)
        jsonschema.validate(entry, SCHEMA)
        self.assertEqual(self.ledger.agent(agent)["held"], 0)
        return result, entry

    def test_a_right_answer_is_paid_and_charged(self):
        result, entry = self.run_job((GOOD, 1200, 150))
        self.assertTrue(result["correct"])
        self.assertEqual((result["input_tokens"], result["output_tokens"], result["billed_ms"]), (1200, 150, 500))
        cost = prices.model_cost("nova-micro", 1200, 150) + prices.compute_cost(512, 500)
        self.assertEqual(entry["model_cost_pusd"] + entry["compute_cost_pusd"], cost)
        self.assertEqual((entry["reward_pusd"], entry["penalty_pusd"]), (REWARD, 0))
        self.assertEqual(entry["balance_after_pusd"], DOLLAR // 100 - cost + REWARD)
        saved = self.ledger._read(f"job#a#{INVOICE['invoice_id']}")
        self.assertEqual(saved, saved | result | entry)

    def test_each_failure_gets_its_agreed_name_and_penalty(self):
        wrong = json.dumps(ROW["answer"] | {"total": "0.01"})
        cases = {
            "wrong": ((wrong, 9, 9), None, PENALTY),
            "empty": (("{}", 9, 9), "no_answer", PENALTY),
            "crash": (("not JSON", 9, 9), "agent_error", PENALTY),
            "refused": (refused("AccessDeniedException"), "model_error", 0),
        }
        for agent, (step, error, penalty) in cases.items():
            with self.subTest(agent), patch("builtins.print"):
                self.ledger.open_agent(agent, DOLLAR // 100)
                result, entry = self.run_job(step, agent=agent)
                self.assertEqual((result["correct"], result["error"]), (False, error))
                self.assertEqual((entry["reward_pusd"], entry["penalty_pusd"]), (0, penalty))

    def test_balances_match_the_bench_that_evolution_is_tested_on(self):
        answers = [GOOD, "{}", GOOD, GOOD, "{}"]
        cost = prices.model_cost("nova-micro", 900, 80) + prices.compute_cost(512, 500)
        run = Bench(lambda genome, number: (answers[number] == GOOD, cost)).open_run(DOLLAR, REWARD, PENALTY)
        agent = SimpleNamespace(agent_id="b", genome=None)
        self.ledger.open_agent("b", DOLLAR // 100)
        run.open_agent(agent, DOLLAR // 100)
        for expected, text in zip(run.work([(agent, range(5))])[0], answers):
            invoice = INVOICE | {"invoice_id": f"copy {expected.balance}"}
            _, entry = self.run_job((text, 900, 80), agent="b", invoice=invoice)
            self.assertEqual(entry["balance_after_pusd"], expected.balance)

    def test_a_poor_agent_goes_bankrupt(self):
        self.ledger.open_agent("poor", prices.compute_cost(512, 6000))
        result, entry = self.run_job(agent="poor")
        self.assertEqual((result["error"], entry["status"], entry["penalty_pusd"]), ("cannot_afford", "bankrupt", 0))

    def test_a_slow_job_is_wrong_and_makes_no_more_calls(self):
        self.clock.step = 6.1
        result, _ = self.run_job((GOOD, 9, 9), solve=ask_twice)
        self.assertEqual((result["error"], len(self.bedrock.requests)), ("timeout", 1))

    def test_a_right_answer_after_the_limit_is_still_wrong(self):
        self.clock.step = 3.1
        result, entry = self.run_job((GOOD, 9, 9), (GOOD, 9, 9), solve=ask_twice)
        self.assertEqual((result["correct"], result["error"], result["billed_ms"]), (False, "timeout", 6200))
        self.assertEqual((entry["reward_pusd"], entry["penalty_pusd"]), (0, PENALTY))

    def test_a_call_that_hangs_past_the_limit_is_a_timeout(self):
        self.clock.step = 6.1
        self.assertEqual(self.run_job(ReadTimeoutError(endpoint_url="x"))[0]["error"], "timeout")

    def test_waiting_for_a_busy_model_does_not_count_as_slow(self):
        self.clock.step = 1.3
        busy = refused("ThrottlingException")
        result, _ = self.run_job(busy, busy, busy, (GOOD, 9, 9))
        self.assertTrue(result["correct"])
        self.assertEqual(result["billed_ms"], 4 * 1300 + 1750)  # but the agent does pay for it

    def test_a_job_that_waits_for_money_is_tried_again_and_reported_once(self):
        other = self.ledger.open_job("a", "other")

        def solve_while_other_holds(genome, invoice, call_model):
            call_model(invoice["text"])
            other.reserve(self.ledger.agent("a")["available"])
            return ask_once(genome, invoice, call_model)

        with self.assertRaises(MoneyOnHold):
            self.run_job((GOOD, 100, 10), solve=solve_while_other_holds)
        self.assertEqual(self.ledger.agent("a")["status"], "alive")
        other.finish(0, 0, 0, {"input_tokens": 0, "output_tokens": 0, "billed_ms": 0})
        result, entry = self.run_job((GOOD, 100, 10))
        self.assertEqual((result["correct"], result["input_tokens"]), (True, 200))
        self.assertEqual(entry["model_cost_pusd"], prices.model_cost("nova-micro", 200, 20))
        with self.assertRaises(AlreadyExists):
            self.run_job((GOOD, 100, 10))

    def test_a_stopped_run_blames_nobody(self):
        self.ledger.stop()
        with self.assertRaises(RunStopped):
            self.run_job()
        agent = self.ledger.agent("a")
        self.assertEqual((agent["status"], agent["held"]), ("alive", 0))

    def test_an_unreachable_ledger_is_not_the_agent_s_fault(self):
        def broken(genome, invoice, call_model):
            raise ClientError({"Error": {"Code": "InternalServerError", "Message": ""}}, "TransactWriteItems")

        with self.assertRaises(ClientError):
            self.run_job(solve=broken)

    def test_the_lambda_function_runs_the_real_agent(self):
        event = {"run_id": "r9", "agent_id": "a", "invoice_index": 0, "reward_pusd": REWARD, "penalty_pusd": PENALTY}
        context = SimpleNamespace(memory_limit_in_mb="512")
        clients = {"dynamodb": self.client, "bedrock": FakeBedrock((GOOD, 9, 9), (GOOD, 9, 9))}
        with patch.dict(os.environ, LEDGER_TABLE="ledger"), patch.object(handler, "clients", clients):
            answer = handler.handler(event | {"genome": GENOME | {"checking_step": True}}, context)
            self.assertEqual((answer["state"], answer["result"]["correct"]), ("finished", True))
            json.dumps(answer)
            self.ledger.stop()
            stopped = handler.handler(event | {"genome": GENOME, "invoice_index": 1}, context)
            self.assertEqual(stopped, {"state": "stopped"})
            with self.assertRaises(ValueError):
                handler.handler(event | {"genome": GENOME | {"memory_mb": 256}}, context)


if __name__ == "__main__":
    unittest.main()
