#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline Qwen4 text inference. Explicit prompt mode or local benchmarks, no tool calls."""
import argparse
import hashlib
import os
from pathlib import Path
import sys
import time

os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
HERE = Path(__file__).resolve().parent
sys.path[:0] = [str(HERE), str(HERE.parent)]
from checkpoint import MANIFEST
from codec import Codec, STOP_IDS
from engine import digest, environment, version, emit_json, prompts


def decode(model, rows, count, *, prefix=0, stop=False, codec=None, split=False, target=None,
           split_at=None, saved=None):
    import mlx.core as mx
    model.reset()
    boundary = len(rows[0])-1 if split else prefix
    if saved is not None or split_at is not None:
        if split or prefix or len(rows) != 1 or not split_at or not 0 < split_at < len(rows[0]):
            raise ValueError("expected one prompt with an explicit, interior split")
        boundary = split_at
    if prefix and prefix != boundary:
        raise ValueError("cached prefix must end on the prefill boundary")
    start = time.perf_counter()
    if saved is not None:
        saved.restore(model, rows[0], boundary)
        prefix = boundary
    elif boundary:
        model.forward([row[:boundary] for row in rows])
        mx.eval(model.cache)
        if prefix:
            start = time.perf_counter()
    outputs = [[] for _ in rows]
    first_text = None
    complete = None
    for i in range(count):
        logits = model.forward([row[boundary:] for row in rows] if not i else [[j] for j in values])
        choice = mx.argmax(logits, axis=-1)
        ok = mx.all(mx.isfinite(logits))
        mx.eval(choice, ok)
        if not ok.item():
            raise ValueError("non-finite logits")
        values = choice.tolist()
        if not i:
            first = time.perf_counter()
        if stop and values[0] in STOP_IDS:
            break
        for row, token in zip(outputs, values):
            row.append(token)
        if codec and first_text is None and codec.decode(outputs[0]).strip().strip("\ufffd"):
            first_text = time.perf_counter()
        if target and complete is None and codec.decode(outputs[0]).strip() == target:
            complete = time.perf_counter()
    end = time.perf_counter()
    n = len(outputs[0])
    batch = len(rows)
    rate = batch * (n - 1) / (end-first) if n > 1 else None
    data = dict(batch=batch, prompt_tokens=len(rows[0]), cached_tokens=prefix, tokens_per_lane=n,
                input_sha256=digest(rows), output_sha256=digest(outputs),
                first_token_ms=round(1000*(first-start), 3),
                prefill_incl_first_tps=round(batch*(len(rows[0])-prefix)/(first-start), 2),
                decode_aggregate_tps=round(rate, 2) if rate else None,
                end_to_end_s=round(end-start, 4))
    if codec:
        data["first_text_ms"] = round(1000*(first_text-start), 3) if first_text else None
        data["stopped"] = values[0] in STOP_IDS
    if target:
        if not complete or codec.decode(outputs[0]).strip() != target or not data["stopped"]:
            raise ValueError("wrong or incomplete response")
        data["complete_answer_ms"] = round(1000*(complete-start), 3)
    return outputs, data


def check_boundary(model, rows, count):
    """Teacher-force the same continuation and report the first greedy disagreement."""
    from mlx import core as mx
    def trajectory(split, targets):
        model.reset()
        if split:
            model.forward([r[:-1] for r in rows])
            mx.eval(model.cache)
        batch = [r[-1:] for r in rows] if split else rows
        history = []
        for i in range(count):
            y = model.forward(batch).astype(mx.float32)
            top = mx.argmax(y, axis=-1)
            mx.eval(y, top)
            if not mx.all(mx.isfinite(y)).item():
                raise ValueError("non-finite logits")
            history.append((y, top.item()))
            batch = [[targets[i][1] if split else top.item()]]
        return history
    a = trajectory(False, None)
    b = trajectory(True, a)
    for i, ((x, u), (y, v)) in enumerate(zip(a, b)):
        if u != v:
            return dict(first_difference=i+1,
                        full_margin=(x[0,u] - x[0,v]).item(),
                        split_margin=(y[0,v] - y[0,u]).item(),
                        max_logit_difference=mx.max(mx.abs(x-y)).item())
    return dict(first_difference=None)


def run_checks(model, codec, pause_s=0):
    sys.path.insert(0, str(HERE.parent / "quality"))
    import quality
    cases = {}
    for name, (text, expected) in quality.CASES.items():
        if pause_s:
            time.sleep(pause_s)
        ids = codec.chat(text)
        outputs, timing = decode(model, [ids], quality.LIMIT, stop=True, codec=codec)
        response = codec.decode(outputs[0])
        cases[name] = {"pass": quality.score(name, response), "input_sha256": digest(ids),
                       "output_sha256": digest(response), "tokens": len(outputs[0])}
    emit_json(bench="qwen4-quality", task_source=hashlib.sha256(
        Path(quality.__file__).read_bytes()).hexdigest(), scores=quality.totals(cases), rows=cases)


def main():
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("folder", type=Path)
    mode = ap.add_mutually_exclusive_group(required=True)
    mode.add_argument("--prompt", help="nonprivate single turn")
    mode.add_argument("--interactive", action="store_true", help="independent single turns, Ctrl+D exits")
    mode.add_argument("--benchmark", action="store_true")
    mode.add_argument("--check-boundary", action="store_true")
    mode.add_argument("--first-text", action="store_true", help="time first text and the full correct answer")
    mode.add_argument("--quality", action="store_true")
    mode.add_argument("--energy", type=int, choices=(15, 30, 60))
    ap.add_argument("--smcread", type=Path)
    ap.add_argument("--native-gather", type=Path, help="trusted local build of gather/eye_gather.c")
    ap.add_argument("--prefill-readers", type=int, choices=range(1, 9), default=1,
                    help="readers including caller for native mapped gathers of at least 256 rows")
    ap.add_argument("--quality-rest", type=int, choices=range(11), default=0,
                    help="optional recovery seconds before each untimed quality task")
    ap.add_argument("--pad-decode", action=argparse.BooleanOptionalAction, default=None,
                    help="eight-row stream gates for one-token, one-lane decode (default on macOS)")
    ap.add_argument("--lexical", choices=("mmap", "random", "ram", "pread"), default="mmap",
                    help="default mapping, random-access advice, full RAM copy or positional reads")
    ap.add_argument("--submit-every", type=int, choices=(0, 1, 2, 4, 8, 16), default=4,
                    help="queue Metal work every N layers for decode, 0 disables")
    ap.add_argument("--tokens", type=int, choices=range(2, 513), default=64, metavar="2..512")
    ap.add_argument("--reps", type=int, choices=range(1, 6), default=3)
    ap.add_argument("--length", type=int, choices=(128, 512, 1024, 1536), default=512)
    args = ap.parse_args()
    if args.quality_rest and not args.quality:
        ap.error("--quality-rest only applies to --quality")
    if args.prefill_readers > 1 and (args.native_gather is None or args.lexical not in ("mmap", "random")):
        ap.error("multiple readers require --native-gather and a mapped lexical table")
    if sys.platform != "darwin" and not version("mlx-omarchy"):
        ap.error("missing MLX Vulkan runtime")
    from network import Decoder, mx
    mx.set_default_device(mx.gpu)
    t = time.perf_counter()
    folder = args.folder.resolve(strict=True)
    codec = Codec(folder)
    net = Decoder(folder, mode=args.lexical, submit_every=args.submit_every,
                  native=args.native_gather, pad_decode=args.pad_decode, prefill_readers=args.prefill_readers)
    load_s = round(time.perf_counter()-t, 3)
    meta = dict(bench="qwen4", model=MANIFEST["repo"], revision=MANIFEST["revision"],
                runtime=version("mlx-omarchy") or version("mlx"), mlx_lm=version("mlx-lm"),
                backend="metal" if sys.platform == "darwin" else "vulkan", mtp=False,
                lexical=args.lexical, submit_every=args.submit_every, native_gather=bool(args.native_gather),
                pad_decode=net.pad_decode, prefill_readers=args.prefill_readers)
    emit_json(**meta, **environment(), load_s=load_s)
    try:
        if args.interactive or args.prompt is not None:
            while True:
                if args.interactive:
                    try:
                        prompt = input("You › ")
                    except EOFError:
                        break
                else:
                    prompt = args.prompt
                ids = codec.chat(prompt)
                if not prompt.strip() or len(ids)+args.tokens > net.budget:
                    if args.interactive:
                        print("Enter a shorter, nonempty message.")
                        continue
                    ap.error("empty or excessive prompt")
                output, timing = decode(net, [ids], args.tokens, stop=True, codec=codec)
                answer = codec.decode(output[0])
                if args.interactive:
                    # Print plain text only, with no terminal escape characters.
                    print("Qwen › " + "".join(c if c.isprintable() or c == "\n" else " " for c in answer))
                else:
                    emit_json(**timing, answer=answer)
                    break
            return
        if args.quality:
            return run_checks(net, codec, args.quality_rest)
        decode(net, [codec.chat("Reply only with blue.")], 3)
        if args.first_text:
            rows = [codec.chat("What is 17 + 25? Reply only with the number.")]
            for rep in range(args.reps):
                for cached in ((False, True) if rep%2 == 0 else (True, False)):
                    out, data = decode(net, rows, 16, prefix=len(rows[0])-1 if cached else 0,
                                       stop=True, codec=codec, split=True, target="42")
                    if not cached and not rep:
                        expected = out
                    if out != expected:
                        raise ValueError("changed answer tokens")
                    emit_json(**meta, **data, rep=rep, protocol="split-text")
            return
        if args.check_boundary:
            rows = prompts(args.length, 1, 248320)
            result = check_boundary(net, rows, args.tokens)
            emit_json(**meta, **result, prompt_tokens=args.length, input_sha256=digest(rows),
                      steps=args.tokens, protocol="whole-vs-split")
            if result["first_difference"]:
                raise SystemExit("STOP: prompt partition changed greedy output")
            return
        if args.energy:
            from energy import sustained
            rows = prompts(128, 1, 248320)
            reference = None
            def step():
                nonlocal reference
                row = decode(net, rows, args.tokens)[1]
                if reference is None:
                    reference = row["output_sha256"]
                return row
            energy = sustained(step, args.energy, args.smcread)
            emit_json(**meta, **energy, output_sha256=reference,
                      tokens_per_lane=args.tokens, prompt_tokens=128, input_sha256=digest(rows))
            return
        reference = {}
        for rep in range(args.reps):
            for batch, length in dict.fromkeys(((1,128), (4,128), (1,args.length))):
                rows = prompts(length, batch, 248320)
                for cached in ((False,True) if rep%2 == 0 else (True,False)):
                    out, data = decode(net, rows, args.tokens, prefix=length-1 if cached else 0,
                                       split=True)
                    matches = out == reference.setdefault(data["input_sha256"], out)
                    emit_json(**meta, **data, rep=rep, matches_first=matches, protocol="split-last")
                    if not matches:
                        raise SystemExit("STOP: different greedy result for identical input")
    finally:
        net.lex.close()


if __name__ == "__main__":
    main()
