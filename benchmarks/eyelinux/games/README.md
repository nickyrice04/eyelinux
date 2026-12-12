# Comparing recorded game trials

Run from this directory with Python 3.10 or later. The only project dependency is
[the shared power integrator](../energy.py). Nothing launches a game or reads sensors.

```sh
python3 -I -B test_games.py
python3 -I -B compare_games.py mac.json linux.json > comparison.json
```

Capture the same warmed benchmark segment on the same Mac. Keep the display, refresh
rate, camera path, graphics overrides and power policy fixed. Record the actual game
patch and all overrides. List driver and translation layer versions including Proton
and FEX where used. The three stack fields can differ. Every other setting must match
exactly, including the method used to count frames. Use a second pair to compare a
different scaling method or frame generation mode. Compare several independent pairs
and retain the spread.

Each input is a JSON object. This synthetic example is abbreviated. Replace **both**
arrays with complete aligned measurements before running.

```json
{
  "game": "Cyberpunk 2077",
  "game_version": "exact game patch",
  "scenario": "built-in benchmark, entire timed segment",
  "preset": "Ultra, no overrides",
  "resolution": [1920, 1080],
  "rt": "off",
  "scaling": "native, dynamic resolution off",
  "framegen": "off",
  "sync_and_cap": "120 Hz, vsync off, uncapped",
  "power_source": "AC",
  "power_mode": "performance",
  "brightness_nits": 180,
  "meter": "PSTR",
  "frame_source": "present intervals",
  "os_version": "OS and build",
  "driver_version": "graphics driver build",
  "runtime_version": "native or translation stack and builds",
  "frame_ms": [16.8, 17.4, 16.0],
  "power_samples": [[0, 42.2], [0.25, 44.1], [0.5, 41.9]]
}
```

Use positive consecutive frame durations in milliseconds. Include stalls. Set time zero
to the start of the first interval. Power samples are pairs of elapsed seconds and
whole-system watts within that same window. Aim for 60 seconds or longer and sample
every 250 ms. The tool requires 100 frames, at least 10 seconds, varying readings,
no gaps above one second and durations within 3% of each other. It cannot detect
unreported changes of settings or a misaligned capture.

FPS equals frame count divided by elapsed seconds. P95 and P99 are nearest-rank
frame durations. The 1% low is 1000 divided by the mean duration of the slowest
1% of frames, rounding the count up. Whole-system energy uses trapezoids and holds
the endpoint readings across any short edge gaps. The ratios divide candidate
by reference. Higher FPS and lower frame times, watts and joules per frame are better.
