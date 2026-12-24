"""A reader with no AI: a few simple patterns. Free, and the bar any model must clear.

    python -m agents.invoices.baseline

It also works as a stand-in for the real agent while KV builds the cloud side.
"""

import json
import re
from collections import Counter

from .generate import MONTHS, SPLITS, make_invoice
from .score import FIELDS, score

CURRENCY = {"$": "USD", "£": "GBP", "€": "EUR", "₹": "INR"}
DATE = re.compile(r"(\d{4}-\d\d-\d\d)|(\d{1,2})[/.](\d{1,2})[/.](\d{4})|(\d{1,2}) (" + "|".join(MONTHS["en"]) + r") (\d{4})")


def find_dates(text):
    for iso, day, month, year, day2, word, year2 in DATE.findall(text):
        if iso:
            yield iso
        elif word:
            yield f"{year2}-{MONTHS['en'].index(word) + 1:02d}-{int(day2):02d}"
        else:
            yield f"{year}-{month}-{day}"  # assumes day first, so it misreads US dates


def solve(genome, invoice, call_model):
    """Same shape as the real agent, but never calls a model."""
    text = invoice["text"]
    dates = list(find_dates(text))
    number = re.search(r"(?:Invoice no: |Document no\.\s+|#|invoice )((?:INV-|A|26/)?\d{5})", text)
    amounts = re.findall(r"([$£€₹])([\d.,]*\d)", text)
    plain = [re.sub(r"\D", "", amount) for _, amount in amounts]
    biggest = max(plain, key=int, default="000")
    return {
        "vendor": text.split("\n")[0].split(" | ")[0],
        "invoice_number": number and number[1],
        "issue_date": dates[0] if dates else None,
        "due_date": dates[1] if len(dates) > 1 else None,
        "currency": CURRENCY[amounts[0][0]] if amounts else None,
        "total": f"{biggest[:-2]}.{biggest[-2:]}",
    }


def main():
    # Only the search split: the unseen invoices stay untouched until the final test.
    results = []
    for index in SPLITS["search"]:
        invoice, answer = make_invoice(index)
        results.append(score(json.dumps(solve(None, invoice, None)), answer["answer"]))
    print(f"No-AI baseline on {len(results)} search invoices")
    print(f"  all six fields right: {sum(r['correct'] for r in results)}")
    right = Counter(field for r in results for field in FIELDS if r["fields"][field])
    for field in FIELDS:
        print(f"  {field:<15} {right[field]}")


if __name__ == "__main__":
    main()
