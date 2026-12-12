# Qwen4 and the throughput target

December 11, 2026 · External evidence and a separate
[local measurement of stock oQ8e](../../benchmarks/results/macos-2026-12-11-eyelinux/qwen4/README.md).

## What to time

[Qwen](https://huggingface.co/Qwen/Qwen4-35B-A3B) specifies 40 layers with a 3:1 mix of gated
DeltaNet and sparse attention, 3B active of 35B, another 20B n-gram table and a prediction head.
The advertised context is 1,048,576 tokens. The December 7 change replaced the MTP weights.
Pin tokenizer, model, template, draft and engine revisions separately. A silent draft change
would contaminate a comparison even if the sampled model stayed identical.

* [Splash 1.0](https://github.com/incoai/splash/blob/main/docs/performance.md) reports 210 tok/s single
  and 357 tok/s **total** for four concurrent short coding prompts on **Qwen3.6** on a 16-GPU-core
  M5 Pro. Its 32K cached replay reached 123 ms. The [M5 Max session](https://github.com/nace-ai/kapitsa/blob/main/bench/results/2026-10-25-m5-max/README.md)
  with Splash 1.4.0 reached 281.5 tok/s on a different coding test. Bandwidth alone cannot predict
  speculative acceptance, cache reuse, synchronization overhead or sustained power.
* The [Kapitsa retest](https://github.com/nace-ai/kapitsa/blob/main/bench/results/2026-11-05-m5-max-35b-cell-39f20c8/README.md)
  provides a better experimental control. Record charge source and thermal state, idle five
  minutes, then leave 120 s between three runs. Its Qwen3.6 median was 351 tok/s at temperature
  0.6 and 368.5 greedy. Its first warm series dipped to 282. Speed alone can hide instability.
* [Isochron's Qwen4 test](https://github.com/isochron-cloud/mlx-local-recipes) used the 4-bit text
  build in a CLI once for 600 generated tokens. Its separate 6-bit server benchmark reports
  60 tok/s, but [the code](https://github.com/isochron-cloud/mlx-local-recipes/blob/main/bench.py)
  counts streaming chunks including reasoning. The data labels that number chunks/s. Use final
  token usage or a matching tokenizer. Time first reasoning and first visible text separately.
* [Fits In Memory](https://www.youtube.com/watch?v=aQONO8yFQms&t=175s) reports 87.4 → 125.5 tok/s
  on Qwen4 code with two draft tokens, chassis unknown. [Samuel Gregory](https://www.youtube.com/watch?v=by-qV3QXCyE)
  reports 318 tok/s in Splash on the **14-inch**. The claimed 500–700 per conversation remains
  unverified on the requested configuration. Keep that stretch goal distinct from aggregate speed.

## Quality and weight choice

**Recommendation.** Establish the stock 8-bit reference first. Compare the 4-bit build on the
same tasks before deciding how much fidelity to trade. The mixed-precision MLX Community
[oQ8e-mtp](https://huggingface.co/mlx-community/Qwen4-35B-A3B-oQ8e-mtp) and
[oQ4e-mtp](https://huggingface.co/mlx-community/Qwen4-35B-A3B-oQ4e-mtp) list **62.053 GB**
and **35.215 GB** of weights respectively, before cache and runtime buffers. Both include vision,
n-grams and the updated MTP head. They use multiple group sizes. The suggested tokenizer path
requires model-supplied Python. Inspect the files as data only until that code is independently
reviewed and isolated. The subsequent local trial used our own data-only reader.

A [community comparison](https://www.reddit.com/r/oMLX/comments/1ydq4k3/qwen435ba3b_kl_divergence_for_various_oq_quants/)
on a **64 GB** M5 Max under oMLX 0.8.5 scored 32,736 WikiText-2 token positions. Top-choice
agreement with BF16 was 90.9% at oQ4e, 94.0% at oQ6e and 94.3% at oQ8e. Mean KL divergence was
0.0517, 0.0236 and 0.0211 respectively. This makes **6-bit** worth testing if memory limits
concurrency. Short English prose gives no verdict on long code, tool arguments or multilingual work.

The [Heabsy comparison](https://huggingface.co/heabsy/Qwen4-35B-A3B-Uncensored) scored 106,856
assistant-token positions from 64 sequences on December 4–5, using full-precision models.
These are publisher results. Compare rows within this test only.

| Variant | Mean KL from original ↓ | Top-choice agreement ↑ |
|---|---:|---:|
| Original | 0 | 100% |
| Heabsy | 0.0148 | 96.31% |
| Kitaniai | 0.0155 | 95.81% |
| synthetic0x Heretic | 0.0283 | 94.90% |
| LyJonathan | 0.0326 | 94.16% |
| OpenUncensored | 0.0566 | 92.48% |

**Candidate for a controlled comparison:** Heabsy showed the smallest reported drift of these
variants. The publisher also measured 63.7% versus 63.2% stock on 1,400 MMLU-Pro questions
and 63.7% versus 64.3% stock for exact function and argument matches on 300 conversations.
That tool dataset was used during development. This is weak evidence for an OS agent.
An [independent variant's own report](https://huggingface.co/benthecarman/Qwen4-35B-A3B-uncensored)
gives 75.68% versus 75.85% on BFCL with 1,205 prompts, using a different protocol.
No independent matched 8-bit test here establishes a modified model as the better daily choice.

Recheck on held-out harmless prompts for code, long-context lookup, grounded answers, structured
tool calls, and stopping for human approval. Score exact outputs and task success, record
unexpected calls, pin decoding parameters, and keep permissions outside the model. Measure
quality again with speculation on and off before comparing speed. No externally reported result
here proves Linux parity or authorizes a model to act on the host.
