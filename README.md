# costrep-cli

Point it at a jsonl usage log and a json price table. It prints what each day and model actually cost.

```console
$ python -m costrep.cli usage.jsonl --prices prices.json
day         model        input    output    cost
2024-05-01  gpt-4o-mini  18200      4100  $0.0052
2024-05-01  llama-3-70b  51000      9000  $0.0372
2024-05-02  gpt-4o-mini   9300      2200  $0.0027

total cost: $0.0451
```

## Input

`usage.jsonl`, one object per line:

```json
{"ts": "2024-05-01T09:12:44Z", "model": "gpt-4o-mini", "input_tokens": 18200, "output_tokens": 4100}
{"day": "2024-05-01", "model": "llama-3-70b", "input_tokens": 51000, "output_tokens": 9000}
```

`day` wins when present, otherwise the first ten characters of `ts` are used. Blank lines are skipped. Tokens default to 0 and must be non-negative integers.

`prices.json`, keyed by model, priced per million tokens:

```json
{
  "gpt-4o-mini": {"input": 0.15, "output": 0.60},
  "llama-3-70b": {"input": 0.59, "output": 0.79}
}
```

## Options

| flag | meaning |
| --- | --- |
| `--prices PATH` | price table, required |
| `--model NAME` | keep one model, repeatable |
| `--json` | dump rows and total instead of a table |
| `--per-million N` | change the token unit, default 1000000 |

Exit codes: 0 on success, 2 on unreadable files or bad records. Models missing from the price table still show their tokens and get an `(unpriced)` suffix.

## How it works

Records land in an in-memory sqlite table, get left-joined against the price table, and come back grouped by `(day, model)`. Cost is `sum(input * input_price / unit) + sum(output * output_price / unit)`. No files are written and nothing is cached between runs.

## Tests

```console
$ python -m unittest discover -s tests -v
```

## Limits

- No streaming: the whole log is parsed before anything prints.
- Prices are static, so a mid-month rate change is not modelled.
- Dates are taken at face value, no timezone shifting.

MIT licensed. Clone it with `git clone https://github.com/olmurka/costrep-cli` if you want to poke at it.
