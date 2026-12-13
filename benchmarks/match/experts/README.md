# Where does one routed block spend time?

The same 2,048 input channels, 512 hidden channels and eight active experts run in both APIs. Matrix rows hold 8-bit values with one BF16 scale and bias per group of 64. The three weight matrices occupy 26,738,688 bytes. This working set can benefit from caches. Full inference streams many other layers and uses different activations.

This test reuses the project's [original layout and FP64 calculation](../../eyelinux/vulkan/reference.h), [GLSL shader](../../eyelinux/vulkan/expert.comp) and Vulkan initialization. The Metal implementation is [here](kernel.metal). Both paths record new commands, use one queue and keep intermediates in a shared buffer until all submitted work has completed. The older Linux test reused recorded commands. Keep those timing series separate.

| Schedule | Dispatches | Buffers submitted | Host waits | Change |
| --- | ---: | ---: | ---: | --- |
| separate | 5 | 5 | 5 | Up, gate, activation, down, weighted sum |
| drain | 5 | 5 | 1 | Wait only after the fifth submission |
| recorded | 5 | 1 | 1 | Record the five operations together |
| fused | 3 | 1 | 1 | Combine up, gate and activation |
| down-mix | 2 | 1 | 1 | Apply routing inside the down reduction |
| up-simd | 3 | 1 | 1 | Use subgroup sums in the up and gate projection |
| fused-simd | 3 | 1 | 1 | Also use subgroup sums for down |
| down-mix-simd | 2 | 1 | 1 | Subgroup sums for both fused stages |

## Linux

After the [general preflight](../README.md), use the existing Vulkan toolchain. Rebuild if switching checkout or shader inputs. Use the same approval procedure as for the other groups.

```bash
cd ~/eyelinux
bash benchmarks/match/experts/build.sh
python3 -I -B benchmarks/match/visit.py experts v1 --run
```

The Linux test accepts the generated fixture only. It requires coherent host-visible memory, a compute queue on one integrated Apple GPU, subgroup arithmetic and device timestamps. The shader fallback accepts the two already pinned, local modules. The separate `--check` path on Linux selects a software device for correctness. It emits no timings. It cannot satisfy a native run.

The optional Mac-only `trained_experts` test streams eight selected layer-zero weights from an already verified local checkpoint over a pipe. Activations and routes are still synthetic. Run the generated control first. Keep both the model and its outputs private. No trained data is required on Linux.

## Checks

- Every process first runs two independent inputs and expert permutations. Each replay poisons every scratch and result word and checks all numerical outputs. Omitted intermediates must stay untouched. Compare against independent double-precision math with relative L2 at most 0.00005 and maximum absolute error divided by reference peak at most 0.0002.
- The three five-stage schedules must agree in every output bit within each backend. Kernel fusion and changes to the order of addition still face the FP64 gate. The test does not establish token parity.
- Four fresh processes each perform 32 timed rotations through eight schedules, then eight independent profiling rotations. Each order position and each predecessor is balanced inside a block of eight. Only the second fixture is timed.
- Host wall time starts before encoding and ends after completion. Reset and recording are included. Poisoning and CPU verification are outside. The device sum adds per-command durations. The span extends from first start through last end. These include backend-specific effects. Do not subtract device intervals from wall times sampled on different passes.
- For fewer waits, retain all barriers, live inputs, result storage and completion tracking. Drain submitted work before cancellation, host reads, command-pool reset or client reuse. Test a real inference graph and cancellation before changing a runtime.

Use `python3 -I -B benchmarks/match/experts/report.py build/match/raw/v1-experts` for the paired host ratios, job medians, full sample statistics and error maxima. Review the p95 as well as the median. Do not multiply gains from mutually overlapping changes.
