"""Mark an agent's reply against the correct answer.

A job is correct only if all six fields are right. The scorer forgives how a reply
is wrapped (extra words, code fences, capital letters) and never forgives a wrong value.
"""

import json
from decimal import Decimal, InvalidOperation

FIELDS = ("vendor", "invoice_number", "issue_date", "due_date", "currency", "total")


def read_reply(reply):
    """Return the first JSON object in a model's reply, or None if there is none."""
    decoder = json.JSONDecoder(parse_float=Decimal)
    start = reply.find("{")
    while start != -1:
        try:
            return decoder.raw_decode(reply, start)[0]
        except (json.JSONDecodeError, RecursionError):
            start = reply.find("{", start + 1)
    return None


def same_text(given, truth):
    return isinstance(given, str) and " ".join(given.split()).casefold() == truth.casefold()


def same_amount(given, truth):
    """Compare as exact decimals: 1234.5 equals 1234.50, but "1,234.50" is not a number."""
    if isinstance(given, bool) or not isinstance(given, (str, int, Decimal)):
        return False
    try:
        return Decimal(given) == Decimal(truth)
    except InvalidOperation:
        return False


def score(reply, answer):
    """Return {"correct": bool, "fields": {field: bool}, "error": None or "no_json"}."""
    given = read_reply(reply)
    if given is None:
        return {"correct": False, "fields": dict.fromkeys(FIELDS, False), "error": "no_json"}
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
