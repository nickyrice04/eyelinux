# Eyelinux • first build plan

December 11, 2026 · J716c · [software roadmap](https://github.com/nickyrice04/ilinux/blob/17b7aa7f25122b6ef970d468de24c87acfc7538d/research/software-roadmap-2026-12-11.md)

**Start with inference and power.** The owner ranks local AI first. The early 30 W idle estimate
comes from v8, and there is no matching native v10 inference result. Without the same input,
power source and timing boundaries we could optimize the wrong thing.

1. **Measure on this Mac.** Find the installed engines and available weights. Build a repeatable
   Metal/Vulkan comparison, a small known-answer test for MLX weights and an idle protocol.
   Separate prefill, decode, concurrency, first text, cache and energy. Keep correctness alongside
   speed. Recheck CPU, storage, graphics and game settings. Keep external targets in their own
   sourced dataset. A different model, an emulated run and an unknown setting each need a label.
2. **Make Linux trials reversible.** Check the v10 package and boot hazards offline. Inventory
   video, ambient light, power and suspend prerequisites before proposing changes. Keep the
   working speaker protection, boot fallback and disabled lid policy. No system update.
3. **Build the desktop in parallel.** Start with the existing AGPL Seymour harness and artwork.
   Give one shared local model a visible state and editable memory. Put explicit handoffs to
   official agents in view. Build the three-eye Plymouth sequence and check the rendered frames.
   Keep the app importer and motion wallpaper independently testable. Leave voice until the
   higher-priority paths work.
4. **Keep private work separate.** Evaluate phone messaging with synthetic data in a separate
   local directory. No sign-in or real messages. Keep model files, private traces, Apple bytes,
   recordings and machine identifiers out of Git.
5. **Return through the same channel.** Leave a bounded task in
   [the Linux handoff](../native/boot/linux-agent-next.md), with stop conditions and a compact
   result format for EFI notes. Commit reviewed files locally. The owner approves publication,
   downloads and any system changes, and does physical actions. After native results, compare
   like with like, change one variable and rerun before crediting a gain.

**Exit criteria.** Distinguish measured, built, simulated and untested. Each component needs a
reproduction command, failure behaviour and next test. The owner gets a scorecard with open
gaps and one list of decisions. The end goal remains daily use at macOS parity on this Mac.
