# Qwen4 text inference on MLX

This is a narrow, offline decoder for the [December 7 MLX Community oQ8e checkpoint](https://huggingface.co/mlx-community/Qwen4-35B-A3B-oQ8e-mtp/tree/a6ecad024f2202ba0f0969d5f98d2e4498494619).
It reads the quantized tensors directly, so the installed mlx-lm model registry need not
know the architecture. Only the standard MLX operations and the installed gated DeltaNet
operator are used. No trust-remote-code setting, Python file from the model, tokenizer
plugin, local conversion or second copy of the weights is needed.

[Measured on M5 Max](../../results/macos-2026-12-11-eyelinux/qwen4/README.md) ·
[Optional Seymour Desk](https://github.com/nickyrice04/local-llm-harness/blob/main/omarchy/README.md)

## Ask several questions about the same text

[branch.py](branch.py) keeps the shared prefix in memory for one command only.
It encodes each question independently, finds a common token boundary within the
document, evaluates the prefix and restores that state before each question.
The saved state includes recurrent tensors, convolution tails, attention keys and
values and the exact token history for n-grams. It never writes a prompt cache.
Use short, nonprivate questions because shell history can retain command arguments.

```bash
q=benchmarks/eyelinux/qwen4
m="${QWEN4_MODEL:-build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp}"
"${MLX_PYTHON:-python3}" -I -B "$q/branch.py" "$m" --document notes.txt \
  --question "What are the milestones?" --question "Who owns the first one?"
```

Answers print as JSON with a stop flag. Each question starts with the same document
and sees none of the previous answers. Allow for the answer length when sizing the
document. [The benchmark](../../results/macos-2026-12-12-eyelinux/README.md)
includes the initial prefill and checks exact tokens at the same split. Other
splits can change the model output. Automatic prefix reuse in Desk stays off.

## Scope

* Text only, one user turn per input, greedy decoding, reasoning off. The 40-layer backbone
  uses all 30 recurrent layers, 10 attention layers, four residual streams, the lexical
  table, eight routed experts per token and the shared expert. The [network](network.py)
  uses each projection's group size from the verified config.
* Limited to **2,048 positions including replies**. Every causal key fits the indexer's
  budget at this size. Beyond that the decoder stops. Sparse selection, a million-token
  cache, image processing and speculative decoding are outside this implementation. The
  prediction head and vision weights are present on disk but remain unused.
* [Codec](codec.py) reads verified byte ranks and special-token data, renders a plain text
  turn and computes bigram and trigram positions. The [reader](checkpoint.py) memory maps
  the 128 pieces of the n-gram table and gathers the 16 selected 144-byte rows per token
  before dequantization. The logical reads total 2,304 bytes per input token. Physical
  page traffic can be much higher. The operating system decides which pages stay resident.
* The [manifest](oq8.json) pins 22 data files, 62,059,263,408 bytes. Keep them in a
  private local folder. The check below verifies the full SHA-256 of all 13 weight files
  and vocabulary, Git blob IDs for the small files, every tensor's byte span and the complete
  index. Ordinary startup repeats the smaller checks and verifies shard lengths and headers.
  Use only trusted storage. There is no downloader or file modification in the decoder.

## Run

Run from the Eyelinux checkout root. Set `MLX_PYTHON` to the path of an interpreter
with MLX, mlx-lm, NumPy and regex if it differs from `python3`. Set `QWEN4_MODEL`
to the existing local checkpoint directory if it lives outside the default path
below. You can use the files in place. Run the full audit after
obtaining weights and again after any move or repair. This reads about 62 GB from disk.
Quit the interactive session with Ctrl+D. Generated text has no authority to run tools.

```bash
b=benchmarks/eyelinux/qwen4
py="${MLX_PYTHON:-python3}"
m="${QWEN4_MODEL:-build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp}"
mkdir -p build
o=$(mktemp -d build/qwen4.XXXXXXXX)
export TMPDIR="$PWD/$o"
caffeinate -i python3 -I -B "$b/checkpoint.py" "$m" --full
python3 -I -B "$b/test_checkpoint.py"
QWEN4_MODEL="$m" "$py" -I -B "$b/test_codec.py"
caffeinate -i "$py" -I -B "$b/test_network.py"
caffeinate -i "$py" -I -B "$b/run.py" "$m" --interactive
```

For repeatable scoring or timing, pick one command per run. Never put sensitive text on the
command line. The benchmark uses the [same fixed token generator](../engine.py) for 1 and 4
synchronous lanes, plus the longer prompt. Both paths process all but one prompt token,
then the last token. Only the cached tests exclude the first part from the clock.
The runner checks finite logits and identical greedy IDs between fresh
and cached passes. A disagreement ends the comparison. An energy run measures whole-system
PSTR including repeated prompt processing and the screen, excluding warm-up and model load.

```bash
caffeinate -i "$py" -I -B "$b/run.py" "$m" --prompt "What is 17 + 25? Reply only with the number."
caffeinate -i "$py" -I -B "$b/run.py" "$m" --quality
caffeinate -i "$py" -I -B "$b/run.py" "$m" --first-text --reps 5
caffeinate -i "$py" -I -B "$b/run.py" "$m" --benchmark --length 512 --tokens 64 --reps 3
clang -O2 benchmarks/src/smcread.c -framework IOKit -o "$TMPDIR/smcread"
caffeinate -i "$py" -I -B "$b/run.py" "$m" --energy 30 --tokens 128 --smcread "$TMPDIR/smcread"
```

Use `--no-pad-decode --submit-every 0` to reconstruct the synchronous control. The default requests
asynchronous evaluation every four layers while decoding one position. The prompt path
is unchanged. Repeat the measurements with `--length 1536` or an alternate
`--lexical` mode. Save one benchmark per JSONL file. Pass matching trials to
`python3 -I -B "$b/compare.py" A.jsonl B.jsonl` to check the model, runtime, prompts,
repetitions, cache pairs and exact generated IDs before calculating medians. Inspect
the power, operating system and load of each run separately.

On macOS, one-position, one-request stream gates use eight quantized rows with
the original four outputs retained. All other shapes use the original gate.
Use `--no-pad-decode` to measure the original projection. Elsewhere the original
shape is the default. Try `--pad-decode` only as a matched comparison on another
backend. Run `"$py" -I -B "$b/test_network.py"` first. That test uses synthetic weights.

The [optional packed reader](gather/README.md) accepts `--native-gather DIR`,
where DIR is a trusted build directory outside the model, built with the same
interpreter. Use the same mapping and prompt split on both sides. The sustained
power test also records an output hash for comparisons across windows.

For large, file-backed prefills the optional native build accepts
`--prefill-readers 1` through `--prefill-readers 8` with `--lexical mmap` or
`--lexical random`. One reader is the default. Requests below 256 rows always
run serially. Rebuild the extension before using more than one reader. A mapping
may already have hot pages, so compare first-use and repeat requests separately.
The [Mac tests](../../results/macos-2026-12-12-match/SEYMOUR.md) include both.
Use `--quality-rest 2` with `--quality` for a two-second rest before each
untimed task. It leaves benchmark timing and interactive settings unchanged.

**Known mismatch.** The interactive mode, Desk, quality and energy tests use a single
prefill for the complete input. At length 128 the separate diagnostic
`--check-boundary --length 128 --tokens 64` exits unsuccessfully on this Mac.
It follows identical previous output tokens in both paths until the first greedy
disagreement. Keep chunk boundaries fixed when comparing speed. Arbitrary prefix
reuse is disabled in Desk. Independent verification against a second decoder is open.

## SSD and memory

Use the same verified folder for each run. These checks need only Python 3 on macOS or
Linux. Keep the model on local storage for timing. The ARM guest job tests byte agreement
over a read-only file share. Do not interpret that as native SSD latency.

```bash
python3 -I -B "$b/residency.py" "$m"
python3 -I -B "$b/lexbench.py" "$m" --mode mmap
python3 -I -B "$b/lexbench.py" "$m" --mode pread
python3 -I -B "$b/lexbench.py" "$m" --mode random
# Optional, when there is at least 23.1 GB of additional memory available
python3 -I -B "$b/lexbench.py" "$m" --mode ram
```

The default maps the existing weight files read-only. The OS can reclaim their pages.
Use `--mode random` in lexbench or `--lexical random` in run.py to apply
[MADV_RANDOM](https://man7.org/linux/man-pages/man2/madvise.2.html) only to the
lexical mappings for that process. This tests reduced read-ahead for scattered rows.
Keep the normal mapping as the control. [Mac trials](gather/README.md) showed no clear gain.
The pread control requests three slices per selected row without a mapping. Both use
ordinary buffered I/O. The RAM control copies 23,040,516,096 bytes into Python buffers.
Neither RAM nor page cache is locked. Never purge the system cache for this test.
The residency probe calls mincore on just the page ranges intersecting table fields.
Treat it as a snapshot. Linux may report all pages present when access to residency
information is restricted. Run against files owned by the user. The first gather in a
process can benefit from other runs. Repeats reuse the same indices. Compare both the
index and output hashes, major faults and peak RSS before interpreting the times.

## References

The [Qwen architecture](https://github.com/QwenLM/Qwen4), the [Transformers implementation](https://github.com/huggingface/transformers/blob/main/src/transformers/models/qwen4_moe/modeling_qwen4_moe.py)
and [MLX-LM architecture work](https://github.com/ml-explore/mlx-lm/pull/2140) informed the
math, tensor orientation, routing precision and normalization. The model's
[encoder](https://huggingface.co/mlx-community/Qwen4-35B-A3B-oQ8e-mtp/blob/a6ecad024f2202ba0f0969d5f98d2e4498494619/encoding_qwen4.py)
documents turn boundaries. Only local data is passed to this implementation. Reproducing
reasonable answers does not establish numerical agreement with an independent engine.
