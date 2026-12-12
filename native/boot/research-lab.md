# Private Mac comparison lab

The two operating systems on the project Mac run at different times.
The aim is to repeat a Linux measurement, examine the corresponding Mac
component locally and try a reversible user-space change in the same Linux
session. No Mac program is run on Linux. The comparison kit is optional.

## What crosses the reboot

The Mac-side launcher places one encrypted file, `eyelinux-lab-v1.pack`, at
the top of the existing Linux EFI volume. It is separate from the initramfs,
outside the boot tree and the logs directory. Stage 1 never needs to load it.
The candidate and archive together occupied about 61 MB on the build host.
An additional 128 MiB must stay available. Normal v10 remains the default.

The 20 allowlisted inputs include 14 thin ARM Mach-O files, the offline
[Craft Anything](https://github.com/storytold/craft-anything) 0.7.0 Linux
ARM64 CLI, the same pinned Vulkan headers as the VM and four validated
shader modules. No accounts, models, messages, calibration, kernel collection,
actual user data or credentials travel. The public checkout contains the
importer, experiments and measurements. It contains no research archive.

| Question | Local inputs | First comparison |
|---|---|---|
| Are host waits limiting the GPU? | AGXMetalG17X, AGXG17X | Compare the same five kernels with five waits and one. Separate host elapsed time from device timestamps. |
| What keeps the laptop awake? | ApplePMGR, AppleT6050PMGR, AppleT6050CLPC, powerd, thermalmonitord | Compare the survey with polling on, off and on. Keep refresh, display draw, power source and temperatures in view. |
| Is the compositor or display busy? | AppleDCP, AppleMobileDispT605X-DCP, IOMobileGraphicsFamily-DCP | Compare upload, readback and draw rates with the arithmetic result, then inspect frame pacing. |
| Could file-backed lookup be feeding unnecessary copies? | IONVMeFamily, libmlx | Compare mapped and gathered rows on identical inputs, including page faults and pressure. |
| How is local inference scheduled? | libmlx, AppleH16ANEInterface, aned | Compare submission and reduction variants. No assumption of Linux Neural Engine support. |

Mac inputs are from 26.6.2. The MLX library is from the 0.32.2 Desk runtime.
Nine driver analysis images came from the private collection analysis. External
references and fixups can be unresolved. Several system executables are stripped.
This is a targeted set, not the entire OS or its scheduler. Names, dependencies
and decompiler guesses do not establish a runtime policy.

## Operator on macOS

In the reviewed workspace open **Prepare Eyelinux.command** or run the command
below from the Eyelinux root as the regular user. The private sources and
approved rendered theme are already present on the project Mac. A public clone
alone cannot recreate this archive.

```sh
/opt/homebrew/bin/python3 -I -B native/boot/stage.py arm --lab
```

Enter a **new transfer passphrase** twice in Terminal. Use several
independent random words, preferably 16 or more characters in total.
Choose characters you can type on both keyboards. Remember it for Linux.
Use a different password from every other account. At the separate macOS
administrator prompt use the normal local authentication. Never enter any
secret in an agent chat, command line, log or notebook. A retry verifies
an existing private archive with its original passphrase.

The fixed records are compressed, then encrypted and authenticated with
OpenSSL AES-256-GCM and a fresh salt and nonce. The passphrase goes through
scrypt. The installer verifies the archive on the Mac, checks the EFI volume
read-only, rechecks the installation and writes the marker last. The final
read-only check reopens the mounted files. Wait for **One Focus start and
encrypted lab verified. EFI unmounted.** An already-armed identical trial also
counts. If verification stops, keep the trial on hold. There is no automatic restart.

## Operator on Linux

Get the current Eyelinux checkout as directed by the [handoff](linux-agent-next.md).
Run the following in **your own local Terminal**, outside an agent shell. The
Linux user account must own the checkout. The one privileged operation reads
only the encrypted file on the already mounted EFI volume. The system's
existing noninteractive sudo policy must permit that read. Never change it.
Enter the transfer passphrase at the hidden prompt.

```bash
cd ~/eyelinux
python3 -I -B native/boot/private_lab.py receive
```

A wrong passphrase, malformed file or digest mismatch stops before publication.
A successful import creates `build/astra-lab` mode 0700. The files there are
plaintext and private to that Linux account and administrators. Keep this
directory local. Never upload, sync or commit it. The encrypted copy stays
on EFI until an owner-approved cleanup. The importer never writes to EFI.
On a repeat visit verify the existing copy instead of overwriting it.

## Agent after measurements

Read the [comparison report](../../benchmarks/eyelinux/README.md#same-machine-report)
and choose **one** relevant question. Ask before running the matching example.
The first four examples resolved three selected functions each in the isolated
ARM guest. Native timing and tool availability still need verification.

```bash
python3 -I -B native/boot/study.py AGXMetalG17X submission
python3 -I -B native/boot/study.py AppleT6050CLPC idle
python3 -I -B native/boot/study.py libmlx inference
python3 -I -B native/boot/study.py IONVMeFamily memory
```

The helper validates the CLI digest, selects up to three matching code symbols
and runs the static decompiler unprivileged inside a Bubblewrap sandbox with
no network and no access to home directories. It exposes one read-only
sample, a read-only runtime and an empty temporary home. No tool installation,
registration or external AI service. If the sandbox is unavailable, skip this
step. Do not disable isolation. Use `--offset 3` for the next three candidates.
A stripped image may have no matches.

The short report counts how many selected functions appear to call a named
wait, submission, copy, allocation or power operation. Repeated calls in one
function count once. Indirection, missing names and imperfect decompilation
can hide calls. A zero is inconclusive. Use the counts only to choose a
test, for example whether grouping submissions reduces elapsed time.

Pseudocode goes only into private `build/astra-lab/*/study.json`. A connected
agent may run the bounded command and use its counts. Never paste, print,
attach or index the raw output, binary, names or disassembly in a cloud
session. Review locally. Write an original microbenchmark to distinguish
hypotheses, run both variants on identical data, check correctness and tail
latency and retain results only when repeated. Keep driver, firmware, kernel,
clock policy and boot changes out of this session. Do not submit derived work
to Asahi or Mesa. Only the owner's approved compact observations go into notes.
