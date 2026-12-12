# M5 Max GPU budget and idle power

**Observed on December 11, 2026, 17:27 UTC.** The private [v10 kernel](https://github.com/nickyrice04/ilinux/blob/c7b0406856024e1cfa78a80f861ea78f641b1ca4/native/boot/26b131-v10-catch-up-plan.md#L254)
log on this 128 GB Mac reports GPU unreclaimable limits of 62,511 MiB per client and
83,766 MiB device-wide. General per-client admission was unlimited. Aurora also set
a separate idle reclaim threshold of 62,511 MiB held. Keep the limits intact.

**Measured from [pinned oQ8e](../../benchmarks/eyelinux/qwen4/oq8.json) tensor headers.**
The estimates below assume one new DRM client, all its buffers unreclaimable, and enough
remaining device budget. Padding, staging, KV cache, activations and driver overhead
still need space.

| Proposed GPU allocation | Payload, MiB | Remaining under the logged client cap, MiB |
| --- | ---: | ---: |
| Every tensor | 59,179 | 3,332 |
| [Text decoder](../../benchmarks/eyelinux/qwen4/network.py) only | 35,471 | 27,040 |

**Recommendation.** Share one decoder across sessions. Keep the 21,973 MiB n-gram
table file-backed on the CPU and send gathered rows to the GPU. The rest of the
difference comes from vision, prediction and indexer tensors. Two independent copies
of the text weights would already exceed one client's unreclaimable cap.
[Aurora's admission calculation](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/gpu/drm/asahi/memacct.rs#L347-L398)
charges kernel residency to the device and skips zero limits.
[Eligible VM-private allocations](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/gpu/drm/asahi/file.rs#L1114-L1145)
can use reclaimable accounting. The Vulkan allocator's actual behavior here remains unknown.

## Read-only check

Run from the repository root as an ordinary user on native Linux. No model is needed.

```bash
python3 -I -B tools/eyelinux-hardware/probe.py --seconds 20
```

The JSON record contains endpoint [GPU counters](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/gpu/drm/asahi/sysfs.c#L223-L263)
and a fresh-client estimate at each endpoint. Negative `after_*_bytes` means a shortfall.
An existing client's usage and short-lived peaks are unknown. Compare `gpu_refusals`
against system-wide major faults, file refaults and [memory stalls](https://docs.kernel.org/accounting/psi.html)
(`stall_us`) during matched inference windows. These counters include other clients.
If refusals rise, first reduce staging allocations. If refaults and stalls rise together
without refusals, test a bounded CPU row cache against plain mapping.

**Idle hypothesis.** The v10 log confirms WFI enabled after driver probes despite
`idle=nop`, plus a 2 ms GPU idle-off delay. Test recurring desktop wakeups first.
After cooldown, compare a static desktop with an idle Desk window and then the
static desktop again. Keep brightness, charging, refresh rate and peripherals fixed.
Compare [PSTR](https://docs.kernel.org/hwmon/sysfs-interface.html) median system watts
(sampled once per second), interrupts, context switches and GPU busy time over equal
windows. [Runtime PM](https://docs.kernel.org/power/runtime_pm.html) is software accounting.
Physical gating and causation need separate evidence. Missing or reset counters yield
`null`, and an absent or ambiguous GPU yields `{}`. [26B123 GPU frequency](https://github.com/aurora-silicon/linux/blob/84734bd09c79f298a478c7483a1ba611621d6964/drivers/gpu/drm/asahi/sysfs.c#L100-L144)
may be unsupported. No native power or throughput improvement has been measured here.

Run synthetic tests anywhere. The optional second command rechecks counts using existing
local metadata and headers without evaluating weights or downloading files.

```bash
python3 -I -B -m unittest discover -s tools/eyelinux-hardware
python3 -I -B tools/eyelinux-hardware/probe.py --verify-layout build/eyelinux/Qwen4-35B-A3B-oQ8e-mtp
```
