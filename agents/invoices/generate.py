"""Make fictional invoices whose correct answers are known.

    python -m agents.invoices.generate          write data/invoices.jsonl and data/answers.jsonl
    python -m agents.invoices.generate --show 3 print three invoices and their answers

The answer is decided first and the page is written from it, so the answers are
never guessed. The two files are kept apart so an agent is never handed the answer.
"""

import argparse
import json
import random
from datetime import date, timedelta
from itertools import chain, product
from pathlib import Path

SEED = 2027
SPLITS = {
    "search": range(0, 40),  # every candidate reads these
    "choose": range(40, 400),  # the final decision of one race
    "judge": range(2000, 2400),  # who won, when hundreds of recorded races are compared
    "unseen": range(400, 1400),  # read once, by the final winner and the starting agent
}
# Numbers 1400 to 1999 belong to no split. Use them for worked examples and for trying things out.
DATA = Path(__file__).resolve().parents[2] / "data"

# country: currency code, printed symbol, tax name, tax percent, cities
COUNTRIES = {
    "United States": ("USD", "$", "Sales tax", 8, ("Dayton, OH", "Boise, ID", "Tulsa, OK")),
    "Canada": ("CAD", "$", "HST", 13, ("Toronto, ON", "Halifax, NS", "Ottawa, ON")),
    "United Kingdom": ("GBP", "£", "VAT", 20, ("Leeds", "Bristol", "Dundee")),
    "Germany": ("EUR", "€", "VAT", 19, ("Bremen", "Kassel", "Ulm")),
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
MONTHS = {
    "en": ("January", "February", "March", "April", "May", "June", "July", "August", "September",
           "October", "November", "December"),
    "de": ("Januar", "Februar", "März", "April", "Mai", "Juni", "Juli", "August", "September",
           "Oktober", "November", "Dezember"),
    "fr": ("janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre",
           "octobre", "novembre", "décembre"),
}

# Everything printed around the facts. Half of the German and a third of the Canadian
# invoices are not in English. Item names stay in English to keep this table short.
WORDS = {
    "en": {
        "invoice": "INVOICE", "number": "Invoice no", "document": "Document no.", "date": "Date",
        "due": "Payment due", "terms": "Terms: net {} days",
        "discount_terms": "Terms: 2% discount within 10 days, net {} days",
        "order": "Your order", "client": "Customer no", "delivered": "Delivered", "bill": "Bill to",
        "from": "From", "to": "To", "item": "Description", "quantity": "Qty", "unit": "Unit", "amount": "Amount",
        "subtotal": "Subtotal", "discount": "Discount", "total": "TOTAL",
        "earlier": "Previous balance (invoiced separately)", "paid": "Deposit received", "rest": "Balance to pay",
        "greeting": "Dear customer,", "intro": "Please find below {} for the following:",
        "named": "invoice {}", "unnamed": "our invoice", "against": " against your order {}",
        "sum": "The work comes to {} before tax. With {} of {}, the amount for this invoice is {}.",
        "bye": "Kind regards,", "each": "quantity", "currency": "All amounts are in US dollars (USD).",
    },
    "de": {
        "invoice": "RECHNUNG", "number": "Rechnungsnummer", "document": "Rechnungs-Nr.", "date": "Rechnungsdatum",
        "due": "Zahlbar bis", "terms": "Zahlbar innerhalb von {} Tagen ohne Abzug",
        "discount_terms": "Zahlbar innerhalb von 10 Tagen mit 2% Skonto, sonst {} Tage netto",
        "order": "Ihre Bestellung", "client": "Kundennummer", "delivered": "Lieferdatum", "bill": "Rechnung an",
        "from": "Von", "to": "An", "item": "Beschreibung", "quantity": "Menge", "unit": "Preis", "amount": "Betrag",
        "subtotal": "Zwischensumme", "discount": "Rabatt", "total": "RECHNUNGSBETRAG",
        "earlier": "Offener Betrag aus früheren Rechnungen", "paid": "Anzahlung erhalten", "rest": "Restbetrag",
        "greeting": "Sehr geehrte Damen und Herren,", "intro": "anbei erhalten Sie {} über folgende Leistungen:",
        "named": "die Rechnung {}", "unnamed": "unsere Rechnung", "against": " zu Ihrer Bestellung {}",
        "sum": "Die Leistungen betragen {} vor Steuern. Mit {} von {} ergibt sich für diese Rechnung der Betrag {}.",
        "bye": "Mit freundlichen Grüßen", "each": "Menge",
    },
    "fr": {
        "invoice": "FACTURE", "number": "Facture no", "document": "Facture no", "date": "Date de facture",
        "due": "Date d'échéance", "terms": "Paiement net {} jours",
        "discount_terms": "Escompte de 2% sous 10 jours, net {} jours",
        "order": "Votre commande", "client": "No de client", "delivered": "Date de livraison", "bill": "Facturé à",
        "from": "De", "to": "À", "item": "Description", "quantity": "Qté", "unit": "Prix", "amount": "Montant",
        "subtotal": "Sous-total", "discount": "Remise", "total": "TOTAL",
        "earlier": "Solde antérieur (facturé séparément)", "paid": "Acompte reçu", "rest": "Solde à payer",
        "greeting": "Madame, Monsieur,", "intro": "Veuillez trouver ci-dessous {} pour les services suivants :",
        "named": "la facture {}", "unnamed": "notre facture", "against": " pour votre commande {}",
        "sum": "Les services s'élèvent à {} avant taxes. Avec {} de {}, le montant de cette facture est de {}.",
        "bye": "Cordialement,", "each": "quantité", "currency": "Tous les montants sont en dollars américains (USD).",
    },
}


def print_money(cents, country, language="en"):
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
    if language == "fr":
        return text.translate(str.maketrans(",.", " ,"))
    return text.translate(str.maketrans(",.", ".,")) if country == "Germany" else text


def print_date(day, country, style, language="en"):
    if style == "words":
        month = MONTHS[language][day.month - 1]
        if country == "United States":
            return f"{month} {day.day}, {day.year}"
        return f"{day.day}. {month} {day.year}" if language == "de" else f"{day.day} {month} {day.year}"
    if country == "United States":
        return f"{day.month:02d}/{day.day:02d}/{day.year}"
    if country == "Canada":  # both orders are common there, so digits alone would be unfair
        return day.isoformat()
    separator = "." if country == "Germany" else "/"
    return separator.join((f"{day.day:02d}", f"{day.month:02d}", str(day.year)))


def describe(index):
    """Everything about one invoice, already written the way the page prints it.

    Returns (facts, answer). The answer is decided first, and only `make_invoice` turns
    the facts into a page. Tests and worked examples use the facts to check that page.
    """
    # Shuffle the 20 kinds within each block of 20, so every split holds an equal mix.
    block = random.Random(f"{SEED}-block-{index // len(KINDS)}").sample(KINDS, len(KINDS))
    country, layout = block[index % len(KINDS)]
    rng = random.Random(f"{SEED}-invoice-{index}")
    currency, symbol, tax_name, tax_percent, cities = COUNTRIES[country]
    city, language, in_dollars = rng.choice(cities), "en", False
    if country == "Germany" and rng.random() < 0.5:
        language, tax_name = "de", "USt."
    if country == "Canada":
        in_dollars = rng.random() < 0.2  # a Canadian vendor that bills in US dollars, and says so
        if rng.random() < 0.35:
            language, city, tax_name, tax_percent = "fr", "Moncton, NB", "TVH", 15
    words = WORDS[language]

    def company():
        return f"{rng.choice(FIRST)} {rng.choice(SECOND)} {rng.choice(ENDING)}"

    def money(cents):
        text = print_money(cents, country, language)
        return f"{text} {symbol}" if language == "fr" else symbol + text

    vendor, customer = company(), company()
    while customer == vendor:
        customer = company()
    issued = date(2026, 1, 1) + timedelta(days=rng.randrange(365))
    days = rng.choice((14, 30, 45, 60))
    due_as = rng.choice(("date", "date", "terms", "absent"))
    due = None if due_as == "absent" else issued + timedelta(days=days)
    number = None if rng.random() < 0.1 else f"{rng.choice(('INV-', 'A', '26/', ''))}{rng.randrange(10000, 99999)}"

    count = rng.randrange(8, 21) if rng.random() < 0.2 else rng.randrange(1, 7)
    lines = [(rng.choice(ITEMS), rng.randrange(1, 25), rng.randrange(250, 90000)) for _ in range(count)]
    subtotal = sum(quantity * price for _, quantity, price in lines)
    percent_off = rng.choice((5, 10)) if rng.random() < 0.2 else 0
    discount = (subtotal * percent_off + 50) // 100
    tax = ((subtotal - discount) * tax_percent + 50) // 100
    total = subtotal - discount + tax

    style = rng.choice(("words", "digits"))

    def printed(day):
        return print_date(day, country, style, language)

    terms = words["discount_terms" if rng.random() < 0.3 else "terms"].format(days)
    paid = rng.randrange(1, total) if rng.random() < 0.3 else 0
    facts = {
        "country": country, "language": language, "layout": layout, "words": words,
        "vendor": vendor, "customer": customer, "number": number, "lines": lines, "money": money,
        # Often only the city is printed. It still settles the country, as it does for a person.
        "place": city if rng.random() < 0.4 else f"{city}, {country}",
        "issued": printed(issued), "due_date": printed(due) if due_as == "date" else None,
        "net_days": days if due_as == "terms" else None,
        "due": {"date": f"{words['due']}: {due and printed(due)}", "terms": terms, "absent": None}[due_as],
        "subtotal": money(subtotal), "net": money(subtotal - discount), "tax": f"{tax_name} {tax_percent}%", "tax_amount": money(tax),
        "discount": (f"{words['discount']} {percent_off}%", f"-{money(discount)}") if discount else None,
        "total": money(total),
        "currency_note": words["currency"] if in_dollars else None,
        # Things a careless reader mistakes for the answer.
        "order": f"PO-{rng.randrange(10000, 99999)}" if rng.random() < 0.5 else None,
        "client": str(rng.randrange(10000, 99999)) if rng.random() < 0.4 else None,
        "delivered": printed(issued - timedelta(days=rng.randrange(2, 25))) if rng.random() < 0.4 else None,
        "earlier": money(total * rng.randrange(20, 300) // 100) if rng.random() < 0.3 else None,
        "paid": (money(paid), money(total - paid)) if paid else None,
    }
    answer = {
        "vendor": vendor,
        "invoice_number": number,
        "issue_date": issued.isoformat(),
        "due_date": due.isoformat() if due else None,
        "currency": "USD" if in_dollars else currency,
        "total": f"{total // 100}.{total % 100:02d}",
    }
    return facts, answer


def make_invoice(index):
    """Return (invoice, answer). The same index always gives the same pair."""
    facts, answer = describe(index)
    invoice_id = f"inv-{index:04d}"
    page = "\n".join(line for line in PAGES[facts["layout"]](facts, facts["words"]) if line is not None)
    return {"invoice_id": invoice_id, "text": page}, {"invoice_id": invoice_id, "answer": answer}


def extras(f, w):
    """Closing lines, most of which are not this invoice's total."""
    yield f["currency_note"]
    if f["earlier"]:
        yield f"{w['earlier']}: {f['earlier']}"
    if f["paid"]:
        yield f"{w['paid']}: {f['paid'][0]}"
        yield f"{w['rest']}: {f['paid'][1]}"


def classic(f, w):
    yield from (f["vendor"], f["place"], "", w["invoice"])
    yield f"{w['number']}: {f['number']}" if f["number"] else None
    yield f"{w['client']}: {f['client']}" if f["client"] else None
    yield f"{w['delivered']}: {f['delivered']}" if f["delivered"] else None
    yield f"{w['date']}: {f['issued']}"
    yield f["due"]
    yield f"{w['order']}: {f['order']}" if f["order"] else None
    yield from ("", f"{w['bill']}: {f['customer']}", "")
    for name, quantity, price in f["lines"]:
        yield f"{quantity} x {name} @ {f['money'](price)} = {f['money'](quantity * price)}"
    yield from ("", f"{w['subtotal']}: {f['subtotal']}")
    yield f"{f['discount'][0]}: {f['discount'][1]}" if f["discount"] else None
    yield from (f"{f['tax']}: {f['tax_amount']}", f"{w['total']}: {f['total']}")
    yield from extras(f, w)


def columns(f, w):
    yield f"{w['invoice']:<40}{f['issued']:>30}"
    yield f"{w['from']:<40}{w['to']}"
    yield f"{f['vendor']:<40}{f['customer']}"
    yield f["place"]
    yield f"{w['order']:<40}{f['order']}" if f["order"] else None
    yield f"{w['client']:<40}{f['client']}" if f["client"] else None
    yield f"{w['document']:<40}{f['number']}" if f["number"] else None
    yield f"{w['delivered']:<40}{f['delivered']}" if f["delivered"] else None
    yield from ("", f"{w['item']:<30}{w['quantity']:>6}{w['unit']:>16}{w['amount']:>18}", "-" * 70)
    for name, quantity, price in f["lines"]:
        yield f"{name:<30}{quantity:>6}{f['money'](price):>16}{f['money'](quantity * price):>18}"
    yield "-" * 70
    totals = ((w["subtotal"], f["subtotal"]), f["discount"], (f["tax"], f["tax_amount"]), (w["total"], f["total"]))
    for label, amount in filter(None, totals):
        yield f"{label:<40}{amount:>30}"
    yield f["due"]
    yield from extras(f, w)


def compact(f, w):
    head = [f["vendor"], f["place"], f["issued"]]
    if f["number"]:
        head.append(f"#{f['number']}")
    yield " | ".join(head)
    about = [f"{w[name]} {f[name]}" for name in ("order", "client", "delivered") if f[name]]
    yield f"{w['bill']} {f['customer']}" + (f" ({', '.join(about)})" if about else "")
    yield "; ".join(f"{name} x{quantity} {f['money'](quantity * price)}" for name, quantity, price in f["lines"])
    discount = f" - {f['discount'][0]} {f['discount'][1][1:]}" if f["discount"] else ""
    yield f"{w['subtotal']} {f['subtotal']}{discount} + {f['tax']} {f['tax_amount']} = {f['total']}"
    yield f["due"]
    yield from extras(f, w)


def letter(f, w):
    yield from (f["customer"], "", f["issued"], "", w["greeting"], "")
    subject = w["named"].format(f["number"]) if f["number"] else w["unnamed"]
    yield w["intro"].format(subject + (w["against"].format(f["order"]) if f["order"] else ""))
    for name, quantity, price in f["lines"]:
        yield f"  - {name}, {w['each']} {quantity}, {f['money'](quantity * price)}"
    yield f"  - {f['discount'][0]}: {f['discount'][1]}" if f["discount"] else None
    yield from ("", w["sum"].format(f["net"], f["tax"], f["tax_amount"], f["total"]))
    yield f"{w['client']}: {f['client']}" if f["client"] else None
    yield f"{w['delivered']}: {f['delivered']}" if f["delivered"] else None
    yield f["due"]
    yield from extras(f, w)
    yield from ("", w["bye"], f["vendor"], f["place"])


PAGES = {"classic": classic, "columns": columns, "compact": compact, "letter": letter}


def write_files(folder=DATA):
    pairs = [make_invoice(i) for i in sorted(chain(*SPLITS.values()))]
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
        print(f"{sum(map(len, SPLITS.values()))} invoices and answers written to {DATA}")


if __name__ == "__main__":
    main()
