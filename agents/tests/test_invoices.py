import hashlib
import json
import re
import tempfile
import unittest
from collections import Counter
from datetime import date, timedelta
from pathlib import Path

from agents.invoices.baseline import solve
from agents.invoices.generate import COUNTRIES, KINDS, SPLITS, describe, make_invoice, print_money, write_files
from agents.invoices.score import FIELDS, score

NUMBERS = sorted(i for split in SPLITS.values() for i in split)
ALL = [make_invoice(i) for i in NUMBERS]
FACTS = [describe(i)[0] for i in NUMBERS]
COUNT = len(NUMBERS)
# If this changes, every earlier result was measured on different invoices.
FINGERPRINT = "6da1322ce80f372838ba2169a99ccb49c7a4bd49e6ccfe060b298005a9d044f9"


class InvoiceTests(unittest.TestCase):
    def test_the_invoices_have_not_changed(self):
        with tempfile.TemporaryDirectory() as folder:
            write_files(folder)
            data = b"".join((Path(folder) / f"{n}.jsonl").read_bytes() for n in ("invoices", "answers"))
        self.assertEqual(hashlib.sha256(data).hexdigest(), FINGERPRINT)

    def test_no_invoice_is_in_two_splits(self):
        self.assertEqual(len(set(NUMBERS)), COUNT)

    def test_every_split_has_an_equal_mix_of_countries(self):
        for split in SPLITS.values():
            seen = Counter(describe(i)[0]["country"] for i in split)
            self.assertEqual(set(seen.values()), {len(split) // len(COUNTRIES)})
            self.assertEqual(len(split) % len(KINDS), 0)

    def test_no_invoice_is_repeated(self):
        self.assertEqual(len({invoice["text"] for invoice, _ in ALL}), COUNT)

    def test_the_agent_never_receives_the_answer(self):
        self.assertTrue(all(set(invoice) == {"invoice_id", "text"} for invoice, _ in ALL))

    def test_every_answer_can_be_found_on_the_page(self):
        for (invoice, row), facts in zip(ALL, FACTS):
            text, answer = invoice["text"], row["answer"]
            for fact in ("vendor", "number", "place", "issued", "due", "total", "currency_note"):
                if facts[fact]:
                    self.assertIn(facts[fact], text)
            self.assertEqual((facts["vendor"], facts["number"]), (answer["vendor"], answer["invoice_number"]))
            usual = COUNTRIES[facts["country"]][0]
            self.assertEqual(answer["currency"], "USD" if facts["currency_note"] else usual)
            self.assertEqual(re.sub(r"\D", "", facts["total"]), answer["total"].replace(".", ""))
            issued = date.fromisoformat(answer["issue_date"])
            if facts["net_days"]:
                self.assertEqual(answer["due_date"], (issued + timedelta(days=facts["net_days"])).isoformat())
                self.assertIn(str(facts["net_days"]), facts["due"])
            else:
                self.assertEqual(answer["due_date"] is None, facts["due"] is None)

    def test_the_sums_add_up(self):
        for facts, (_, row) in zip(FACTS, ALL):
            def cents(text):
                return int(re.sub(r"\D", "", text))

            discount = cents(facts["discount"][1]) if facts["discount"] else 0
            self.assertEqual(sum(quantity * price for _, quantity, price in facts["lines"]), cents(facts["subtotal"]))
            self.assertEqual(cents(facts["subtotal"]) - discount, cents(facts["net"]))
            self.assertEqual(cents(facts["net"]) + cents(facts["tax_amount"]), cents(row["answer"]["total"].replace(".", "")))

    def test_every_difficulty_is_common_but_not_the_rule(self):
        share = {name: sum(bool(facts[name]) for facts in FACTS) / COUNT
                 for name in ("order", "client", "delivered", "earlier", "paid", "discount", "net_days")}
        share["no country"] = sum(facts["country"] not in facts["place"] for facts in FACTS) / COUNT
        share["not English"] = sum(facts["language"] != "en" for facts in FACTS) / COUNT
        share["long"] = sum(len(facts["lines"]) > 6 for facts in FACTS) / COUNT
        for name, value in share.items():
            self.assertTrue(0.1 < value < 0.6, (name, value))

    def test_money_is_written_the_local_way(self):
        self.assertEqual(print_money(123456789, "United Kingdom"), "1,234,567.89")
        self.assertEqual(print_money(123456789, "Germany"), "1.234.567,89")
        self.assertEqual(print_money(123456789, "India"), "12,34,567.89")
        self.assertEqual(print_money(5, "India"), "0.05")
        self.assertEqual(print_money(123456789, "Canada", "fr"), "1 234 567,89")


class ScoreTests(unittest.TestCase):
    truth = {"vendor": "Larkfield Paper & Sons", "invoice_number": None, "issue_date": "2026-03-04",
             "due_date": "2026-04-03", "currency": "GBP", "total": "1234.50"}

    def marks(self, **changes):
        return score(json.dumps({**self.truth, **changes}), self.truth)

    def test_a_perfect_reply(self):
        self.assertTrue(self.marks()["correct"])

    def test_wrapping_is_forgiven(self):
        reply = "Here {as asked}:\n```json\n" + json.dumps(self.truth) + "\n```\nDone."
        self.assertTrue(score(reply, self.truth)["correct"])
        self.assertTrue(self.marks(vendor=" larkfield  PAPER & sons ")["correct"])

    def test_the_last_answer_counts(self):
        right, wrong = json.dumps(self.truth), json.dumps({**self.truth, "total": "1.00"})
        self.assertTrue(score(f"Draft: {wrong}\nCorrected: {right}\nNotes: {{}}", self.truth)["correct"])
        self.assertFalse(score(f"{right} or maybe {wrong}", self.truth)["correct"])

    def test_an_unquoted_invoice_number_matches(self):
        truth = {**self.truth, "invoice_number": "57012"}
        for given, expected in ((57012, True), ("57012", True), (57013, False), (True, False)):
            self.assertEqual(score(json.dumps({**truth, "invoice_number": given}), truth)["correct"], expected)

    def test_equal_amounts_match(self):
        for total in ("1234.5", 1234.5, "1234.500"):
            self.assertTrue(self.marks(total=total)["correct"], total)

    def test_wrong_values_are_not_forgiven(self):
        for field, value in (("total", "1234.51"), ("total", "1,234.50"), ("total", "NaN"), ("total", None),
                             ("total", True), ("issue_date", "2026-04-03"), ("issue_date", "4 March 2026"),
                             ("invoice_number", "PO-55555"), ("invoice_number", ""), ("due_date", None),
                             ("vendor", ["Larkfield"])):
            result = self.marks(**{field: value})
            self.assertFalse(result["correct"], (field, value))
            self.assertEqual([f for f in FIELDS if not result["fields"][f]], [field])

    def test_a_missing_field_is_wrong_even_if_the_answer_is_absent(self):
        given = {k: v for k, v in self.truth.items() if k != "invoice_number"}
        self.assertFalse(score(json.dumps(given), self.truth)["correct"])

    def test_a_reply_without_an_answer_is_wrong_and_does_not_crash(self):
        for reply in ("", "I cannot read this.", "{", "{" * 5000, '{"a":' * 5000, "[1, 2]", "{}"):
            result = score(reply, self.truth)
            self.assertEqual((result["correct"], result["error"]), (False, "no_answer"))


class BaselineTests(unittest.TestCase):
    def test_simple_patterns_solve_some_invoices_but_not_most(self):
        search = [make_invoice(i) for i in SPLITS["search"]]
        right = sum(score(json.dumps(solve(None, i, None)), a["answer"])["correct"] for i, a in search)
        self.assertGreater(right, 0)
        self.assertLess(right, len(search) / 2)


if __name__ == "__main__":
    unittest.main()
