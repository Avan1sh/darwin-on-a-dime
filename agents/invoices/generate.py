"""Make 1,400 fictional invoices whose correct answers are known.

    python -m agents.invoices.generate          write data/invoices.jsonl and data/answers.jsonl
    python -m agents.invoices.generate --show 3 print three invoices and their answers

The answer is decided first and the page is written from it, so the answers are
never guessed. The two files are kept apart so an agent is never handed the answer.
"""

import argparse
import json
import random
from datetime import date, timedelta
from itertools import product
from pathlib import Path

SEED = 2027
SPLITS = {"search": range(0, 40), "choose": range(40, 400), "unseen": range(400, 1400)}
COUNT = 1400
DATA = Path(__file__).resolve().parents[2] / "data"

# country: currency code, printed symbol, tax name, tax percent, cities
COUNTRIES = {
    "United States": ("USD", "$", "Sales tax", 8, ("Dayton, OH", "Boise, ID", "Tulsa, OK")),
    "Canada": ("CAD", "$", "HST", 13, ("Toronto, ON", "Halifax, NS", "Ottawa, ON")),
    "United Kingdom": ("GBP", "£", "VAT", 20, ("Leeds", "Bristol", "Dundee")),
    "Germany": ("EUR", "€", "USt.", 19, ("Bremen", "Kassel", "Ulm")),
    "India": ("INR", "₹", "GST", 18, ("Pune", "Jaipur", "Kochi")),
}
LAYOUTS = ("classic", "columns", "compact", "letter")
KINDS = tuple(product(COUNTRIES, LAYOUTS))  # 20 kinds of invoice

FIRST = ("Larkfield", "Osterby", "Quillmere", "Tarnwick", "Vexley", "Marlowe", "Pinehollow",
         "Rookwell", "Sundale", "Copperline", "Ashgrove", "Bellmoor", "Driftwood", "Fenwright")
SECOND = ("Paper", "Tools", "Catering", "Lighting", "Freight", "Print", "Textiles", "Cleaning",
          "Joinery", "Software")
ENDING = ("Ltd", "Co", "Group", "Partners", "& Sons")
ITEMS = ("Copy paper, box", "Desk lamp", "Site cleaning, hour", "Delivery charge", "Toner cartridge",
         "Oak shelf", "Safety gloves, pair", "Banner printing", "Lunch platter", "Cable, 5 m",
         "Licence, 1 year", "Repair visit")
MONTHS = ("January", "February", "March", "April", "May", "June", "July", "August", "September",
          "October", "November", "December")


def print_money(cents, country):
    """Write an amount the way that country does. 1234567 -> 12,345.67 or 12.345,67"""
    whole, part = divmod(cents, 100)
    if country == "India":  # 12,34,567: the last three digits, then pairs
        head, tail = str(whole)[:-3], str(whole)[-3:]
        pairs = []
        while head:
            pairs.insert(0, head[-2:])
            head = head[:-2]
        return ",".join([*pairs, tail]) + f".{part:02d}"
    text = f"{whole:,}.{part:02d}"
    return text.translate(str.maketrans(",.", ".,")) if country == "Germany" else text


def print_date(day, country, style):
    if style == "words":
        return f"{day.day} {MONTHS[day.month - 1]} {day.year}"
    if country == "United States":
        return f"{day.month:02d}/{day.day:02d}/{day.year}"
    if country == "Canada":  # both orders are common there, so digits alone would be unfair
        return day.isoformat()
    separator = "." if country == "Germany" else "/"
    return separator.join((f"{day.day:02d}", f"{day.month:02d}", str(day.year)))


def make_invoice(index):
    """Return (invoice, answer). The same index always gives the same pair."""
    # Shuffle the 20 kinds within each block of 20, so every split holds an equal mix.
    block = random.Random(f"{SEED}-block-{index // len(KINDS)}").sample(KINDS, len(KINDS))
    country, layout = block[index % len(KINDS)]
    rng = random.Random(f"{SEED}-invoice-{index}")
    currency, symbol, tax_name, tax_percent, cities = COUNTRIES[country]

    def company():
        return f"{rng.choice(FIRST)} {rng.choice(SECOND)} {rng.choice(ENDING)}"

    vendor, customer = company(), company()
    while customer == vendor:
        customer = company()
    issued = date(2026, 1, 1) + timedelta(days=rng.randrange(365))
    days = rng.choice((14, 30, 45, 60))
    due_as = rng.choice(("date", "date", "terms", "absent"))
    due = None if due_as == "absent" else issued + timedelta(days=days)
    number = None if rng.random() < 0.1 else f"{rng.choice(('INV-', 'A', '26/', ''))}{rng.randrange(10000, 99999)}"
    lines = [(rng.choice(ITEMS), rng.randrange(1, 25), rng.randrange(250, 90000))
             for _ in range(rng.randrange(1, 7))]
    subtotal = sum(quantity * price for _, quantity, price in lines)
    tax = (subtotal * tax_percent + 50) // 100
    total = subtotal + tax

    def money(cents):
        return symbol + print_money(cents, country)

    style = rng.choice(("words", "digits"))
    facts = {
        "vendor": vendor, "customer": customer, "country": country, "city": rng.choice(cities),
        "number": number, "issued": print_date(issued, country, style), "lines": lines,
        "money": money, "subtotal": money(subtotal), "tax": f"{tax_name} {tax_percent}%",
        "tax_amount": money(tax), "total": money(total),
        "due": {"date": f"Payment due: {print_date(due, country, style)}" if due else "",
                "terms": f"Terms: net {days} days", "absent": ""}[due_as],
        # Things a careless reader mistakes for the answer.
        "order": f"PO-{rng.randrange(10000, 99999)}" if rng.random() < 0.5 else "",
        "earlier": money(total * rng.randrange(20, 300) // 100) if rng.random() < 0.3 else "",
    }
    paid = rng.randrange(1, total) if rng.random() < 0.3 else 0
    facts["paid"] = (money(paid), money(total - paid)) if paid else None

    invoice_id = f"inv-{index:04d}"
    answer = {
        "vendor": vendor,
        "invoice_number": number,
        "issue_date": issued.isoformat(),
        "due_date": due.isoformat() if due else None,
        "currency": currency,
        "total": f"{total // 100}.{total % 100:02d}",
    }
    page = "\n".join(line for line in PAGES[layout](facts) if line is not None)
    return {"invoice_id": invoice_id, "text": page}, {"invoice_id": invoice_id, "answer": answer}


def extras(f):
    """Closing lines that are not this invoice's total."""
    if f["earlier"]:
        yield f"Previous balance (invoiced separately): {f['earlier']}"
    if f["paid"]:
        yield f"Deposit received: {f['paid'][0]}"
        yield f"Balance to pay: {f['paid'][1]}"


def classic(f):
    yield from (f["vendor"], f"{f['city']}, {f['country']}", "", "INVOICE")
    yield f"Invoice no: {f['number']}" if f["number"] else None
    yield f"Date: {f['issued']}"
    yield f["due"] or None
    yield f"Your order: {f['order']}" if f["order"] else None
    yield from ("", f"Bill to: {f['customer']}", "")
    for name, quantity, price in f["lines"]:
        yield f"{quantity} x {name} @ {f['money'](price)} = {f['money'](quantity * price)}"
    yield from ("", f"Subtotal: {f['subtotal']}", f"{f['tax']}: {f['tax_amount']}", f"TOTAL: {f['total']}")
    yield from extras(f)


def columns(f):
    yield f"{'INVOICE':<40}{f['issued']:>30}"
    yield f"{'From':<40}{'To'}"
    yield f"{f['vendor']:<40}{f['customer']}"
    yield f"{f['city']}, {f['country']}"
    yield f"{'Order ref':<40}{f['order']}" if f["order"] else None
    yield f"{'Document no.':<40}{f['number']}" if f["number"] else None
    yield from ("", f"{'Description':<30}{'Qty':>6}{'Unit':>16}{'Amount':>18}", "-" * 70)
    for name, quantity, price in f["lines"]:
        yield f"{name:<30}{quantity:>6}{f['money'](price):>16}{f['money'](quantity * price):>18}"
    yield "-" * 70
    for label, amount in (("Net", f["subtotal"]), (f["tax"], f["tax_amount"]), ("Gross", f["total"])):
        yield f"{label:<40}{amount:>30}"
    yield f["due"] or None
    yield from extras(f)


def compact(f):
    head = [f["vendor"], f["city"], f["country"], f["issued"]]
    if f["number"]:
        head.append(f"#{f['number']}")
    yield " | ".join(head)
    yield f"Sold to {f['customer']}" + (f" (ref {f['order']})" if f["order"] else "")
    yield "; ".join(f"{name} x{quantity} {f['money'](quantity * price)}" for name, quantity, price in f["lines"])
    yield f"Net {f['subtotal']} + {f['tax']} {f['tax_amount']} = {f['total']}"
    yield f["due"] or None
    yield from extras(f)


def letter(f):
    yield from (f["customer"], "", f["issued"], "", "Dear customer,", "")
    subject = f"invoice {f['number']}" if f["number"] else "our invoice"
    order = f" against your order {f['order']}" if f["order"] else ""
    yield f"Please find below {subject}{order} for the following:"
    for name, quantity, price in f["lines"]:
        yield f"  - {name}, quantity {quantity}, {f['money'](quantity * price)}"
    yield from ("", f"The work comes to {f['subtotal']} before tax. With {f['tax']} of {f['tax_amount']}, "
                f"the amount for this invoice is {f['total']}.")
    yield f["due"] or None
    yield from extras(f)
    yield from ("", "Kind regards,", f["vendor"], f"{f['city']}, {f['country']}")


PAGES = {"classic": classic, "columns": columns, "compact": compact, "letter": letter}


def write_files(folder=DATA):
    pairs = [make_invoice(i) for i in range(COUNT)]
    for name, rows in zip(("invoices", "answers"), zip(*pairs)):
        text = "".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows)
        (Path(folder) / f"{name}.jsonl").write_text(text, encoding="utf-8", newline="\n")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--show", type=int, metavar="N", help="print N invoices instead of writing files")
    args = parser.parse_args()
    if args.show:
        for index in range(args.show):
            invoice, answer = make_invoice(index)
            print(f"===== {invoice['invoice_id']} =====\n{invoice['text']}\n\n{json.dumps(answer['answer'], indent=2)}\n")
    else:
        write_files()
        print(f"{COUNT} invoices and answers written to {DATA}")


if __name__ == "__main__":
    main()
