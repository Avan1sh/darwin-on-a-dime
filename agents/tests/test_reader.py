import json
import unittest
from itertools import product
from pathlib import Path

from agents.invoices.generate import SPLITS, describe, make_invoice
from agents.invoices.score import score
from agents.reader.prompts import PROMPTS
from agents.reader.solve import EXAMPLES, iso_date, plain_amount, solve, tidy, trim, worked_examples

GENOME = {"prompt_id": "p2", "examples": 0, "input_mode": "full", "checking_step": False}
INVOICE, ROW = make_invoice(0)
ANSWER = ROW["answer"]


class FakeModel:
    """Gives the prepared replies in order and remembers every prompt."""

    def __init__(self, *replies):
        self.replies, self.prompts = list(replies), []

    def __call__(self, prompt):
        self.prompts.append(prompt)
        return self.replies.pop(0)


def run(*replies, **genes):
    model = FakeModel(*replies)
    return solve({**GENOME, **genes}, INVOICE, model), model.prompts


class SolveTests(unittest.TestCase):
    def test_a_good_reply_scores_as_correct(self):
        result, prompts = run(f"Sure!\n```json\n{json.dumps(ANSWER)}\n```")
        self.assertTrue(score(json.dumps(result), ANSWER)["correct"])
        self.assertEqual(len(prompts), 1)
        self.assertIn(INVOICE["text"], prompts[0])

    def test_the_result_can_be_written_as_json_even_if_the_total_is_a_number(self):
        reply = json.dumps(ANSWER).replace(f'"{ANSWER["total"]}"', ANSWER["total"])
        result, _ = run(reply)
        self.assertEqual(json.loads(json.dumps(result)), ANSWER)

    def test_amounts_are_tidied_without_changing_their_value(self):
        for given, plain in (("16.230,68", "16230.68"), ("€16.230,68", "16230.68"), ("12,34,567.89", "1234567.89"),
                             ("1,234.50 USD", "1234.50"), ("1234.5", "1234.5"), ("1,234", "1234"), ("89", "89"),
                             ("1234.50", "1234.50"), ("1 234,50 $", "1234.50"), ("12 34", "12 34"), ("-5.00", "-5.00"), ("none", "none"),
                             ("", "")):
            self.assertEqual(plain_amount(given), plain, given)

    def test_a_clear_currency_symbol_becomes_its_code_but_a_dollar_sign_does_not(self):
        for given, code in (("₹", "INR"), ("€", "EUR"), ("$", "$"), ("GBP", "GBP")):
            self.assertEqual(run(json.dumps({"currency": given}))[0], {"currency": code})

    def test_a_dollar_sign_follows_the_country(self):
        for given, country, page, code in (
                ("$", "United States", "$5", "USD"), ("$", "U.S.A.", "$5", "USD"), ("$", "Canada", "$5", "CAD"),
                ("USD", "Canada", "$5", "CAD"),  # the page has only a bare "$", so the model guessed
                ("USD", "Canada", "US$5", "USD"), ("USD", "Canada", "5 USD", "USD"),  # the page says so
                ("$", "Canada", "All amounts are in US dollars (USD).", "USD"), ("$", "Canada", "CA$5", "CAD"),
                ("$", None, "$5", "$"), ("EUR", "Canada", "$5", "EUR")):
            self.assertEqual(tidy({"currency": given, "country": country}, page), {"currency": code}, (given, country))

    def test_printed_dates_are_read_the_local_way(self):
        for given, abroad, american in (
                ("04/06/2026", "2026-06-04", "2026-04-06"), ("4.6.2026", "2026-06-04", "2026-04-06"),
                ("4 June 2026", "2026-06-04", "2026-06-04"), ("June 4, 2026", "2026-06-04", "2026-06-04"),
                ("2026-06-04", "2026-06-04", "2026-06-04"), ("25/12/2026", "2026-12-25", "25/12/2026"),
                ("14. März 2026", "2026-03-14", "2026-03-14"),
                ("1 août 2026", "2026-08-01", "2026-08-01"), ("6 juillet 2026", "2026-07-06", "2026-07-06"),
                ("2 juin 2026", "2026-06-02", "2026-06-02"), ("June 2026", "June 2026", "June 2026"), ("4 Foo 2026", "4 Foo 2026", "4 Foo 2026"), ("", "", "")):
            self.assertEqual((iso_date(given, False), iso_date(given, True)), (abroad, american), given)
        answer = {"country": "United States", "issue_date": "04/06/2026", "due_date": "05/06/2026"}
        self.assertEqual(tidy(answer, ""), {"issue_date": "2026-04-06", "due_date": "2026-05-06"})

    def test_an_order_number_is_not_an_invoice_number(self):
        for given, kept in (("PO-77382", None), ("PO 77382", None), ("POL-12", "POL-12"), ("#26/32704", "26/32704"), (39382, 39382), (None, None)):
            self.assertEqual(tidy({"invoice_number": given}, ""), {"invoice_number": kept})

    def test_copying_what_is_printed_is_always_enough(self):
        for index in SPLITS["choose"]:
            facts, answer = describe(index)
            copied = {"country": facts["country"], "issue_date": facts["issued"], "due_date": facts["due_date"],
                      "net_days": facts["net_days"], "total": facts["total"], "currency": "$"}
            result = tidy(copied, make_invoice(index)[0]["text"])
            for field in ("issue_date", "due_date", "total"):
                self.assertEqual(result[field], answer[field])
            if "$" in facts["total"]:
                self.assertEqual(result["currency"], answer["currency"])

    def test_code_works_out_the_due_date_from_payment_terms(self):
        page = "Terms: net 30 days"
        for given, due in (({"net_days": 30}, "2026-12-07"), ({"net_days": "30"}, "2026-12-07"),
                           ({"net_days": 45}, None),  # the invoice does not say 45
                           ({"net_days": None}, None), ({}, None), ({"net_days": True}, None),
                           ({"net_days": 30, "issue_date": "7 Nov"}, None),
                           ({"net_days": 30, "issue_date": None}, None)):
            answer = {"issue_date": "2026-11-07", "due_date": None, **given}
            self.assertEqual(tidy(answer, page)["due_date"], due, given)
        printed = {"issue_date": "2026-11-07", "due_date": "2026-12-01", "net_days": None}
        self.assertEqual(tidy(printed, page)["due_date"], "2026-12-01")

    def test_worked_examples_show_the_terms_and_not_the_sum(self):
        for index in EXAMPLES:
            invoice, row = make_invoice(index)
            shown = next(e for e in worked_examples(3, "full") if invoice["text"] in e)
            given = json.loads(shown.split("\n")[-1])
            self.assertEqual(tidy(given, invoice["text"]), row["answer"])

    def test_extra_fields_are_dropped(self):
        result, _ = run(json.dumps({**ANSWER, "notes": "hello"}))
        self.assertEqual(result, ANSWER)

    def test_no_usable_answer_is_an_empty_result(self):
        for reply in ("", "Sorry, I cannot help.", '{"vendor": "cut sho'):
            self.assertEqual(run(reply)[0], {})

    def test_the_checking_step_can_correct_the_first_answer(self):
        draft = {**ANSWER, "total": "1.00"}
        result, prompts = run(json.dumps(draft), json.dumps(ANSWER), checking_step=True, examples=3)
        self.assertEqual(result, ANSWER)
        self.assertIn(json.dumps(draft, ensure_ascii=False), prompts[1])
        self.assertIn(INVOICE["text"], prompts[1])
        self.assertLess(len(prompts[1]), len(prompts[0]))

    def test_a_useless_check_keeps_the_first_answer(self):
        self.assertEqual(run(json.dumps(ANSWER), "Looks right to me.", checking_step=True)[0], ANSWER)

    def test_a_check_may_send_only_the_changed_field(self):
        draft = {**ANSWER, "total": "1.00"}
        fixed = json.dumps({"total": ANSWER["total"]})
        self.assertEqual(run(json.dumps(draft), fixed, checking_step=True)[0], ANSWER)

    def test_every_genome_the_contract_allows_works(self):
        schema = Path(__file__).resolve().parents[2] / "contracts" / "genome.schema.json"
        genes = json.loads(schema.read_text(encoding="utf-8"))["properties"]
        for examples, mode, check in product(genes["examples"]["enum"], genes["input_mode"]["enum"], (False, True)):
            for prompt_id in PROMPTS:
                result, prompts = run(*[json.dumps(ANSWER)] * 2, prompt_id=prompt_id, examples=examples,
                                      input_mode=mode, checking_step=check)
                self.assertEqual(result, ANSWER)
                self.assertEqual(len(prompts), 1 + check)

    def test_errors_from_call_model_reach_the_runner(self):
        class CannotAfford(Exception):
            pass

        def refuse(prompt):
            raise CannotAfford

        with self.assertRaises(CannotAfford):
            solve(GENOME, INVOICE, refuse)


class PromptTests(unittest.TestCase):
    def test_each_version_is_shorter_than_the_one_before(self):
        lengths = [len(text) for text in PROMPTS.values()]
        self.assertEqual(lengths, sorted(lengths, reverse=True))
        self.assertEqual(len(set(lengths)), len(lengths))

    def test_examples_are_never_test_questions(self):
        self.assertFalse(any(index in split for index in EXAMPLES for split in SPLITS.values()))

    def test_examples_show_the_difficult_cases(self):
        pages, answers = zip(*(make_invoice(i) for i in EXAMPLES))
        answers = [row["answer"] for row in answers]
        self.assertTrue(any(a["invoice_number"] is None for a in answers))
        self.assertIn('"due_date": null, "currency": "CAD"', worked_examples(3, "full")[1])
        self.assertIn('"net_days": 45', worked_examples(3, "full")[1])
        self.assertIn("RECHNUNG", pages[2]["text"])
        self.assertEqual({a["currency"] for a in answers}, {"USD", "CAD", "EUR"})

    def test_examples_follow_the_input_mode(self):
        self.assertEqual([len(worked_examples(n, "full")) for n in (0, 1, 3)], [0, 1, 3])
        self.assertLess(len("".join(worked_examples(3, "trimmed"))), len("".join(worked_examples(3, "full"))))


class TrimTests(unittest.TestCase):
    def test_trimming_never_cuts_an_answer(self):
        # Not checked on the unseen split, which must not influence the design.
        for index in (*SPLITS["search"], *SPLITS["choose"]):
            short, facts = trim(make_invoice(index)[0]["text"]), describe(index)[0]
            for fact in ("vendor", "place", "number", "issued", "due", "total", "currency_note"):
                if facts[fact]:
                    self.assertIn(facts[fact], short, index)

    def test_trimming_saves_text(self):
        pages = [make_invoice(i)[0]["text"] for i in SPLITS["search"]]
        self.assertLess(sum(len(trim(p)) for p in pages), 0.75 * sum(map(len, pages)))

    def test_columns_stay_apart(self):
        self.assertEqual(trim("Us Ltd          Them Ltd\n-----\n"), "Us Ltd  Them Ltd")


if __name__ == "__main__":
    unittest.main()
