"""Read one invoice, spending only what the genome allows.

`solve` is the function KV's runner calls. It builds a prompt, asks the model once
or twice, and returns the fields. It does not know which model it is using, what
anything costs, or whether the answer is right. Errors from `call_model` pass
straight through, because the runner has to see them.
"""

import json
import re
from datetime import date, timedelta
from functools import lru_cache

from ..invoices.generate import make_invoice
from ..invoices.score import FIELDS, read_reply
from .prompts import CHECK, PROMPTS

# Worked examples come from beyond the 1,400 invoices, so no agent has seen a test question.
# 1427: US date, no invoice number, a deposit. 1472: a letter, "$" as CAD, net terms.
# 1477: day-first date, 1.234,56 amounts, no due date.
EXAMPLES = (1427, 1472, 1477)
SYMBOLS = {"£": "GBP", "€": "EUR", "₹": "INR"}  # "$" is left out: it could be USD or CAD
TRIM_HEAD, TRIM_TAIL = 6, 8  # a shorter tail cut the total off some letters


def solve(genome, invoice, call_model):
    """Return the fields the model found, or {} if it gave no usable answer."""
    text = trim(invoice["text"]) if genome["input_mode"] == "trimmed" else invoice["text"]
    instructions = PROMPTS[genome["prompt_id"]]
    question = f"<invoice>\n{text}\n</invoice>"

    examples = worked_examples(genome["examples"], genome["input_mode"])
    answer = read_reply(call_model("\n\n".join((instructions, *examples, question)))) or {}

    if genome["checking_step"]:
        # The examples are left out: the draft already shows the format, and they cost money.
        check = CHECK.format(draft=json.dumps(answer, ensure_ascii=False))
        checked = read_reply(call_model("\n\n".join((instructions, question, check)))) or {}
        answer = {**answer, **checked}  # a useless check never loses the first answer
    return tidy(answer, invoice["text"])


def tidy(answer, text):
    """Let the model read and let code calculate: it costs nothing and is never careless."""
    result = {field: answer[field] for field in FIELDS if field in answer}
    if isinstance(result.get("total"), str):
        result["total"] = plain_amount(result["total"])
    if isinstance(result.get("currency"), str):
        result["currency"] = SYMBOLS.get(result["currency"], result["currency"])
    days = str(answer.get("net_days"))
    # Small models invent payment terms, so believe them only if the invoice says the same.
    if re.fullmatch(r"\d{1,3}", days) and re.search(rf"\bnet {days}\b|\b{days} days\b", text, re.IGNORECASE):
        try:
            due = date.fromisoformat(result["issue_date"]) + timedelta(days=int(days))
            result["due_date"] = due.isoformat()
        except (KeyError, TypeError, ValueError):
            pass  # no usable issue date to count from
    return result


def plain_amount(text):
    """'€16.230,68' -> '16230.68'.

    The last separator marks the decimals, unless exactly three digits follow it.
    """
    found = re.fullmatch(r"[^\d-]*(\d[\d.,]*?)(?:[.,](\d{1,2}))?[^\d-]*", text)
    if not found:
        return text
    whole, decimals = found.groups()
    return re.sub(r"[.,]", "", whole) + (f".{decimals}" if decimals else "")


def trim(text):
    """Cheaper text: squeeze wide gaps, drop rules and blank lines, and cut a long middle."""
    lines = [re.sub(r"\s{3,}", "  ", line.strip()) for line in text.split("\n")]
    lines = [line for line in lines if re.search(r"\w", line)]
    if len(lines) > TRIM_HEAD + TRIM_TAIL:
        lines[TRIM_HEAD:-TRIM_TAIL] = ["..."]
    return "\n".join(lines)


@lru_cache
def worked_examples(count, input_mode):
    shown = []
    for index in EXAMPLES[:count]:
        invoice, row = make_invoice(index)
        answer = {**row["answer"], "net_days": None}
        if terms := re.search(r"net (\d+)", invoice["text"]):
            answer.update(due_date=None, net_days=int(terms[1]))  # tidy() works out the date
        text = trim(invoice["text"]) if input_mode == "trimmed" else invoice["text"]
        shown.append(f"<invoice>\n{text}\n</invoice>\n{json.dumps(answer, ensure_ascii=False)}")
    return tuple(shown)
