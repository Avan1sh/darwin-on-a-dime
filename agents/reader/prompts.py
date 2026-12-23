"""Six instructions for the same job, from most to least detailed.

Each version drops something from the one before, so comparing neighbours shows
what the dropped words were worth. Once real results are recorded, never edit a
version. Add a new id instead, or old results will describe a different prompt.
"""

SHAPE = ('{"vendor": "...", "country": "...", "invoice_number": "..." or null, "issue_date": "...", '
         '"due_date": "..." or null, "net_days": 0 or null, "currency": "...", "total": "0.00"}')

PROMPTS = {
    # Every rule, with the reason or the common mistake.
    "p1": f"""You read invoices for an accounts team. Copy these facts from the invoice into this JSON shape:
{SHAPE}

Rules:
- vendor: the company that sent the invoice and wants to be paid. It is not the customer. A letter names the customer first, and the vendor signs at the end.
- country: the country of the vendor's address.
- invoice_number: exactly as printed, including any prefix. An order number (PO) is a different thing. If the invoice has no number of its own, use null.
- issue_date: the date of the invoice, copied exactly as printed. Do not reorder it or change its style.
- due_date: the date payment is due, copied in the same way, if the invoice prints one. Otherwise null. Do not guess or calculate.
- net_days: the number of days, if the invoice gives payment terms such as "net 30 days". Otherwise null.
- currency: the three-letter code, or "$" if the invoice uses that sign.
- total: the full amount of this invoice including tax. Do not subtract a deposit, and do not use a previous balance or the balance to pay. Write it as digits with a point and two decimals, such as "1234.50", whatever style the invoice uses.

Reply with the JSON object only.""",
    # The same rules without explanations.
    "p2": f"""Extract these facts from the invoice as JSON:
{SHAPE}

- vendor: the sender, not the customer. In a letter, the sender signs at the end.
- country: the vendor's.
- invoice_number: as printed. Not the order number. null if there is none.
- issue_date: as printed. Do not reorder it.
- due_date: as printed. null unless the invoice prints a date to pay by.
- net_days: N if the invoice says "net N days", otherwise null.
- currency: three-letter code, or "$".
- total: including tax, before any deposit, without any previous balance. Digits with a point, such as "1234.50".

Reply with the JSON object only.""",
    # Only the rules a reader could not work out alone.
    "p3": f"""Extract these facts from the invoice as JSON:
{SHAPE}

Use null for an invoice number or due date that is not stated. Copy dates as printed. country is the vendor's. net_days is N if the invoice says "net N days". The total includes tax and ignores deposits and previous balances.

Reply with the JSON object only.""",
    # No rules about difficult cases.
    "p4": f"""Extract these facts from the invoice as JSON. Use null for anything not stated.
{SHAPE}
Reply with the JSON object only.""",
    # The shape alone.
    "p5": f"""Extract from the invoice as JSON only:
{SHAPE}""",
    # Field names alone.
    "p6": "Invoice to JSON: vendor, country, invoice_number, issue_date, due_date, net_days, currency, total",
}

CHECK = """A first reading of the invoice gave this:
{draft}

Compare every field with the invoice and the instructions. Reply with the corrected JSON object only."""
