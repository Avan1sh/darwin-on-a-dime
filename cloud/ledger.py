"""Who has how much money: agent balances, bankruptcy and the run's spending limit.

Every payment has two steps. `reserve` sets aside the most it could cost, and `settle`
corrects that to the real cost. Each step changes the run, the agent and the job in one
DynamoDB transaction, so parallel jobs can never spend the same money twice.

One table holds everything, under the keys `run_id` and `item`:

    run                       unspent, held, stopped
    agent#<agent>             available, held, status
    job#<agent>#<invoice>     state, held, totals so far, and the entry and result once finished

`held` is money set aside. An agent's balance is `available` plus `held`.

If a worker dies in the middle of a job, its money stays held. That can only make a run
spend less than its limit, never more.

A job is `open` while a worker has it, `paused` when it has to be tried again later, and
`finished` at the end. Its totals add up over all tries, so the one ledger entry it gets
explains everything it cost.
"""

import random
import re
import time

from botocore.exceptions import ClientError

from .prices import PRICE_LIST_VERSION

ATTEMPTS = 20

# What a job adds up over its tries, besides money.
USAGE = ("input_tokens", "output_tokens", "billed_ms")


class CannotAfford(Exception):
    """The agent's balance is too small. It is now bankrupt."""


class MoneyOnHold(Exception):
    """Other running jobs hold the money this job needs. Try again later."""


class RunStopped(Exception):
    """The run reached its spending limit or was stopped by hand. No agent is to blame."""


class LedgerBusy(Exception):
    """A job could not be saved because other jobs kept changing the same balance."""


class AlreadyExists(Exception):
    """This run, agent or job was opened before, so it must not be paid for again."""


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
    return {"N": str(value)} if isinstance(value, int) else {"S": value}


def _plain(item):
    kinds = {"N": int, "S": str, "BOOL": bool, "NULL": lambda _: None}
    return {name: kinds[kind](value) for name, typed in item.items() for kind, value in typed.items()}


class Ledger:
    """The money of one run. `client` is a boto3 DynamoDB client."""

    def __init__(self, client, table, run_id, sleep=time.sleep):
        self.client = client
        self.table = table
        self.run_id = run_id
        self.sleep = sleep

    # Opening

    def open_run(self, limit_pusd):
        self._create("run", unspent=limit_pusd, held=0, stopped=False)

    def open_agent(self, agent_id, balance_pusd):
        self._create(f"agent#{agent_id}", available=balance_pusd, held=0, status="alive")

    def open_job(self, agent_id, invoice_id):
        """Start a job, or go on with a paused one."""
        item = f"job#{agent_id}#{invoice_id}"
        try:
            self._create(item, state="open", held=0, model_cost=0, compute_cost=0, **dict.fromkeys(USAGE, 0))
        except AlreadyExists:
            reopened = self._together(
                self._update(item, "SET #state = :open", "#state = :paused", open="open", paused="paused")
            )
            if not reopened:
                raise
        return Job(self, agent_id, invoice_id)

    # Looking and stopping

    def run(self):
        return self._read("run")

    def agent(self, agent_id):
        return self._read(f"agent#{agent_id}")

    def stop(self):
        """The stop button: refuse every new payment. Calls already made still settle."""
        self.client.update_item(**self._update("run", "SET stopped = :yes", "attribute_exists(run_id)", yes=True))

    # DynamoDB

    def _key(self, item):
        return {"run_id": {"S": self.run_id}, "item": {"S": item}}

    def _create(self, item, **values):
        row = self._key(item) | {name: _typed(value) for name, value in values.items()}
        try:
            self.client.put_item(TableName=self.table, Item=row, ConditionExpression="attribute_not_exists(run_id)")
        except self.client.exceptions.ConditionalCheckFailedException:
            raise AlreadyExists(f"{self.run_id} {item}") from None

    def _read(self, item):
        found = self.client.get_item(TableName=self.table, Key=self._key(item), ConsistentRead=True)
        if "Item" not in found:
            raise KeyError(f"{self.run_id} {item}")
        return _plain(found["Item"])

    def _update(self, item, change, condition, **values):
        request = {
            "TableName": self.table,
            "Key": self._key(item),
            "UpdateExpression": change,
            "ConditionExpression": condition,
            "ExpressionAttributeValues": {f":{name}": _typed(value) for name, value in values.items()},
        }
        # DynamoDB reserves some words, such as "status", so names are passed separately.
        names = set(re.findall(r"#(\w+)", change + condition))
        if names:
            request["ExpressionAttributeNames"] = {f"#{name}": name for name in names}
        return request

    def _together(self, *updates):
        """Apply all updates or none. False means that a condition no longer holds."""
        for attempt in range(ATTEMPTS):
            try:
                self.client.transact_write_items(TransactItems=[{"Update": update} for update in updates])
                return True
            except ClientError as error:
                if error.response["Error"]["Code"] not in ("TransactionCanceledException", "TransactionConflictException"):
                    raise
                reasons = {reason.get("Code") for reason in error.response.get("CancellationReasons", [])}
                if "ConditionalCheckFailed" in reasons:
                    return False
                if reasons - {"None", "TransactionConflict", "ThrottlingError"} or attempt == ATTEMPTS - 1:
                    raise
            # Another job touched the same row at that moment.
            self.sleep(_pause(attempt))


class Job:
    """One agent's attempt at one invoice."""

    def __init__(self, ledger, agent_id, invoice_id):
        self.ledger = ledger
        self.agent_id = agent_id
        self.invoice_id = invoice_id
        self._agent = f"agent#{agent_id}"
        self._job = f"job#{agent_id}#{invoice_id}"

    def reserve(self, amount):
        """Set `amount` aside, or raise CannotAfford, MoneyOnHold or RunStopped."""
        ledger = self.ledger
        for attempt in range(ATTEMPTS):
            done = ledger._together(
                ledger._update(
                    "run",
                    "SET unspent = unspent - :amount, held = held + :amount",
                    "unspent >= :amount AND stopped = :no",
                    amount=amount, no=False,
                ),
                ledger._update(
                    self._agent,
                    "SET available = available - :amount, held = held + :amount",
                    "available >= :amount AND #status = :alive",
                    amount=amount, alive="alive",
                ),
                ledger._update(
                    self._job, "SET held = held + :amount", "#state = :open", amount=amount, open="open"
                ),
            )
            if done:
                return
            self._explain_refusal(amount)
            # Something changed between the refusal and the look at it, so try again.
            ledger.sleep(_pause(attempt))
        raise MoneyOnHold(self.agent_id)

    def _explain_refusal(self, amount):
        ledger = self.ledger
        job = ledger._read(self._job)
        self._must_be_open(job)
        agent = ledger._read(self._agent)
        if agent["status"] == "bankrupt":
            raise CannotAfford(self.agent_id)
        run = ledger._read("run")
        # The run comes before the balance, so that a stopped run bankrupts nobody.
        if run["stopped"] or run["unspent"] + run["held"] - job["held"] < amount:
            raise RunStopped(ledger.run_id)
        if run["unspent"] < amount:
            raise MoneyOnHold(ledger.run_id)
        if agent["available"] >= amount:
            return
        if agent["available"] + agent["held"] - job["held"] >= amount:
            raise MoneyOnHold(self.agent_id)
        bankrupt = ledger._together(
            ledger._update(
                self._agent,
                "SET #status = :bankrupt",
                "available = :available AND held = :held",
                bankrupt="bankrupt", available=agent["available"], held=agent["held"],
            )
        )
        if bankrupt:
            raise CannotAfford(self.agent_id)

    def settle(self, reserved, cost):
        """Replace money set aside for a model call with what the call really cost."""
        ledger = self.ledger
        done = ledger._together(
            ledger._update(
                "run",
                "SET unspent = unspent + :back, held = held - :reserved",
                "attribute_exists(run_id)",
                back=reserved - cost, reserved=reserved,
            ),
            ledger._update(
                self._agent,
                "SET available = available + :back, held = held - :reserved",
                "attribute_exists(run_id)",
                back=reserved - cost, reserved=reserved,
            ),
            ledger._update(
                self._job,
                "SET held = held - :reserved, model_cost = model_cost + :cost",
                "#state = :open AND held >= :reserved",
                reserved=reserved, cost=cost, open="open",
            ),
        )
        if not done:
            raise ValueError(f"{self._job} holds less than {reserved} or is not open")

    def pause(self, compute_cost, usage):
        """Stop for now, through no fault of the agent. What this try used is still charged.

        `open_job` goes on with the job later.
        """
        self._close("paused", compute_cost, 0, usage, {})

    def finish(self, compute_cost, reward, usage, **result):
        """Charge the compute, pay the reward, save the result and return the ledger entry.

        `usage` holds this try's tokens and milliseconds. `result` is saved with the entry.
        """
        return self._close("finished", compute_cost, reward, usage, result)

    def totals(self):
        """Tokens and milliseconds over all tries."""
        job = self.ledger._read(self._job)
        return {name: job[name] for name in USAGE}

    def _must_be_open(self, job):
        if job["state"] != "open":
            raise ValueError(f"{self._job} is {job['state']}, not open")

    def _close(self, state, compute_cost, reward, usage, result):
        """Give back what is still set aside, charge the compute and leave the job in `state`."""
        ledger = self.ledger
        for attempt in range(ATTEMPTS):
            job, agent = ledger._read(self._job), ledger._read(self._agent)
            self._must_be_open(job)
            entry = {
                "run_id": ledger.run_id,
                "agent_id": self.agent_id,
                "invoice_id": self.invoice_id,
                "model_cost_pusd": job["model_cost"],
                "compute_cost_pusd": job["compute_cost"] + compute_cost,
                "reward_pusd": reward,
                "balance_after_pusd": agent["available"] + agent["held"] - compute_cost + reward,
                "status": agent["status"],
                "price_list_version": PRICE_LIST_VERSION,
            }
            changes = {
                "state": state,
                "held": 0,
                "compute_cost": entry["compute_cost_pusd"],
                **{name: job[name] + usage[name] for name in USAGE},
            }
            if state == "finished":
                changes |= {name: value for name, value in entry.items() if name != "run_id"} | result
            back = job["held"] - compute_cost
            done = ledger._together(
                # Rewards are not real money, so they do not extend the run's limit.
                ledger._update(
                    "run",
                    "SET unspent = unspent + :back, held = held - :held",
                    "attribute_exists(run_id)",
                    back=back, held=job["held"],
                ),
                ledger._update(
                    self._agent,
                    "SET available = available + :back, held = held - :held",
                    "available = :available AND held = :all_held AND #status = :status",
                    back=back + reward, held=job["held"],
                    available=agent["available"], all_held=agent["held"], status=agent["status"],
                ),
                ledger._update(
                    self._job,
                    "SET " + ", ".join(f"#{name} = :{name}" for name in changes),
                    "#state = :was_open AND held = :was_held AND model_cost = :was_cost",
                    was_open="open", was_held=job["held"], was_cost=job["model_cost"], **changes,
                ),
            )
            if done:
                return entry
            # Another job of this agent changed the balance after it was read here.
            ledger.sleep(_pause(attempt))
        raise LedgerBusy(self._job)
