import hashlib
import json
import tempfile
import unittest
from collections import Counter
from datetime import date
from pathlib import Path

from agents.invoices.baseline import solve
from agents.invoices.generate import (COUNT, COUNTRIES, KINDS, SPLITS, make_invoice, print_date,
                                      print_money, write_files)
from agents.invoices.score import FIELDS, score

ALL = [make_invoice(i) for i in range(COUNT)]
# If this changes, every earlier result was measured on different invoices.
FINGERPRINT = "bae0ceddcdf8a01cac60963a214f0aa2b16c4cc52d5bff91fe7ba64ce0bccab3"


class InvoiceTests(unittest.TestCase):
    def test_the_invoices_have_not_changed(self):
        with tempfile.TemporaryDirectory() as folder:
            write_files(folder)
            data = b"".join((Path(folder) / f"{n}.jsonl").read_bytes() for n in ("invoices", "answers"))
        self.assertEqual(hashlib.sha256(data).hexdigest(), FINGERPRINT)

    def test_splits_cover_every_invoice_once(self):
        self.assertEqual(sorted(i for split in SPLITS.values() for i in split), list(range(COUNT)))

    def test_every_split_has_an_equal_mix_of_countries(self):
        for split in SPLITS.values():
            seen = Counter(c for i in split for c in COUNTRIES if c in ALL[i][0]["text"])
            self.assertEqual(set(seen.values()), {len(split) // len(COUNTRIES)})
            self.assertEqual(len(split) % len(KINDS), 0)

    def test_no_invoice_is_repeated(self):
        self.assertEqual(len({invoice["text"] for invoice, _ in ALL}), COUNT)

    def test_the_agent_never_receives_the_answer(self):
        self.assertTrue(all(set(invoice) == {"invoice_id", "text"} for invoice, _ in ALL))

    def test_every_answer_can_be_found_on_the_page(self):
        for invoice, row in ALL:
            text, answer = invoice["text"], row["answer"]
            country = next(c for c in COUNTRIES if c in text)
            cents = int(answer["total"].replace(".", ""))
            self.assertIn(COUNTRIES[country][1] + print_money(cents, country), text)
            self.assertIn(answer["vendor"], text)
            self.assertEqual(COUNTRIES[country][0], answer["currency"])
            if answer["invoice_number"]:
                self.assertIn(answer["invoice_number"], text)
            issued = date.fromisoformat(answer["issue_date"])
            self.assertTrue(any(print_date(issued, country, s) in text for s in ("words", "digits")))
            if answer["due_date"]:
                due = date.fromisoformat(answer["due_date"])
                self.assertTrue(f"net {(due - issued).days} days" in text
                                or any(print_date(due, country, s) in text for s in ("words", "digits")))
            else:
                self.assertNotIn("Payment due", text)
                self.assertNotIn("Terms", text)

    def test_money_is_written_the_local_way(self):
        self.assertEqual(print_money(123456789, "United Kingdom"), "1,234,567.89")
        self.assertEqual(print_money(123456789, "Germany"), "1.234.567,89")
        self.assertEqual(print_money(123456789, "India"), "12,34,567.89")
        self.assertEqual(print_money(5, "India"), "0.05")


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
        search = [ALL[i] for i in SPLITS["search"]]
        right = sum(score(json.dumps(solve(None, i, None)), a["answer"])["correct"] for i, a in search)
        self.assertGreater(right, 0)
        self.assertLess(right, len(search) / 2)


if __name__ == "__main__":
    unittest.main()
