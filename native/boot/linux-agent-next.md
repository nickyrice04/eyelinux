# Next task for the Linux agent

## Focus 2 · trackpad · idle sound · M5 Max performance

Read [the brief](session-brief.md). Stay in the existing v10 session.
Show the owner each command and wait for permission as in the
[Linux guide](https://github.com/nickyrice04/ilinux/blob/3564c6ba909a64a4a0046aebffa168f22476f4a8/native/boot/26b131-linux-agent.md).
Stop for any display or login fault. No rearming, replay, update, package,
firmware, sleep, power policy, Touch ID, speaker protection or startup changes.
Do not run the original benchmark batch. Keep all profiles, logs, device
identifiers and private lab files local.

### 1. Startup

Before launching more windows, ask what the owner saw, including the A,
whether it returned, any cut at login, missing action, pauses, the black
frame and the first working input. Report symptoms separately from timings.

```bash
cd ~/eyelinux && git rev-parse --short HEAD
if grep -Eq '(^| )eyelinux\.focus=1( |$)' /proc/cmdline; then
  echo "Focus trial"
  test -r /run/eyelinux/ready && echo "Assets ready" || echo "Assets missing"
  systemctl --user show eyelinux-focus.service -p LoadState -p Result -p ExecMainStatus -p ConditionResult
  journalctl --user -b -u eyelinux-focus.service --no-pager -o cat |
    grep -Eo 'EYELINUX_FOCUS (resume [0-9]+|(start|ready|title|zoom|black|reveal|interrupted|fallback) [0-9]+ms)' || true
else
  echo "Normal v10"
fi
```

A resume number is a zero-based image read by Plymouth, with zero also
used if unknown. Number 195 is the dotted title. Times are relative to
the user session bridge. An exit status cannot establish that the frames
were visible. A prompt or app can intentionally interrupt playback. Continue
the other checks on normal v10 if the desktop is healthy.

### 2. Trackpad

Read [the local guide](../../tools/trackpad/README.md). As the ordinary user,
check prerequisites first. Keep the built-in display and pointer alone.

```bash
cd ~/eyelinux && python3 -I -B tools/trackpad/trial.py check
```

If supported and approved, have the owner run one temporary comparison
at a time in a separate Terminal. The second needs the owner's private
Mac code. Skip that part if unavailable. Never ask to see the code.
Do not use sudo or change input device permissions. Stop on any failure
to verify restoration.

```bash
cd ~/eyelinux && python3 -I -B tools/trackpad/trial.py clicks
```

```bash
cd ~/eyelinux && python3 -I -B tools/trackpad/trial.py curve
```

Compare fine selection, a long swipe, direction changes, click and drag,
two-finger right click, typing suppression and scrolling. Note momentum,
palm rejection and pressure separately. Record which changes helped,
which regressed and whether the prior input settings were verified.

### 3. Faint idle buzz

Use [the listening guide](../../tools/audio/README.md). No recording or
speaker playback. Wait 15 seconds after each power change. Confirm the
environment is quiet. Let the owner listen during the passive check.

```bash
cd ~/eyelinux && python3 -I -B tools/audio/linux_idle.py ac
```

Use the original power setup twice with **one** change between those
controls. Try moving the adapter away from the desk first. If available,
test a compatible alternative separately. For an optional battery control
substitute `battery` for `ac`. Return to the original setup. Rate 0–3 by
ear. Discard intervals affected by sound, a power change or unknown state.
Skip unavailable probes. Never change amplifier settings or keep audio awake.

### 4. Persistent performance work

When the owner wants to continue in this session, read the
[Mac measurements](../../benchmarks/results/macos-2026-12-12-match/README.md),
[experiment queue](../../benchmarks/match/EXPERIMENTS.md) and
[native runner](../../benchmarks/match/README.md). Stay in native v10 with AC
connected. Verify the current limits, working cooling and desktop health.
Use the owner's existing command approval process for each group. No sudo
or package changes. The new controller does not invoke the historical
native batch. Stop the workload on any failed guard and diagnose it before
continuing. Skip any unavailable optional facility.

```bash
cd ~/eyelinux && python3 -I -B benchmarks/match/linux.py check
```

```bash
cd ~/eyelinux && bash benchmarks/match/check.sh && bash benchmarks/match/build.sh
```

```bash
cd ~/eyelinux && python3 -I -B benchmarks/match/visit.py pilot visit2 --run
```

Review the results before the next group. Use fresh names on every retry.
Prefer the dispatch and expert replays, then the generated prefix control and
the four-request `forks` group if the earlier b10280 build and fixture are
available. Rebuild the helper first and require exact output after a cancelled
request is replaced. Keep the first answer and last answer timings separate.
After the short runs
pass, allow at least 90 minutes for the three steady series. Compare medians,
tail latency, output equivalence, power including recovery, heat and fan state.
Use optional storage, tools, graphics and codec groups as available. Start
with the synthetic row layout before considering a trained model. The Mac
and Linux video digests differed, so run `video-check` before speed comparisons.

Read the [90-minute battery reference](../../benchmarks/results/macos-2026-12-13-battery/README.md).
Before unplugging, finish the AC work and qualify any optional visual or
mixed workload. After cooldown, offer the [short battery comparisons](../../benchmarks/match/battery/README.md)
if the owner is present for charger changes. Start with quiet, build, build,
quiet. Use fresh labels and verify both results with `compare.py`. Add the
combined service test only after a successful AC trial. Preserve the dimmer
and lock. Skip any unavailable visual test. Keep trained Linux inference
unmeasured until the same verified path exists. The [timer crossover](../../benchmarks/match/README.md#optional-battery-visit)
is a separate optional control. All visit groups require AC.
Stop on missing telemetry, a power-source change, dimming, a sleeping panel
or a thermal issue. Verify the original power source before resuming AC work.

Use the evidence to select a single user-space change. Keep it isolated
from the running desktop and existing local changes. Test the control and
candidate in both orders. Check cancellation, recovery and restored state.
Record exact local revision and build details. If a candidate loses,
record the result and move to the next supported experiment within the
owner's time budget. Keep the previous lab and on-demand helpers intact.
No new binary transfer or additional boot is required.

### 5. Return

Record the revision, Focus markers, observations, comparison outcomes,
restoration status, aggregate performance results, rejections, remaining
uncertainty and next question. Use the owner-approved
[notes procedure](https://github.com/nickyrice04/ilinux/blob/3564c6ba909a64a4a0046aebffa168f22476f4a8/native/boot/26b131-linux-agent.md#5-notes-and-logs-for-the-macos-agent).
No other EFI changes. Stop and wait for the owner.
