"""Who has how much money: agent balances, bankruptcy and the run's spending limit.

Every payment has two steps. `reserve` sets aside the most it could cost, and `settle`
corrects that to the real cost.

One DynamoDB table holds everything, under the keys `run_id` and `item`:

    run                       unspent, held, stopped
    agent#<agent>             available, held, holds, status, and totals of what it paid and earned
    job#<agent>#<invoice>     state, totals so far, and the entry and result once finished

`held` is money set aside. An agent's balance is `available` plus `held`, and `holds`
says which call each part of `held` is for.

Many jobs change the same rows at the same time, so three rules keep the money right:

1. Every change is one update of one row. DynamoDB applies those one after another, so
   parallel jobs do not cancel each other as they would with transactions.
2. The run and the agent both set money aside before a call is made, and each gives it
   back in the same update that charges the real cost. A worker that dies in between
   leaves money set aside, so a run can spend less than its limit but never more.
3. Changes to an agent carry a label, which is stored in `holds`. If the network fails
   and a change is sent twice, the label shows that it was already made.

A job is `open` while a worker has it, `paused` when it has to be tried again later, and
`finished` at the end. Its totals add up over all tries, so the one ledger entry it gets
explains everything it cost.
"""

import random
import time
import uuid

import boto3
from botocore.config import Config
from botocore.exceptions import ClientError, ConnectionError as NotConnected, HTTPClientError

from .prices import PRICE_LIST_VERSION

ATTEMPTS = 12

# What a job adds up over its tries, besides money.
USAGE = ("input_tokens", "output_tokens", "billed_ms")

# DynamoDB refused these, so nothing changed and trying again is always safe.
TOO_BUSY = {"ProvisionedThroughputExceededException", "RequestLimitExceeded", "ThrottlingException"}
# After these, nobody knows whether the change was made.
UNCLEAR = {"InternalServerError", "ServiceUnavailable"}


class CannotAfford(Exception):
    """The agent's balance is too small. It is now bankrupt."""


class MoneyOnHold(Exception):
    """Other running jobs hold the money this job needs. Try again later."""


class RunStopped(Exception):
    """The run reached its spending limit or was stopped by hand. No agent is to blame."""


class AlreadyExists(Exception):
    """This run, agent or job was opened before, so it must not be paid for again."""


def dynamodb_client():
    # boto3 must not retry by itself: it does not know which changes are safe to repeat.
    config = Config(connect_timeout=2, read_timeout=5, max_pool_connections=50, retries={"total_max_attempts": 1})
    return boto3.client("dynamodb", region_name="us-east-1", config=config)


def create_table(client, table):
    client.create_table(
        TableName=table,
        BillingMode="PAY_PER_REQUEST",
        AttributeDefinitions=[
            {"AttributeName": "run_id", "AttributeType": "S"},
            {"AttributeName": "item", "AttributeType": "S"},
        ],
        KeySchema=[
            {"AttributeName": "run_id", "KeyType": "HASH"},
            {"AttributeName": "item", "KeyType": "RANGE"},
        ],
    )
    client.get_waiter("table_exists").wait(TableName=table)


def _pause(attempt):
    """Seconds to wait before trying again: random, and longer after every failure.

    Without the random part, jobs that collided once would collide again and again.
    """
    return random.uniform(0, min(1, 0.05 * 2**attempt))


def _typed(value):
    if value is None:
        return {"NULL": True}
    if isinstance(value, bool):
        return {"BOOL": value}
    if isinstance(value, dict):
        return {"M": {name: _typed(part) for name, part in value.items()}}
    return {"N": str(value)} if isinstance(value, int) else {"S": value}


def _plain(typed):
    (kind, value), = typed.items()
    if kind == "M":
        return {name: _plain(part) for name, part in value.items()}
    if kind == "NULL":
        return None
    return int(value) if kind == "N" else value


class Ledger:
    """The money of one run. `client` comes from `dynamodb_client()`."""

    def __init__(self, client, table, run_id, sleep=time.sleep):
        self.client = client
        self.table = table
        self.run_id = run_id
        self.sleep = sleep

    # Opening

    def open_run(self, limit_pusd):
        self._create("run", unspent=limit_pusd, held=0, stopped=False)

    def open_agent(self, agent_id, balance_pusd):
        self._create(
            f"agent#{agent_id}",
            available=balance_pusd, held=0, holds={}, status="alive",
            model_cost=0, compute_cost=0, rewards=0, penalties=0,
        )

    def open_job(self, agent_id, invoice_id):
        """Start a job, or go on with a paused one."""
        item = f"job#{agent_id}#{invoice_id}"
        totals = dict.fromkeys(("model_cost", "compute_cost", *USAGE), 0)
        try:
            self._create(item, state="open", **totals)
        except AlreadyExists:
            label = uuid.uuid4().hex
            reopened, row = self._change(
                item, "SET #state = :open, created_by = :label", "#state = :paused",
                names={"state": "state"}, open="open", paused="paused", label=label,
            )
            if not reopened and row.get("created_by") != label:
                raise
            totals = {name: row[name] for name in totals}
        return Job(self, agent_id, invoice_id, totals)

    # Looking and stopping

    def run(self):
        return self._read("run")

    def agent(self, agent_id):
        return self._read(f"agent#{agent_id}")

    def stop(self):
        """The stop button: refuse every new payment. Calls already made still settle."""
        done, _ = self._change("run", "SET stopped = :yes", "attribute_exists(run_id)", yes=True)
        if not done:
            raise KeyError(self.run_id)

    # DynamoDB

    def _key(self, item):
        return {"run_id": {"S": self.run_id}, "item": {"S": item}}

    def _send(self, operation, repeatable, **request):
        """Call DynamoDB. Without `repeatable`, an unclear failure is raised, not repeated."""
        for attempt in range(ATTEMPTS):
            last = attempt == ATTEMPTS - 1
            try:
                return operation(TableName=self.table, **request)
            except ClientError as error:
                code = error.response["Error"]["Code"]
                if last or not (code in TOO_BUSY or (code in UNCLEAR and repeatable)):
                    raise
            except NotConnected:  # the request never left, so nothing changed
                if last:
                    raise
            except HTTPClientError:  # sent, but no answer came back
                if last or not repeatable:
                    raise
            self.sleep(_pause(attempt))

    def _create(self, item, **values):
        # A label tells a row made by an earlier, unanswered try from one made by someone else.
        label = uuid.uuid4().hex
        row = self._key(item) | {name: _typed(value) for name, value in (values | {"created_by": label}).items()}
        try:
            self._send(
                self.client.put_item, True, Item=row, ConditionExpression="attribute_not_exists(run_id)"
            )
        except self.client.exceptions.ConditionalCheckFailedException:
            if self._read(item)["created_by"] != label:
                raise AlreadyExists(f"{self.run_id} {item}") from None

    def _read(self, item):
        found = self._send(self.client.get_item, True, Key=self._key(item), ConsistentRead=True)
        if "Item" not in found:
            raise KeyError(f"{self.run_id} {item}")
        return {name: _plain(value) for name, value in found["Item"].items()}

    def _change(self, item, change, condition, repeatable=True, names=None, **values):
        """Update one row if the condition holds. Return (whether it did, the row now)."""
        request = {
            "Key": self._key(item),
            "UpdateExpression": change,
            "ConditionExpression": condition,
            "ExpressionAttributeValues": {f":{name}": _typed(value) for name, value in values.items()},
            "ReturnValues": "ALL_NEW",
            "ReturnValuesOnConditionCheckFailure": "ALL_OLD",
        }
        if names:
            request["ExpressionAttributeNames"] = {f"#{name}": real for name, real in names.items()}
        try:
            done, row = True, self._send(self.client.update_item, repeatable, **request)["Attributes"]
        except self.client.exceptions.ConditionalCheckFailedException as refusal:
            done, row = False, refusal.response.get("Item", {})
        return done, {name: _plain(value) for name, value in row.items()}

    def _refund_run(self, reserved, cost):
        """Swap money set aside in the run for the real cost.

        This has no label, so it is not repeated after an unclear failure: refunding twice
        could break the limit, while a missed refund only leaves some money unused.
        """
        try:
            self._change(
                "run", "SET unspent = unspent + :back, held = held - :reserved", "attribute_exists(run_id)",
                repeatable=False, back=reserved - cost, reserved=reserved,
            )
        except (ClientError, NotConnected, HTTPClientError) as error:
            print(f"Run {self.run_id}: {reserved} picodollars may stay set aside: {error!r}")


class Job:
    """One agent's attempt at one invoice. Used by one worker at a time."""

    def __init__(self, ledger, agent_id, invoice_id, totals):
        self.ledger = ledger
        self.agent_id = agent_id
        self.invoice_id = invoice_id
        self.totals = totals  # over all tries
        self.closed = False
        self.holds = {}  # label: amount
        self._agent = f"agent#{agent_id}"
        self._label = f"{invoice_id}#{uuid.uuid4().hex[:8]}"
        self._labels_used = 0

    def reserve(self, amount):
        """Set `amount` aside, or raise CannotAfford, MoneyOnHold or RunStopped."""
        self._must_be_open()
        self._reserve_from_run(amount)
        try:
            self._reserve_from_agent(amount)
        except (CannotAfford, MoneyOnHold):
            self.ledger._refund_run(amount, 0)
            raise

    def settle(self, reserved, cost):
        """Replace money set aside for a model call with what the call really cost."""
        self._must_be_open()
        label = next((label for label, amount in self.holds.items() if amount == reserved), None)
        if label is None:
            raise ValueError(f"{self._label} has not set {reserved} aside")
        self._close_holds([label], model_cost=cost)
        self.totals["model_cost"] += cost

    def pause(self, compute_cost, usage):
        """Stop for now, through no fault of the agent. What this try used is still charged.

        `open_job` goes on with the job later.
        """
        self._close(compute_cost, 0, 0, usage)
        self._save(state="paused", **self.totals)

    def finish(self, compute_cost, reward, penalty, usage, **result):
        """Charge the compute and penalty, pay the reward, save the result and return the entry.

        `usage` holds this try's tokens and milliseconds. `result` is saved with the entry.
        """
        agent = self._close(compute_cost, reward, penalty, usage)
        entry = {
            "run_id": self.ledger.run_id,
            "agent_id": self.agent_id,
            "invoice_id": self.invoice_id,
            "model_cost_pusd": self.totals["model_cost"],
            "compute_cost_pusd": self.totals["compute_cost"],
            "reward_pusd": reward,
            "penalty_pusd": penalty,
            "balance_after_pusd": agent["available"] + agent["held"],
            "status": agent["status"],
            "price_list_version": PRICE_LIST_VERSION,
        }
        saved = {name: value for name, value in entry.items() if name != "run_id"}
        self._save(state="finished", **self.totals, **saved, **result)
        return entry

    def _close(self, compute_cost, reward, penalty, usage):
        """Give back what is still set aside, then charge and pay what the job ended with."""
        self._must_be_open()
        if not self.holds:
            self._hold(0, "attribute_exists(run_id)")  # only for its label, see rule 3
        agent = self._close_holds(list(self.holds), compute_cost=compute_cost, reward=reward, penalty=penalty)
        self.closed = True
        self.totals["compute_cost"] += compute_cost
        for name in USAGE:
            self.totals[name] += usage[name]
        return agent

    def _save(self, **values):
        self.ledger._change(
            f"job#{self.agent_id}#{self.invoice_id}",
            "SET " + ", ".join(f"#{name} = :{name}" for name in values),
            "attribute_exists(run_id)",
            names={name: name for name in values}, **values,
        )

    def _must_be_open(self):
        if self.closed:
            raise ValueError(f"{self._label} is no longer open")

    def _reserve_from_run(self, amount):
        done, run = self.ledger._change(
            "run", "SET unspent = unspent - :amount, held = held + :amount",
            "unspent >= :amount AND stopped = :no",
            # This has no label. Sent twice, it sets too much aside, which is safe.
            amount=amount, no=False,
        )
        if done:
            return
        others = run["held"] - sum(self.holds.values())
        if run["stopped"] or run["unspent"] + others < amount:
            raise RunStopped(self.ledger.run_id)
        raise MoneyOnHold(self.ledger.run_id)

    def _reserve_from_agent(self, amount):
        for attempt in range(ATTEMPTS):
            done, agent = self._hold(amount, "available >= :amount AND #status = :alive", alive="alive")
            if done:
                return
            if agent["status"] == "bankrupt":
                raise CannotAfford(self.agent_id)
            if agent["available"] + agent["held"] - sum(self.holds.values()) >= amount:
                raise MoneyOnHold(self.agent_id)
            # It is broke, unless another job earned a reward since. The condition checks that.
            bankrupt, _ = self.ledger._change(
                self._agent, "SET #status = :bankrupt", "available = :available AND held = :held",
                names={"status": "status"},
                bankrupt="bankrupt", available=agent["available"], held=agent["held"],
            )
            if bankrupt:
                raise CannotAfford(self.agent_id)
            self.ledger.sleep(_pause(attempt))
        raise MoneyOnHold(self.agent_id)

    def _hold(self, amount, condition, **values):
        self._labels_used += 1
        label = f"{self._label}#{self._labels_used}"
        names = {"label": label} | ({"status": "status"} if "#status" in condition else {})
        done, agent = self.ledger._change(
            self._agent,
            "SET available = available - :amount, held = held + :amount, holds.#label = :amount",
            f"{condition} AND attribute_not_exists(holds.#label)",
            names=names, amount=amount, **values,
        )
        if not agent:
            raise KeyError(self.agent_id)
        if done or label in agent["holds"]:  # the second means an earlier, unanswered try worked
            self.holds[label] = amount
            return True, agent
        return False, agent

    def _close_holds(self, labels, model_cost=0, compute_cost=0, reward=0, penalty=0):
        """Give back these holds and charge the real cost, first to the agent and then to the run."""
        held = sum(self.holds[label] for label in labels)
        names = {f"label{number}": label for number, label in enumerate(labels)}
        cost = model_cost + compute_cost
        # If the condition fails, an earlier, unanswered try worked, because only this job
        # uses these labels. The row is then slightly newer, but the money is right.
        _, agent = self.ledger._change(
            self._agent,
            "SET available = available + :back, held = held - :held, model_cost = model_cost + :model_cost, "
            "compute_cost = compute_cost + :compute_cost, rewards = rewards + :reward, "
            "penalties = penalties + :penalty "
            "REMOVE " + ", ".join(f"holds.#{name}" for name in names),
            " AND ".join(f"attribute_exists(holds.#{name})" for name in names),
            names=names,
            back=held - cost + reward - penalty, held=held,
            model_cost=model_cost, compute_cost=compute_cost, reward=reward, penalty=penalty,
        )
        for label in labels:
            del self.holds[label]
        # Rewards and penalties are not real money, so they do not change the run's limit.
        self.ledger._refund_run(held, cost)
        return agent
