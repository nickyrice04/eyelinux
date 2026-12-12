# The 16-inch M5 Max on macOS

December 11, 2026 · External results for the 40-core GPU and 128 GB configuration.
**Confirmed** below means the source reported it. Reproduction on the project Mac remains **Unknown**.

[December 12 · Qwen4 video analysis, shared prompts and Linux opportunities](qwen4-dec12.md)

## Targets worth repeating

| Workload | Published result | How to use it |
|---|---|---|
| Web on battery | [Tweakers](https://tweakers.net/reviews/14512/apple-macbook-pro-16-inch-met-m5-max-de-ultieme-ai-config-met-128gb-ram.html) ran automated browsing for **17 h 28 min** at 180 nits | At a nominal 100 Wh that implies at most 5.73 W on average if all 100 Wh were usable. This estimate depends on battery capacity. Measure actual discharge at matched brightness and refresh. |
| Cyberpunk 2077 | [Tweakers](https://tweakers.net/reviews/14512/apple-macbook-pro-16-inch-met-m5-max-de-ultieme-ai-config-met-128gb-ram.html) reported **29.7 fps** at Ultra and **14.2 fps** with RT. The “4K” run actually used **3456×2160** below the notch. | Use those pixel dimensions on both systems. Record RT, upscaling, frame generation, game build and power separately. Their MetalFX Performance run reached 63 fps and frame generation raised it to 103 fps. The RT setting for those two is unclear. |
| CPU | [Tweakers](https://tweakers.net/reviews/14512/apple-macbook-pro-16-inch-met-m5-max-de-ultieme-ai-config-met-128gb-ram.html) and [The Verge](https://www.theverge.com/tech/898062/apple-macbook-pro-16-m5-max-m1-comparison-review) put Geekbench 6 at **4,315–4,330** single and **29,143–29,300** multi | A cross-check on short runs. Use sustained portable work for parity. [WebKit](https://www.youtube.com/watch?v=TYtuV-QO9tU&t=606s) took 15.3 min to build clean in release mode, with no commit specified. |
| Rendering and storage | [The Verge](https://www.theverge.com/tech/898062/apple-macbook-pro-16-m5-max-m1-comparison-review) reports **15 s** for Blender Classroom, **70 s** for a Premiere 4K export and **13,638.91 MB/s** sustained reads on a 4 TB drive | Recheck with a fixed scene, renderer and storage size. A sequential run cannot answer the 4 KiB durable-write question. Keep PugetBench 1.x and 2.x separate. |
| Local AI | [Kapitsa](https://github.com/nace-ai/kapitsa/blob/main/bench/results/2026-11-05-m5-max-35b-cell-39f20c8/README.md) generated **351 tok/s** and read **6,046 tok/s** at 16K on Qwen3.6-35B-A3B. [Isochron](https://github.com/isochron-cloud/mlx-local-recipes) saw **80 tok/s** with Qwen4 4-bit text only. | Different models and methods. Repeat cold, cached, one and four seats, then compare correct outputs per joule. See [model evidence](models.md). |

## Use the data

Run from this directory. Python uses the standard library and reads two local files.

```sh
python3 -I -B targets.py --check
python3 -I -B targets.py --topic games
python3 -I -B targets.py --topic ai --all --csv
```

[results.csv](results.csv) has 83 measurements and [sources.csv](sources.csv) links each source ID to
hardware, date of test or publication, OS and URL. The joined CSV adds a match flag and deep links
for transcript timestamps. Default output keeps 63 observations with the requested machine size, chip,
GPU and RAM. SSD size, OS, mode and settings still vary. “Unknown” means unreported or unverified.
When only 128 GB and M5 Max are given, the GPU count follows [Apple's memory options](https://support.apple.com/en-us/126319).
A missing screen size excludes a machine from the default view. Checks cover field integrity, units,
timestamps, attribution, duplicates and positive measurements. They cannot verify an author's experiment.

**Video evidence.** I read the [Ziskind transcript](https://crq.com/video/a2dbdfbe-3471-4d45-8ac7-db7d9903953e)
for the longer [YouTube cut](https://www.youtube.com/watch?v=TYtuV-QO9tU), checked the AI numbers
against [the shortened transcript](https://www.usetranscribe.io/yt/6KkjdQxqF0k/macbook-pro-performance),
and used the spoken configuration and results, excluding the inconsistent auto-summary.
The [zollotech transcript](https://tubesum.app/v/2026-macbook-pro-m5-max-unboxing-first-look-super-fast)
identifies a 64 GB unit. The [Brownlee transcript at 06:02–06:47](https://tubesum.app/v/macbook-proled-review-its-not-about-that)
compares two 128 GB machines but gives no absolute render rate. Rows marked description use
creator-written numbers. No frames were accessible in this session, so no number has visual confirmation.
Still to inspect are [i5irin's setup and Cyberpunk](https://www.youtube.com/watch?v=xpMhVmiUBXs&t=67s),
[Grankin's writing and reading tests](https://www.youtube.com/watch?v=cZ9sNRro_1M&t=264s) and
[Rozetked's render and battery chapters](https://www.youtube.com/watch?v=ICSK-XyPntI&t=1158s).
Require the configuration, test settings and result on screen before adding these.

**Gaps.** No exact hardware source here pairs game fps with watts or reports Qwen4 energy per
token, and the 48 GB [Notebookcheck](https://www.notebookcheck.net/Apple-s-fastest-laptop-starts-to-show-its-age-Apple-MacBook-Pro-16-2026-M5-Max-Review.1250821.0.html)
unit stays in the comparison set. Never divide one lab's frame rate by another lab's watts.
