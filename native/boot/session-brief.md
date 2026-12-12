# Astra on Linux · December 12

**Owner goal.** Use this one session on the 16-inch M5 Max for a reliable
v10 comparison and to test reversible improvements. Protect the working
installation. Read the [ordered checklist](linux-agent-next.md) before
running anything. Keep results local. Let the owner handle authentication,
login and all restarts.

## Where the systems meet

- **iLinux** owns hardware support, the v10 kernel, boot and recovery.
  **Eyelinux** owns this comparison, power probes, Focus, desktop and
  inference experiments. **Seymour** is the AI workspace. Its source is
  pinned as a submodule and the benchmarks do not require initializing it.
- **Baseline.** The December 11 [Mac measurements](../../benchmarks/results/macos-2026-12-11-eyelinux/README.md)
  used this 18-core CPU, 40-core GPU, 128 GB machine on AC, power mode 2.
  Older Linux results belong to earlier releases. The first question is
  whether draw calls, uploads and idle draw still lag on v10. Panel brightness
  was uncontrolled on the Mac. Never present an idle power ratio as parity.
- **Focus design is final.** The orange character dots the i. Progress
  influences animation speed. The live title waits at 98% with three subtle
  moving stars. After login the bridge looks for a stable real wallpaper
  and bar, waits for the first three images and zooms to black, then reveals
  the desktop. Early exit for an app, prompt, screen change or timeout is
  intentional. A cut or flash across SDDM, a size jump, missing poses and the
  first usable desktop frame are the important observations. Do not replay
  or change the trial to fix a miss during this sitting.
- **Seymour.** On the Mac, the [Qwen4 35B oQ8e decoder](../../benchmarks/results/macos-2026-12-11-eyelinux/qwen4/README.md)
  kept the 23.04 GB n-gram table file-backed. Copying it to RAM gave little
  benefit. The separate [single-worker Desk test](https://github.com/nickyrice04/local-llm-harness/blob/deebd0af10a79742cbdbb2b4bf77c68c4765159f/docs/qwen4-desk.md)
  reduced a long event-loop stall from 1,918 to 11 ms while first text
  regressed by 142 ms. Reusing instructions is opt-in because prompt
  partitioning can change outputs. No model weights are part of the transfer.
  The Linux tests measure generated data, routed blocks and row gathering.
  They do not establish full-model output quality or tokens per second.
- **Linux inference.** The [six schedules](../../benchmarks/eyelinux/vulkan/README.md)
  passed on software Vulkan in the ARM guest with both generated weights
  and eight real layer-zero experts. Grouping five submissions removes four
  waits. Gate fusion reduces dispatches to three. Combining down projection
  and mixing reduces them to two and avoids writing and reading 64 KiB of
  scratch, which the shared allocation still reserves. Compare median and
  p95 after correctness. Subgroup support and speed on the native GPU are open.
- **Private analysis.** The owner approved the [encrypted local kit](research-lab.md).
  It includes 14 Mac code images, a Linux ARM64 static decompiler, the Vulkan
  SDK headers and four prevalidated shaders. The isolated guest imported
  all 20 files and the decompiler resolved the first three candidates each
  for graphics submission, CPU idle, MLX inference and storage. The AppleDCP
  display filter found no named candidates. A match alone says nothing about
  power or speed. Nine images have possible unresolved external references.
  Cloud agents may use aggregate observations only. Do not read private
  analysis files into an agent session. No Asahi or Mesa submissions.

## End this visit with evidence

After the standard baseline and cooldown, pick one measured bottleneck.
Use the matching [offline analysis](research-lab.md#agent-after-measurements)
and a reversible comparison in the user workspace. Ask the owner before
each command. Change one factor, verify the same output, repeat the control
and report the cost as well as the gain. Original local test code and outputs
belong in a new private subdirectory of `build/`. No permanent tuning from
one sample. No kernel, firmware, task priority, clock, sleep or system changes.
Return the compact observations described at the end of the checklist.
