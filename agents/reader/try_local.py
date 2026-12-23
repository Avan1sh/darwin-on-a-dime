"""Try the agent on the 40 search invoices with a free model on your own computer.

    ollama pull gemma3:4b
    python -m agents.reader.try_local --model gemma3:4b --prompt p2 --invoices 10

Works with any server that speaks the OpenAI chat format, such as Ollama or LM Studio.
A model on your computer is not the same as the one on AWS, so use this to improve
prompts and find bugs, not to report results.
"""

import argparse
import json
import time
import urllib.request
from collections import Counter

from ..invoices.generate import SPLITS, make_invoice
from ..invoices.score import FIELDS, score
from .prompts import PROMPTS
from .solve import solve


def make_call_model(url, model, max_output_tokens, used):
    """A stand-in for KV's call_model. Adds the tokens of every call to `used`."""
    def call_model(prompt):
        body = {"model": model, "temperature": 0, "max_tokens": max_output_tokens,
                "messages": [{"role": "user", "content": prompt}]}
        request = urllib.request.Request(f"{url}/chat/completions", json.dumps(body).encode(),
                                         {"Content-Type": "application/json"})
        with urllib.request.urlopen(request, timeout=600) as response:
            reply = json.load(response)
        used["in"] += reply["usage"]["prompt_tokens"]
        used["out"] += reply["usage"]["completion_tokens"]
        return reply["choices"][0]["message"]["content"] or ""
    return call_model


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--model", required=True)
    parser.add_argument("--url", default="http://localhost:11434/v1", help="default: Ollama")
    parser.add_argument("--prompt", choices=PROMPTS, default="p2")
    parser.add_argument("--examples", type=int, choices=(0, 1, 3), default=0)
    parser.add_argument("--trimmed", action="store_true")
    parser.add_argument("--check", action="store_true")
    parser.add_argument("--max-output-tokens", type=int, default=300)
    parser.add_argument("--invoices", type=int, choices=range(1, len(SPLITS["search"]) + 1),
                        default=len(SPLITS["search"]), metavar="N", help="1 to 40, default 40")
    args = parser.parse_args()

    genome = {"prompt_id": args.prompt, "examples": args.examples, "checking_step": args.check,
              "input_mode": "trimmed" if args.trimmed else "full"}
    used, right, correct, started = Counter(), Counter(), 0, time.time()
    call_model = make_call_model(args.url, args.model, args.max_output_tokens, used)
    for index in SPLITS["search"][:args.invoices]:
        invoice, row = make_invoice(index)
        given = solve(genome, invoice, call_model)
        marks = score(json.dumps(given), row["answer"])
        correct += marks["correct"]
        right.update(field for field, ok in marks["fields"].items() if ok)
        wrong = [f"{field}: {given.get(field, 'missing')!r}, should be {row['answer'][field]!r}"
                 for field, ok in marks["fields"].items() if not ok]
        print(f"{invoice['invoice_id']}  {'; '.join(wrong) or 'correct'}", flush=True)

    n = args.invoices
    print(f"\n{correct} of {n} invoices fully right. Per field: "
          + ", ".join(f"{field} {right[field]}" for field in FIELDS))
    print(f"Per invoice: {used['in'] / n:.0f} tokens in, {used['out'] / n:.0f} out, "
          f"{(time.time() - started) / n:.1f} seconds")


if __name__ == "__main__":
    main()
