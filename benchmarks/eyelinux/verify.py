# SPDX-License-Identifier: MIT
"""Stop the native comparison if its controls, rendering path or inference evidence changed."""
import json
import math
from pathlib import Path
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
    elif kind in ("llama", "energy"):
        paired(kind, read(out / (kind + ".jsonl")), read(ref / ("llama.jsonl" if kind == "llama" else "energy8.jsonl")))
    else:
        raise ValueError("unknown result type")


if __name__ == "__main__":
    try:
        main(sys.argv[1], Path(sys.argv[2]), Path(sys.argv[3]))
    except (OSError, ValueError, TypeError, KeyError, subprocess.SubprocessError) as exc:
        sys.exit(f"STOP: {exc}")
