"""Mark an agent's reply against the correct answer.

A job is correct only if all six fields are right. The scorer forgives how a reply
is wrapped (extra words, code fences, capital letters) and never forgives a wrong value.
"""

import json
from decimal import Decimal, InvalidOperation

FIELDS = ("vendor", "invoice_number", "issue_date", "due_date", "currency", "total")


def read_reply(reply):
    """Return the last JSON object that holds any of our fields, or None.

    The last one, because a model that checks its work corrects itself further down.
    Numbers with a point stay as text: that is exact, and it can be written as JSON again.
    """
    decoder = json.JSONDecoder(parse_float=str)
    found = None
    start = reply.find("{")
    while start != -1:
        try:
            value, end = decoder.raw_decode(reply, start)
            if any(field in value for field in FIELDS):
                found = value
        except (json.JSONDecodeError, RecursionError):
            end = start + 1
        start = reply.find("{", end)
    return found


def same_text(given, truth):
    """Ignore capitals and spacing. A number printed as 57012 may come back unquoted."""
    if isinstance(given, bool) or not isinstance(given, (str, int)):
        return False
    return " ".join(str(given).split()).casefold() == truth.casefold()


def same_amount(given, truth):
    """Compare as exact decimals: 1234.5 equals 1234.50, but "1,234.50" is not a number."""
    if isinstance(given, bool) or not isinstance(given, (str, int)):
        return False
    try:
        return Decimal(given) == Decimal(truth)
    except InvalidOperation:
        return False


def score(reply, answer):
    """Return {"correct": bool, "fields": {field: bool}, "error": None or "no_answer"}."""
    given = read_reply(reply)
    if given is None:
        return {"correct": False, "fields": dict.fromkeys(FIELDS, False), "error": "no_answer"}
    fields = {}
    for field in FIELDS:
        truth = answer[field]
        if field not in given:
            fields[field] = False  # leaving a field out is not the same as saying it is absent
        elif truth is None:
            fields[field] = given[field] is None
        else:
            fields[field] = (same_amount if field == "total" else same_text)(given[field], truth)
    return {"correct": all(fields.values()), "fields": fields, "error": None}
