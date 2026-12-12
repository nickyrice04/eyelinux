# SPDX-License-Identifier: MIT
"""Stop the native comparison if its controls, rendering path or inference evidence changed."""
import json
import math
from pathlib import Path
import statistics
import subprocess
import sys
import time


def require(condition, what):
    if not condition:
        raise ValueError(what)


def guard(env, idle, gpu, live):
    require(env["cleanup_mask"] and all(env["modules"]) and env["sleep_off"] and env["lid_off"],
            "check boot fallback and sleep protections")
    # A missing optional CLI is distinct from a failed probe. The compiled tests still
    # require Apple hardware themselves before allowing any measurement.
    require(gpu.get("status") == "missing" or (gpu.get("status") == "listed" and gpu.get("apple_gpu")),
            "Vulkan probe failed or Apple GPU not listed")
    require(not idle["changed"] and any(env["external"]) and "Discharging" not in env["power"],
            "stable external power required")
    level, maximum = env["panel"]
    require(level is not None and maximum and 0 < level <= maximum, "panel brightness unknown")
    require(all(env[k] == live[k] for k in ("panel", "power", "external", "governors", "cleanup_mask",
                                           "modules", "sleep_off", "lid_off")), "v10 controls changed")


def gl(rows):
    require(len(rows) == 6 and "Apple" in rows[0].get("renderer", ""), "expected Apple GL renderer")
    require({r["test"] for r in rows[1:]} == {"alu", "draw_calls", "fill_blend", "tex_upload", "readback"}
            and all(math.isfinite(r["value"]) and r["value"] > 0 for r in rows[1:]), "incomplete GL run")


def experts(rows):
    """Separate submission overhead from changes in the amount of shader work."""
    require(len(rows) >= 2 and rows[0]["bench"] == "expert-memory", "missing Vulkan metadata")
    meta = rows[1]
    require(meta["bench"] == "expert-replay" and meta["scope"] == "native-apple"
            and meta["weights"] in ("fixture", "oq8e-layer0") and meta["weight_bytes"] == 26738688,
            "expected native routed-expert replay")
    require(type(meta["arithmetic"]) is bool and type(meta["timestamp_bits"]) is int
            and 0 <= meta["timestamp_bits"] <= 64,
            "invalid subgroup or timestamp metadata")
    suffixes = ("", "-subgroup") if meta["arithmetic"] else ("",)
    expected = {"separate": 5, "recorded": 5}
    for suffix in suffixes:
        expected["fused"+suffix] = 3
        expected["down-mix"+suffix] = 2
    results = {r["schedule"]: r for r in rows[2:]}
    require(len(rows) == 2+len(expected) and results.keys() == expected.keys(),
            "missing or repeated expert schedule")
    for name, r in results.items():
        combined = name.startswith("down-mix")
        require(r["bench"] == "expert-block" and r["dispatches"] == expected[name]
                and r["waits"] == (5 if name == "separate" else 1)
                and r["down_reductions"] == (2048 if combined else 16384)
                and r["down_scratch_bytes"] == (0 if combined else 65536),
                f"wrong work counts in {name}")
        require(r["correct"] is True and 0 <= r["max_rel_l2"] <= 5e-5
                and 0 <= r["max_peak_ratio"] <= 2e-4, f"expert mismatch in {name}")
        for prefix, n in (("", 24), ("gpu_command_", 12)):
            if prefix and not meta["timestamp_bits"]:
                require(not any(k.startswith(prefix) for k in r), "unexpected device timings")
                continue
            samples = r[prefix+"samples_us"]
            require(len(samples) == n and all(math.isfinite(t) and t > 0 for t in samples),
                    f"invalid {prefix}samples in {name}")
            # The replay prints samples and medians independently to 0.001 us.
            median = r[prefix+"median_us"]
            require(median > 0 and abs(statistics.median(samples)-median) <= 0.00101,
                    f"wrong {prefix}median in {name}")

    def p95(row):
        samples = row["samples_us"]
        return sorted(samples)[math.ceil(.95*len(samples))-1]

    def pair(control, candidate):
        a, b = results[control], results[candidate]
        # Nearest-rank p95. Report each tail separately, even if the median improves.
        return dict(control=control, candidate=candidate,
                    median_speedup=a["median_us"]/b["median_us"],
                    control_p95_us=p95(a), candidate_p95_us=p95(b),
                    gpu_command_speedup=(a["gpu_command_median_us"]/b["gpu_command_median_us"]
                                         if meta["timestamp_bits"] else None))

    return dict(weights=meta["weights"], submission=pair("separate", "recorded"),
                gate_fusion=pair("recorded", "fused"),
                comparisons=[pair("fused"+s, "down-mix"+s) for s in suffixes])


def paired(kind, rows, reference):
    require(len(rows) == len(reference) and bool(rows), "missing measurements")
    for r, expected in zip(rows, reference):
        if kind == "llama":
            require("vulkan" in r["backends"].lower() and "Apple" in r["gpu_info"], "wrong llama backend")
            require(len(r["samples_ts"]) == 5 and all(math.isfinite(t) and t > 0 for t in r["samples_ts"]),
                    "need five valid llama timings")
            keys = ("build_commit", "model_size", "model_n_params", "n_batch", "n_ubatch", "n_threads",
                    "type_k", "type_v", "n_gpu_layers", "n_prompt", "n_gen")
        else:
            require(r["backend"] == "vulkan", "wrong MLX backend")
            keys = ("sha256", "architecture", "bits", "mlx_lm")
            if "pipeline" in expected:
                keys += ("pipeline", "prompt_tokens", "tokens_per_lane", "input_sha256", "output_sha256")
                require(30 <= r["seconds"] < 40 and 0 < r["J_per_output_token"] < 500, "invalid energy window")
        for k in keys:
            require(r[k] == expected[k], f"{kind} mismatch in {k}")


def read(path):
    return [json.loads(l) for l in path.read_text().splitlines()]


def thermal(now, state):
    require(-1 <= now - state["t"] <= 5, "stale thermal status")
    require(0 < state["die_c"] < 106, "check CPU hotspot")
    require(state["cap_khz"] > 0 and state["requested_khz"] > 0, "no CPU cap")


def main(kind, out, ref):
    if kind == "survey":
        sys.path.insert(0, str(Path(__file__).resolve().parents[2] / "tools/eyelinux"))
        from survey import inventory
        guard(*read(out / "survey.jsonl"), inventory())
        subprocess.run(["systemctl", "is-active", "--quiet", "ilinux-thermald.service"], timeout=5, check=True)
        state = json.loads(Path("/run/ilinux-cpu/thermal.json").read_text())
        thermal(time.time(), state)
        with (out / "thermal.jsonl").open("a") as f:
            print(json.dumps({k: state[k] for k in ("t", "die_c", "cap_khz", "requested_khz")}), file=f)
    elif kind == "gl":
        gl(read(out / "gpu-gl.jsonl"))
    elif kind == "experts":
        print(json.dumps(experts(read(out / "experts.jsonl")), allow_nan=False))
    elif kind in ("llama", "energy"):
        paired(kind, read(out / (kind + ".jsonl")), read(ref / ("llama.jsonl" if kind == "llama" else "energy8.jsonl")))
    else:
        raise ValueError("unknown result type")


if __name__ == "__main__":
    try:
        main(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"STOP: {exc}")
