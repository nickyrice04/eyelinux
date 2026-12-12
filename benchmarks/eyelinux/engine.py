#!/usr/bin/env python3
# SPDX-License-Identifier: MIT
"""Offline greedy MLX inference and timing for local text models, including a routed MoE fixture."""
import argparse
from hashlib import sha256
from importlib import metadata
import json
import os
from pathlib import Path
import platform
import subprocess
import sys
import time


def identity(folder):
    result = sha256()
    for path in [folder / "config.json", *sorted(folder.glob("model*.safetensors"))]:
        result.update(path.name.encode() + b"\0")
        with path.open("rb") as stream:
            for block in iter(lambda: stream.read(1 << 20), b""):
                result.update(block)
    return result.hexdigest()


def version(package):
    try:
        return metadata.version(package)
    except metadata.PackageNotFoundError:
        return None


def environment():
    if sys.platform == "darwin":
        supply = subprocess.check_output(["pmset", "-g", "batt"], text=True).splitlines()[0]
        mode = [l.strip() for l in subprocess.check_output(["pmset", "-g"], text=True).splitlines()
                if "powermode" in l]
        return dict(os="macOS " + platform.mac_ver()[0], power=supply, mode=mode or None)
    supplies = Path("/sys/class/power_supply")
    sources = [(s / "status").read_text().strip() for s in supplies.glob("*") if (s / "status").is_file()]
    governors = sorted({g.read_text().strip() for g in
                        Path("/sys/devices/system/cpu/cpufreq").glob("policy*/scaling_governor")})
    return dict(os=platform.system() + " " + platform.release(), power=sources or None,
                mode=governors or None)


def prompts(n, batch, vocab):
    # Identical token sequences regardless of tokenizer. Each lane has a distinct input.
    return [[(i * 37 + i // 17 + 53 * lane) % (min(vocab, 4096) - 16) + 16
             for i in range(n)] for lane in range(batch)]


def digest(ids):
    return sha256(json.dumps(ids, separators=(",", ":")).encode()).hexdigest()


def generate(model, rows, count, *, ahead=False, cached=False):
    """One prefill and a fixed number of greedy steps. Keep a single outstanding GPU step."""
    import mlx.core as mx
    from mlx_lm.models.cache import make_prompt_cache

    cache = make_prompt_cache(model)
    tokens = mx.array(rows, mx.int32)
    batch, length = tokens.shape
    mx.eval(tokens)
    cached_tokens = length - 1 if cached else 0

    def prefill(start, end):
        while start < end:
            stop = min(start + 512, end)
            model(tokens[:, start:stop], cache=cache)
            mx.eval([layer.state for layer in cache])
            start = stop

    def step(x):
        return mx.argmax(model(x, cache=cache)[:, -1, :], axis=-1)

    if cached:
        prefill(0, cached_tokens)
    start = time.perf_counter()
    prefill(cached_tokens, length - 1)
    token = step(tokens[:, -1:])
    mx.eval(token)
    first = time.perf_counter()
    out = [[] for _ in rows]
    for i in range(count):
        if ahead and i + 1 < count:
            following = step(token[:, None])
            mx.async_eval(following)
        values = token.tolist()
        for row, value in zip(out, values):
            row.append(value)
        if i + 1 < count:
            if ahead:
                token = following
            else:
                token = step(token[:, None])
                mx.eval(token)
    end = time.perf_counter()
    return dict(batch=batch, prompt_tokens=length, cached_tokens=cached_tokens,
                tokens_per_lane=count, input_sha256=digest(rows), output_sha256=digest(out),
                first_token_ms=round((first - start) * 1000, 4),
                prefill_incl_first_tps=round(batch * (length - cached_tokens) / (first - start), 2),
                decode_aggregate_tps=round(batch * (count - 1) / (end - first), 2),
                decode_per_lane_tps=round((count - 1) / (end - first), 2),
                end_to_end_s=round(end - start, 6), pipeline=ahead)


def emit_json(**row):
    print(json.dumps(row, allow_nan=False), flush=True)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path)
    parser.add_argument("--prompt", help="Text completion with a trusted local tokenizer")
    parser.add_argument("--chat", action="store_true", help="use the local tokenizer chat template")
    parser.add_argument("--tokens", type=int, default=64, choices=range(2, 513), metavar="2..512")
    parser.add_argument("--reps", type=int, default=3, choices=range(1, 10))
    parser.add_argument("--length", type=int, default=2048, choices=(128, 512, 2048, 4096, 8192, 16384))
    parser.add_argument("--cpu", action="store_true", help="Explicit control run only")
    parser.add_argument("--energy", type=int, choices=(15, 30, 60), help="sustained seconds per mode")
    parser.add_argument("--balanced", action="store_true", help="run both energy orders with cooldowns")
    parser.add_argument("--smcread", type=Path)
    args = parser.parse_args()
    if args.energy and args.prompt is not None:
        parser.error("energy mode uses fixed tokens")
    if args.balanced and not args.energy:
        parser.error("--balanced requires --energy")
    if args.chat and args.prompt is None:
        parser.error("--chat requires --prompt")
    folder = args.folder.resolve(strict=True)
    config = json.loads((folder / "config.json").read_text())
    if config.get("model_file") or config.get("auto_map"):
        parser.error("custom model code disabled")
    os.environ.update(HF_HUB_OFFLINE="1", TRANSFORMERS_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1")
    if config["model_type"] == "qwen3_moe" and version("mlx-lm") != "0.32.0":
        parser.error("this fixture needs mlx-lm 0.32.0 for per-tensor precision inference")
    import mlx.core as mx
    from mlx_lm.utils import load_model

    mx.set_default_device(mx.cpu if args.cpu else mx.gpu)
    if not args.cpu and sys.platform != "darwin" and not version("mlx-omarchy"):
        parser.error("Linux GPU requires a verified mlx-omarchy environment")
    # Fail before accepting inference numbers from a missing GPU or a broken packed matmul.
    x = mx.ones((1, 64), mx.float32)
    w = mx.array([[0x76543210] * 8], mx.uint32)
    check = mx.quantized_matmul(x, w, mx.array([[0.5]]), mx.array([[-1.0]]),
                                transpose=True, group_size=64, bits=4)
    if check.item() != 48:
        raise RuntimeError("MLX affine self-test failed")
    model_id = identity(folder)
    started = time.perf_counter()
    model, _ = load_model(folder, strict=True)
    model.eval()
    load_s = round(time.perf_counter() - started, 4)
    info = dict(bench="mlx", sha256=model_id, architecture=config["model_type"],
                bits=(config.get("quantization") or {}).get("bits"),
                runtime=version("mlx-omarchy") or version("mlx"), mlx_lm=version("mlx-lm"),
                backend="cpu" if args.cpu else ("metal" if sys.platform == "darwin" else "vulkan"))
    emit_json(**info, **environment(), load_s=load_s)
    cfg = config.get("text_config", config)
    limit = cfg.get("max_position_embeddings", 4096)
    if args.prompt is not None:
        from transformers import AutoTokenizer
        tok = AutoTokenizer.from_pretrained(str(folder), local_files_only=True, trust_remote_code=False)
        if args.chat:
            text = tok.apply_chat_template([{"role": "user", "content": args.prompt}],
                                           add_generation_prompt=True, tokenize=False)
            ids = tok.encode(text, add_special_tokens=False)
        else:
            ids = tok.encode(args.prompt)
        if not ids or len(ids) + args.tokens > limit:
            parser.error("empty or excessive context")
        # Interactive text uses the model's EOS rules. Only output text goes to stderr.
        from mlx_lm import stream_generate
        from mlx_lm.sample_utils import make_sampler
        t0 = time.perf_counter()
        visible, part = None, None
        for part in stream_generate(model, tok, prompt=ids, max_tokens=args.tokens,
                                    sampler=make_sampler(temp=0.0)):
            if visible is None and part.text.strip():
                visible = 1000 * (time.perf_counter() - t0)
            print(part.text, file=sys.stderr, flush=True, end="")
        print(file=sys.stderr)
        if part is None:
            raise RuntimeError("empty generator")
        emit_json(**info, first_text_ms=visible, generated=part.generation_tokens,
                  prompt_tokens=len(ids), generation_tps=part.generation_tps)
        return
    if args.length + args.tokens > limit or cfg["vocab_size"] <= 16:
        parser.error("incompatible context or vocabulary")
    # Warm the dispatch path. Each measured call gets fresh caches.
    generate(model, prompts(16, 1, cfg["vocab_size"]), 3)
    if args.energy:
        sys.path.insert(0, str(Path(__file__).resolve().parent))
        from energy import sustained
        rows = prompts(128, 1, cfg["vocab_size"])
        reference = None
        order = (False, True, True, False) if args.balanced else (False, True)
        for position, ahead in enumerate(order):
            def step():
                nonlocal reference
                row = generate(model, rows, args.tokens, ahead=ahead)
                if reference is None:
                    reference = row["output_sha256"]
                if row["output_sha256"] != reference:
                    raise ValueError("control and candidate outputs differ")
                return row
            energy = sustained(step, args.energy, args.smcread)
            emit_json(**info, **energy, prompt_tokens=128, tokens_per_lane=args.tokens,
                      pipeline=ahead, output_sha256=reference, input_sha256=digest(rows))
            if position + 1 < len(order):
                time.sleep(10)
        return
    reference = {}
    cases = list(dict.fromkeys([(1, 128), (4, 128), (1, args.length)]))
    for rep in range(args.reps):
        for batch, length in cases:
            rows = prompts(length, batch, cfg["vocab_size"])
            for cached in (False, True):
                for ahead in ((False, True) if rep % 2 == 0 else (True, False)):
                    result = generate(model, rows, args.tokens, ahead=ahead, cached=cached)
                    expected = reference.setdefault(result["input_sha256"], result["output_sha256"])
                    match = result["output_sha256"] == expected
                    emit_json(**info, **result, rep=rep, matches_first=match)
                    if not match:
                        raise SystemExit("STOP: different greedy output for identical input")


if __name__ == "__main__":
    main()
