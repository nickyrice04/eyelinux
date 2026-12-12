#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Answer several independent questions on one local document, sharing one prefill."""
import argparse
from dataclasses import dataclass
from pathlib import Path
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from run import Codec, MANIFEST, decode, digest, emit_json, environment, version


@dataclass(frozen=True, eq=False)
class Prefix:
    """Single decoder, single request group. Never serialize or share between clients."""
    owner: object
    tokens: tuple
    state: tuple

    @classmethod
    def capture(cls, model, tokens):
        import mlx.core as mx
        if not 0 < len(tokens) < model.budget:
            raise ValueError("missing prefix or no room for a suffix")
        model.reset()
        model.forward([list(tokens)])
        mx.eval(model.cache)
        # Decoder replaces every leaf on forward. Keep the evaluated arrays, but
        # give each branch its own mutable dictionary and token history.
        return cls(model, tuple(tokens), tuple(model.cache.items()))

    def restore(self, model, row, boundary):
        if (model is not self.owner or boundary != len(self.tokens)
                or not 0 < boundary < len(row) <= model.budget
                or tuple(row[:boundary]) != self.tokens):
            raise ValueError("prefix, model, split or context mismatch")
        model.history = [list(self.tokens)]
        model.cache = dict(self.state)


def prepare(codec, document, questions, budget, limit):
    if not document.strip() or len(questions) < 2 or any(not q.strip() for q in questions):
        raise ValueError("need a document and at least two nonempty questions")
    # Encode whole prompts first. BPE may join characters across the boundary.
    rows = [codec.chat(document + "\n\n" + q) for q in questions]
    shared = []
    for step in zip(codec.chat(document), *rows):
        if any(token != step[0] for token in step[1:]):
            break
        shared.append(step[0])
    if not shared or any(not len(shared) < len(row) <= budget-limit for row in rows):
        raise ValueError(f"leave room for {limit} new tokens within {budget} positions")
    return rows, shared


def fixture():
    # Deterministic lookups at the beginning, middle and end, in shuffled order.
    def code(n):
        return str(100 + (n * 397 + 53) % 900)
    lines = ["Lab inventory. Each device has one access code."] + [
        f"Device {i:03d} | code {code(i)} | rack {i % 7}" for i in range(64)]
    order = (49, 3, 61, 28)
    return ("\n".join(lines),
            [f"What is the code for device {i:03d}? Reply with just the three digits in Markdown bold." for i in order],
            [f"**{code(i)}**" for i in order])


def group(model, codec, rows, shared, count, mode, expected=None):
    import mlx.core as mx
    model.reset()
    before = mx.get_active_memory()
    start = time.perf_counter()
    saved = Prefix.capture(model, shared) if mode == "reuse" else None
    stage = time.perf_counter() - start if saved else 0
    delta = mx.get_active_memory() - before if saved else 0
    results = []
    for i, row in enumerate(rows):
        ids, data = decode(model, [row], count, stop=True, codec=codec,
                           split_at=len(shared) if mode != "whole" else None, saved=saved,
                           target=expected[i] if expected else None)
        if expected is None:
            # Escape terminal controls even for model-generated text.
            emit_json(question=i+1, answer=codec.decode(ids[0]), stopped=data["stopped"])
        results.append(data)
    elapsed = time.perf_counter() - start
    model.reset()
    return dict(mode=mode, seconds=round(elapsed, 5), stage_s=round(stage, 5),
                active_delta_bytes=delta, shared_tokens=len(shared),
                processed_input=sum(len(r) for r in rows) - (len(rows)-1)*len(shared)*bool(saved),
                generated=sum(d["tokens_per_lane"] for d in results), trials=results)


def benchmark(model, codec, reps, energy_s=None, smcread=None):
    doc, qs, answers = fixture()
    rows, shared = prepare(codec, doc, qs, model.budget, 12)
    emit_json(bench="qwen4-branch-energy" if energy_s else "qwen4-branch",
              model=MANIFEST["repo"], revision=MANIFEST["revision"],
              runtime=version("mlx-omarchy") or version("mlx"), mlx_lm=version("mlx-lm"),
              **environment(), pad_decode=model.pad_decode, lexical="mmap", mtp=False,
              fixture_sha256=digest([doc, qs, answers]), reps=reps)
    # Touch the decoder and all routes before comparing steady-state requests.
    warm = group(model, codec, rows, shared, 12, "split", answers)
    if energy_s:
        from energy import sustained
        control = [d["output_sha256"] for d in warm["trials"]]
        for rep in range(reps):
            for mode in (("split", "reuse") if rep % 2 == 0 else ("reuse", "split")):
                def step():
                    result = group(model, codec, rows, shared, 12, mode, answers)
                    if [d["output_sha256"] for d in result["trials"]] != control:
                        raise ValueError("greedy tokens changed in energy window")
                    return dict(output_sha256=digest(control), tokens_per_lane=result["generated"],
                                batch=1)
                stats = sustained(step, energy_s, smcread)
                tasks, remainder = divmod(stats["output_tokens"], warm["generated"])
                if remainder or not tasks:
                    raise ValueError("partial question group")
                emit_json(rep=rep, mode=mode, environment=environment(), output_sha256=digest(control),
                          groups=tasks, joules_per_group=round(stats["J_per_output_token"] *
                                                              warm["generated"], 2), **stats)
        emit_json(finished=True, **environment())
        return
    reference = {}
    for i in range(reps):
        for j in range(3):
            mode = ("whole", "split", "reuse")[(j+i) % 3]
            stats = group(model, codec, rows, shared, 12, mode, answers)
            hashes = [(d["input_sha256"], d["output_sha256"]) for d in stats["trials"]]
            control = "whole" if mode == "whole" else "split"
            if hashes != reference.setdefault(control, hashes):
                raise ValueError("greedy tokens changed for the same prefill boundary")
            emit_json(rep=i, matches_whole=hashes == reference["whole"],
                      environment=environment(), **stats)
    emit_json(finished=True, **environment())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument("--document", type=Path)
    mode.add_argument("--benchmark", action="store_true")
    mode.add_argument("--energy", type=int, choices=(15, 30, 60),
                      help="seconds per schedule and repetition, alternating order")
    parser.add_argument("--smcread", type=Path, help="trusted project PSTR reader for macOS")
    parser.add_argument("--question", action="append", default=[])
    parser.add_argument("--tokens", type=int, choices=range(2, 513), default=96, metavar="2..512")
    parser.add_argument("--reps", type=int, choices=range(1, 6), default=3)
    args = parser.parse_args()
    if not args.document and args.question:
        parser.error("questions require --document")
    if sys.platform != "darwin" and not version("mlx-omarchy"):
        parser.error("missing MLX Vulkan runtime")
    from network import Decoder, mx
    mx.set_default_device(mx.gpu)
    codec = Codec(args.folder)
    model = Decoder(args.folder)
    try:
        if not args.document:
            benchmark(model, codec, args.reps, args.energy, args.smcread)
        else:
            rows, shared = prepare(codec, args.document.read_text(encoding="utf-8"),
                                   args.question, model.budget, args.tokens)
            group(model, codec, rows, shared, args.tokens, "reuse")
    finally:
        model.lex.close()


if __name__ == "__main__":
    main()
