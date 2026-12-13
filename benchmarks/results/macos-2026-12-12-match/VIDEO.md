# Video checks on the internal panel with no presentation

All inputs are generated, silent and local. The [versioned project build](../../match/video/README.md) uses FFmpeg 9.0.2 and x264 core 165 r3222 b35605a. It lives in private scratch storage. The installed libraries were left alone. Keep the following three questions separate.

## Can the two systems reproduce the same compressed bytes?

**Still open.** The Mac used 2,400 frames of `testsrc2` at 1920×1080 and 30 Hz, libx264 medium, 16 threads, CRF 20, and the SHA-256 hash muxer. Four background runs produced the same digest. It differs from the earlier Linux run.

| Run | Compressed packet SHA-256 |
| --- | --- |
| Mac | `0126956546503fd0f35a48d990dfc295270674cb9e6f4874aa645fed6a825de0` |
| Earlier Linux | `c3ac57683f66981c6595002f750a72d64f95e047d72bc2f264780cc06d13431f` |

Two Mac trials crossed the 85 °C stop threshold. The default-priority trial reached 88.79 °C. A separate utility-priority control stopped about 3.4 seconds into its first job on a 91.28 °C sample. Neither contributes a performance number. The temperature guard samples discretely. It cannot prevent an overshoot between samples. The machine was observed back at about 60 °C before the quiet controls. Keep the successful background configuration for repeat work here.

| Background trial | Elapsed s | Whole system J incl. 7 s | Peak °C |
| ---: | ---: | ---: | ---: |
| 1 | 35.47 | 950.0 | 59.1 |
| 2 | 35.89 | 998.3 | 60.6 |
| 3 | 36.40 | 983.6 | 60.4 |
| 4 | 35.08 | 1,002.2 | 63.2 |

These runs averaged 35.71 seconds and 983.5 J. Keep the process class, recovery tail and packet mismatch attached to those values. Do not rank these numbers against native Linux.

**Next check.** The [short fingerprint](fingerprint.json) reproduced across two Mac runs. Use the `video-check` group in Linux first. It compares 120 generated frames, ten-frame block digests, compressed slices, parameter sets, metadata, decoded frames and the stream against the local hash muxer. If the sources differ, start there. If only metadata differs, separate that from pixel equivalence and still check the full length. A short match alone does not establish a matching 2,400-frame encode.

## What happens at playback pace?

Local movies were generated at 30 frames/s with 360 frames, medium x264, CRF 20, maximum GOP 60, no audio. At [1080p](decode.json) and [2160p](uhd.json), the CPU decoder and the VideoToolbox path each produced **360 matching YUV420P frame hashes in order**. The validation path required a hardware surface and a download for comparison. The eight paced runs at each size kept the outputs on the selected device and discarded them with no rendering. All 16 jobs completed 360 frames. Timing covers process launch through exit with a 1× input rate, including FFmpeg's initial read behavior. The 12 seconds of source content took about 11.43–11.46 s of process time.

| Size | CPU median J | VideoToolbox median J | Paired saving J | Range across four pairs J | CPU power channel, software / hardware W |
| --- | ---: | ---: | ---: | ---: | ---: |
| 1920 × 1080 | 269.80 | 264.16 | 5.31 | 2.63–49.55 | 1.43 / 1.10 |
| 3840 × 2160 | 314.77 | 251.42 | 59.13 | 54.98–71.02 | 3.03 / 1.37 |

Each run includes a three-second recovery in the whole-system joules. CPU channel watts cover work alone. Each paired difference is CPU minus hardware for adjacent trials in A B B A B A A B order. The first 1080p CPU job had elevated system power, reaching 311.85 J. The comparison kept it. The 4K result was more consistent. Taking the ratio of the two 4K medians gives **20.1% less system energy** with the hardware path. This percentage and the within-pair median use different calculations. The panel stayed on with its brightness readout unchanged at 58.3%. Domain estimates can overlap. A separate decoder power estimate was unavailable.

Prioritize 4K for a native Linux check if an approved, working decode path already exists. Verify every output locally, then measure the cost of the actual player, hardware surfaces, transfers, compositing and delivery to the panel. Test dropped frames and image quality with the same source. These silent AC measurements cannot predict playback time on battery.

## What did faster encoding cost in quality?

A 90-frame smoke test passed on both paths. The [full comparison](encoding.json) used the same silent source, 1920 × 1080 at 30 Hz, 1,440 frames, 10 Mb/s requested, maximum GOP 30 and zero B frames. All eight movies had 48 keyframes, no B frames, and 1,440 verified comparisons against the source. Their decoded images and the generated reference were aligned by frame index for SSIM after timing. Both paths ran at background priority in A B B A B A A B order. Frame generation and writing the elementary stream are included. The score and file hash are separate.

| Encoder | Seconds | System J incl. 4 s | Mb/s | Mean SSIM | Lowest frame SSIM |
| --- | ---: | ---: | ---: | ---: | ---: |
| x264 medium, 16 threads | 19.630 | 530.30 | 10.046 | 0.998593 | 0.998203 |
| VideoToolbox, software fallback disabled | 2.869 | 140.89 | 9.989 | 0.995557 | 0.990346 |

The ratio of median wall times was 6.84×. Median energy per completed job including its recovery was 73.4% lower on the hardware path. The paired median saving was 16.76 s and 389.94 J. These energy windows have different lengths. They address cost to completion, leaving background power in the measurement. Reported encoder-domain watts during work rose from 0.006 to 0.459. The system rail remains the primary measure.

The four CPU streams were byte-identical. Hardware produced four different stream digests with matching frame counts, rate and SSIM at the shown precision. Bitwise repeatability and quality are separate criteria here. The hardware output had lower measured structural similarity, especially on the worst frame. This is one synthetic pattern at one bitrate. Preserve the CPU path where reproducible artifacts matter and check representative motion, fine text, quality and bitrate separately for any Linux alternative.
