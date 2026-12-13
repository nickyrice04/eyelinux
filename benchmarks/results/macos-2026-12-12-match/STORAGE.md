# Storage, commits and sparse row layout

## Internal storage controls

A new temporary 1 GiB file on the same internal volume was used for [three rounds](storage.json) of seven operations. The sequential passes cover the file. Random and synchronized operations run for two seconds each. Writes include a final flush. The test uses `F_NOCACHE` on this Mac and `O_DIRECT` on Linux. Neither defines all caching and durability behavior across the stack. These are application measurements. Device peak rates and steady-state flash behavior remain unknown.

| Operation | Workers | Request | MB/s | p50 µs | p99 µs |
| --- | ---: | ---: | ---: | ---: | ---: |
| Sequential write | 1 | 8 MiB | 8,473 | — | — |
| Sequential read | 1 | 8 MiB | 10,262 | — | — |
| Sequential read | 4 | 8 MiB | 12,335 | — | — |
| Random read | 1 | 4 KiB | 69.3 | 57 | 79 |
| Random read | 8 | 4 KiB | 521.0 | 60 | 95 |
| Random read | 1 | 16 KiB | 249.4 | 64 | 88 |
| Synchronized write | 1 | 4 KiB | 1.1 | 3,906 | 4,402 |

Each column reports the median across runs. Four-KiB random reads reached 7.5 times the throughput with eight workers, at a 16 µs cost in p99 latency. That is a reason to test more outstanding reads for large sparse requests. A small decode step can already be in memory. Track both separately. Sequential write results varied from 5,912 to 8,830 MB/s. The small file makes that a particularly short measurement.

## Durable application writes

[Six permutations](transactions.json) of three transaction sizes wrote 768 generated 2 KiB records per case. SQLite used a 4 KiB page, WAL, synchronous FULL, Mac fullfsync and one explicit final truncate checkpoint. Start timing with the first transaction and stop after the checkpoint. Transaction latency includes the begin, inserts and commit. Each database was reopened read-only, checked for integrity and compared in row order to the input digest before removal.

| Rows per commit | Commits | Total ms | Transaction p99 ms | WAL bytes before checkpoint |
| ---: | ---: | ---: | ---: | ---: |
| 1 | 768 | 2,813 | 4.25 | 9,496,632 |
| 8 | 96 | 397 | 7.89 | 3,963,472 |
| 32 | 24 | 113 | 7.88 | 3,370,192 |

Grouping 32 records cut elapsed time by about 96% for the ready backlog. Each larger transaction took longer at p99. Those records were available immediately. A real writer has to include time spent waiting to fill a group. For a first implementation, group only already-queued items within the same durability and ownership boundary, impose a maximum age and acknowledge only after success. Test contention, partial groups, error handling and crash recovery separately. A normal reopen cannot establish power-loss safety.

## Fewer reads can still mean longer waits

The [row replay](layout.json) generated two anonymous files of 1,048,576 records each. Every record holds 144 bytes. The split layout keeps the three fields in separate contiguous regions. The packed layout keeps a complete record in one logical block, padding the end of each block. A 4 KiB block holds 28 rows and a 16 KiB block holds 113. Both tests use the Mac’s actual 16 KiB virtual-memory page size. No model files were used.

One thread gathered the same ordered rows into identical buffers. Every output was checked byte for byte against a separately generated reference. Times include building the copy list, reading the data and copying. Each request had 16 rows per token, with 96 pairs for one token and 12 pairs for 32 tokens. The first layout alternated in ABBA order.

| Explicit read | Tokens | Blocks split / packed | Split ms | Packed ms | Packed faster |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 KiB | 1 | 48 / 16 | 3.173 | 1.055 | 95 of 96 |
| 4 KiB | 32 | 1,418 / 509.5 | 95.958 | 34.412 | 12 of 12 |
| 16 KiB | 1 | 48 / 16 | 3.520 | 1.185 | 96 of 96 |
| 16 KiB | 32 | 1,146.5 / 501 | 86.371 | 37.638 | 12 of 12 |

With cache bypass requested, each distinct block costs one positional read. Full rows reduce that count. The same tests then used ordinary mappings on the same files, after the explicit passes. The map was reused across requests. Each first observation was followed by eight identical copies.

| Mapped layout | Tokens | Split first ms | Packed first ms | Split / packed repeats µs | Packed faster on first |
| --- | ---: | ---: | ---: | ---: | ---: |
| 4 KiB | 1 | 1.169 | 1.164 | 0.125 / 0.083 | 55 of 96 |
| 4 KiB | 32 | 10.636 | 14.630 | 3.803 / 2.438 | 0 of 12 |
| 16 KiB | 1 | 1.216 | 1.173 | 0.125 / 0.083 | 53 of 96 |
| 16 KiB | 32 | 10.780 | 13.816 | 3.625 / 2.417 | 0 of 12 |

The packed layout lost **all 24** larger first-observation mapping pairs. Its repeated copies were faster. Cache residency, the small shared scale and bias regions, and read-ahead are possible explanations. The replay does not distinguish them. Neither phase represents a guaranteed cold start. The tiny repeat values are close to timer resolution. The original coarse-clock pass was discarded and the complete run repeated with a finer Mac duration clock.

**Decision.** Keep the original table. On Linux, compare bounded read concurrency and request size first. Repacking makes sense only after a test of the intended I/O path and a full [first-token check](SEYMOUR.md).
