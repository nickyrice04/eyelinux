# SPDX-License-Identifier: MIT
"""Compare the native batch with this Mac's pinned controls. No external tools or paths."""
import json
import math
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify import gl, read, require

REFERENCE = Path(__file__).resolve().parents[1] / "results/macos-2026-12-11-eyelinux"


def vulkan(folder):
    """The control is MoltenVK on macOS. Separate these tests from direct Metal."""
    values = {}
    capabilities = []
    for name in ("routed", "vkcompute"):
        info, *rows = read(folder / (name + ".jsonl"))
        # vkcompute.c emits one extra header when built with newer Vulkan headers.
        matrix = None
        if info["bench"] == "matrix-info":
            require(set(info) == {"bench", "extension", "feature"} and
                    type(info["extension"]) is bool and type(info["feature"]) is bool and
                    (info["extension"] or not info["feature"]) and rows,
                    "invalid cooperative matrix metadata")
            matrix = (info["extension"], info["feature"])
            info = rows.pop(0)
        capabilities.append(matrix)
        require(info["bench"] == "vkcompute-info" and "Apple" in info["device"],
                "expected Apple GPU")
        require(all(row["bench"] == name for row in rows), "unexpected Vulkan test")
        if name == "routed":
            require(len(rows) == 4 and {(r["bits"], r["lanes"]) for r in rows} ==
                    {(4, 1), (4, 32), (8, 1), (8, 32)}, "incomplete projection set")
            for r in rows:
                require(r["correct"] is True and (r["active"], r["rows"], r["k"]) == (8, 768, 2048),
                        "projection shape or output changed")
                values[f'vk routed {r["bits"]}b {r["lanes"]} lanes'] = (r["median_us"], "us")
        else:
            by_test = {r["test"]: r for r in rows}
            require(len(rows) == 3 and by_test["correctness"]["ok"] is True, "FMA mismatch")
            fma = by_test["fma_f32"]
            require((fma["iters"], fma["reps"]) == (512, 7), "different FMA workload")
            values["vk fma"] = (fma["median_TFLOPS"], "TFLOPS")
            submit = by_test["submit_wait_roundtrip"]
            require(submit["p50_us"] <= submit["p90_us"], "invalid submission distribution")
            for p in ("p50", "p90"):
                values["vk submit wait " + p] = (submit[p + "_us"], "us")
    require(capabilities[0] == capabilities[1], "Vulkan probes disagree about cooperative matrices")
    return values


def compare(out):
    control = json.loads((REFERENCE / "native.json").read_text())
    pairs, skipped = {}, []

    def pair(key, value, unit):
        mac, expected_unit = control[key]
        require(unit == expected_unit and all(type(x) in (float, int) and math.isfinite(x) and x > 0
                                              for x in (mac, value)), "invalid units or reading")
        # Orient every ratio so a higher number means faster Linux performance.
        ratio = mac / value if unit == "us" else value / mac
        pairs[key] = dict(unit=unit, macos=mac, linux=value, linux_speed_vs_mac=round(ratio, 5))

    if (out / "cpu.jsonl").exists() or (out / "mem.jsonl").exists():
        cpu, mem = read(out / "cpu.jsonl"), read(out / "mem.jsonl")
        require(len(cpu) == 4 and {r["threads"] for r in cpu} == {1, 6, 12, 18}, "incomplete FMA set")
        for r in cpu:
            require((r["bench"], r["kernel"], r["reps"], r["qos"]) == ("cpu", "fma", 5, "none"),
                    "different CPU protocol")
            pair(f'cpu fma {r["threads"]}t', r["aggregate_median"], r["unit"])
        require(len(mem) == 4 and {r["test"] for r in mem} ==
                {"stream_" + k for k in ("copy", "scale", "add", "triad")}, "incomplete STREAM set")
        for r in mem:
            # Ten passes include one warmup, nine reported.
            require((r["bench"], r["threads"], r["array_MiB"], r["reps"]) == ("mem", 18, 1024, 9),
                    "different STREAM protocol")
            pair("mem " + r["test"] + " 18t", r["median"], r["unit"])
    else:
        skipped.append("cpu-memory")
    rows = read(out / "gpu-gl.jsonl")
    gl(rows)
    for r in rows[1:]:
        require(r["bench"] == "glbench" and r["size"] == "2592x1458", "different GL workload")
        pair("gl " + r["test"], r["value"], r["unit"])
    if (out / "vkcompute.jsonl").exists() or (out / "routed.jsonl").exists():
        control.update(vulkan(REFERENCE))
        for key, (value, unit) in vulkan(out).items():
            pair(key, value, unit)
    else:
        skipped.append("vulkan")
    # A previous idle value came from a slow battery sensor with unmatched panel settings.
    # Never turn that reading or any identifiers in the raw JSON into a comparison.
    return dict(reference=REFERENCE.name, scope="exploratory", mac_vulkan="MoltenVK",
                skipped=skipped, metrics=pairs, slowest_relative=min(pairs, key=lambda k: pairs[k]["linux_speed_vs_mac"]))


if __name__ == "__main__":
    try:
        print(json.dumps(compare(Path(sys.argv[1])), indent=2, allow_nan=False))
    except (OSError, ValueError, KeyError, TypeError, IndexError, OverflowError) as exc:
        sys.exit("STOP: incomparable native data (" + type(exc).__name__ + ")")
