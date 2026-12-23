# Benchmark

Measured by benchmark.py. Results apply to this computer and these inputs only.

| Setting | Value |
|---|---|
| Date | 2026-12-23 |
| Processor | Apple M5 |
| Logical cores | 10 |
| System | macOS-26.5.2-arm64-arm-64bit |
| Python | 3.11.15 |
| Engine | m5.0+75cd8656c166 |
| Command | `python benchmark.py` |

## Demo requests

Each row is 50 runs after one warm-up, including file reads and JSON output.

| Request | Median ms | Slowest ms |
|---|---:|---:|
| Schedule | 3.9 | 5.2 |
| Schedule with material check | 4.1 | 5.0 |
| Import preview | 0.8 | 1.3 |
| Recovery comparison | 6.0 | 6.8 |
| Schedule with 9 signed events | 4.6 | 5.4 |
| Briefing | 6.6 | 8.3 |
| Replay from stored files | 4.3 | 5.6 |

## Generated factories

Each row is 5 runs of one full schedule after one warm-up, including file reads and JSON output. Memory is the peak Python allocation in a separate run.

| Shape | Operations | Items | Links | Median ms | Slowest ms | Peak MB | JSON MB |
|---|---:|---:|---:|---:|---:|---:|---:|
| Lines | 100 | 130 | 230 | 2 | 2 | 2 | 0.2 |
| Lines | 1,000 | 1,300 | 2,330 | 16 | 17 | 9 | 1.6 |
| Lines | 10,000 | 13,000 | 23,330 | 173 | 175 | 75 | 16.1 |
| Single chain | 100 | 121 | 101 | 4 | 4 | 6 | 0.7 |
| Single chain | 500 | 601 | 501 | 80 | 84 | 69 | 15.9 |
| Single chain | 1,000 | 1,201 | 1,001 | 313 | 329 | 272 | 63.0 |

## Reading the results

- Long chains grow with the square of their length, because every operation keeps its full path and the evidence for each step. Lines of ordinary length do not show this.
- The chain is a deliberate worst case. No plant data was used to choose either shape.
- The generated factories do not use the material check, recovery options or signed events, so those are measured only at demo size.

## Saved scenarios

A separate manual run on the same day used the service on this computer with a temporary PostgreSQL 16.13 database. Client and server shared the machine. The script is not kept in the repository.

| Load | Saves | Failed | Median ms | Slowest ms |
|---|---:|---:|---:|---:|
| One at a time | 30 | 0 | 19 | 30 |
| 20 at once | 200 | 0 | 216 | 264 |

All 200 scenarios from the second row gave the same result when replayed. This ran before the five-second database limit and the single file copy per request were added.
