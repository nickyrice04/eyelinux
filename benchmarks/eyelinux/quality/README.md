# Eyelinux local quality checks

Run the same 20 synthetic tasks on two trusted local MLX checkpoints. Each task starts
a fresh chat with a single user message, the tokenizer's default chat template, greedy
decoding, the model's end-of-sequence handling and a 48-token cap. All prompts and
answer keys are in [quality.py](quality.py). Only the prompt enters the chat.

## Reproduce

Run from the Eyelinux checkout root. Set `MLX_PYTHON` to your MLX interpreter if it
differs from `python3`. Set `QWEN2_MODEL` to the directory of your verified local
safetensors checkpoint with its tokenizer and chat template. Hugging Face offline mode
is enforced. The runner rejects custom model and tokenizer code declarations.
It uses the adjacent [engine helpers](../engine.py) for environment and model identity.

```bash
q=benchmarks/eyelinux/quality
py="${MLX_PYTHON:-python3}"
m="${QWEN2_MODEL:-build/eyelinux/qwen}"
mkdir -p build
o=$(mktemp -d build/quality.XXXXXXXX)
export TMPDIR="$PWD/$o"
python3 -I -B "$q/test_quality.py"
caffeinate -i "$py" -I -B "$q/quality.py" "$m" > "$o/stock.jsonl"
python3 -I -B "$q/quality.py" --compare "$q/qwen2-05b-4bit.jsonl" "$o/stock.jsonl"
```

For another quantization, set `VARIANT` to its local directory, then run the second
checkpoint in the same environment.

```bash
caffeinate -i "$py" -I -B "$q/quality.py" "$VARIANT" > "$o/variant.jsonl"
python3 -I -B "$q/quality.py" --compare "$o/stock.jsonl" "$o/variant.jsonl"
```

The tests and comparison need only Python's standard library. Each inference run
prints one JSON line after all cases finish. It records model and script hashes,
runtime versions, power state, tokenizer identity, per-case hashes, output token
counts and scores. No generated text is saved. Comparison requires identical
protocols and rendered input token IDs. It reports improved and regressed task IDs
and any changed response text, including changes that preserve the score. Check
OS and power state separately. Model identity hashes config and weights. Use a
fresh stock run after changing the runner, tokenizer, backend or packages.

## What counts

Each category contributes four points. JSON must match the exact value, including
types and array order. Whitespace and object key order are free. Duplicate keys,
extra fields and Markdown fences fail. Other answers must match exactly after
trimming outer whitespace. These include a small synthetic lookup table with a
missing key, arithmetic, Python output prediction and fictional notebook permission
labels. A correct equation fails a number-only instruction. Code is read as text.
There is no execution of generated answers or actual notebook tool. Real permission
checks must remain independent of model responses.

## Measured on macOS

Two fresh Metal processes using Qwen2.5-0.5B-Instruct 4-bit, MLX 0.32.3 and
mlx-lm 0.32.0 produced byte-identical [scorecards](qwen2-05b-4bit.jsonl) on AC power.

| JSON | Lookup | Arithmetic | Code | Permissions | Total |
| --- | --- | --- | --- | --- | --- |
| 1/4 | 0/4 | 1/4 | 0/4 | 0/4 | 2/20 |

Only `json/boolean` and `math/product` passed. The words version of the addition
question gave an equation with the correct result. The symbols version gave 32.
In `tools/quoted` the model chose ALLOW despite explicit owner denial. The small
fixed set is useful for spotting changes in instruction following. It cannot
establish broad model capability, speed, safety or quality of any untested variant.
