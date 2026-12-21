# Windows performance evidence

Host reference from B5.1, i7-13620H, 16 GB RAM, RTX 3050 Laptop 4 GB. This exercise used synthetic PostgreSQL 18 fixtures, authenticated local FastAPI TestClient, no external provider. Before baseline 43,705,430,016 bytes were free. The later resumed environment reported 141,328,314,368 bytes before further labs. Earlier measurements are not a controlled causal comparison.

## Population and measurement

Three growing populations of 100, 500 and 1,000 published local profiles. Each employee went through B3 technical validation and B6.1 publication. The synthetic setup used a deterministic test adapter. One additional published person in a different unit was excluded. Four in-scope people carried certificate evidence including two live eligible profiles, one with two independently certified programs, one expired and one revoked. The others lacked required proof. The opening required an approved directional equivalence and a specific program. Five committed full runs per tier each yielded exactly the expected population, two qualified and two stale. Model usage count was unchanged across matching and comparison. The small certified fraction is a major limit on extrapolation.

Each cell below is p50 / p95 / p99 wall milliseconds using nearest ranks. Five samples mean p95 and p99 both equal the maximum. Total is the complete match API transaction. Scan includes batch reads, score calculations, live verification and row insertion. The nested times must not be added. Ranking is a separate timed dense-rank SQL top-two query. Comparison is a separate API call for both leaders with live rechecks.

People | Total | Scan | Verification | Scoring | Rank | Compare
---|---|---|---|---|---|---
100 | 160.94 / 172.47 / 172.47 | 134.74 / 143.18 / 143.18 | 60.43 / 64.48 / 64.48 | 0.94 / 0.97 / 0.97 | 0.45 / 0.75 / 0.75 | 86.07 / 90.32 / 90.32
500 | 526.10 / 553.88 / 553.88 | 496.52 / 522.19 / 522.19 | 80.68 / 85.89 / 85.89 | 4.81 / 5.45 / 5.45 | 0.82 / 0.97 / 0.97 | 110.63 / 117.41 / 117.41
1000 | 1060.25 / 1290.78 / 1290.78 | 1015.22 / 1236.97 / 1236.97 | 90.39 / 123.40 / 123.40 | 9.94 / 11.79 / 11.79 | 1.92 / 4.63 / 4.63 | 126.90 / 148.32 / 148.32

People | SQL per match | Database bytes | Host CPU busy | Available RAM MiB before / after
---|---:|---:|---:|---
100 | 311 | 17,962,687 | 19.4% | 6053 / 6051
500 | 727 | 32,326,159 | 38.0% | 6051 / 5594
1000 | 1247 | 52,757,007 | 44.3% | 5594 / 5620

Memory pressure as change in host available memory is approximate. CPU times and available physical memory are system-wide, not isolated process peaks. Database size includes setup and previous snapshots. Query count includes one insert per result. Full regression ran during portions of the lab. Timings precede the final sponsor grant recheck, which adds a fixed number of authorization reads to a request. The final-build repeat follows below.

## Four readers at 500

Profile | Samples | SQL per request | p50 | p95 | p99
---|---:|---:|---:|---:|---:
Ordinary | 1002 | 9 | 36.06 | 47.48 | 53.77
Two certificates | 100 | 115 | 172.62 | 202.58 | 212.18

The ordinary reference passed the experimental 150 ms p95 objective. The dual-certificate case missed it. Investigate batching B4 validation and bulk inserting stored results while maintaining current revocation checks. Increase certified profile density and sample counts before evaluating sustained service objectives. No production capacity certification.

## Final implementation repeat

Fresh isolated cluster. Same synthetic population, instrumentation and five committed runs at each size. The last build includes checks of sponsor and reviewer authority. Native Windows acceptance ran separately on the same host during part of this exercise. The measured matching workflow itself made no model calls. Timing cells again show p50 / p95 / p99 ms.

People | Total | Scan | Verification | Score | Rank | Compare
---|---|---|---|---|---|---
100 | 182.42 / 184.89 / 184.89 | 142.30 / 145.94 / 145.94 | 65.61 / 69.91 / 69.91 | 2.24 / 2.37 / 2.37 | 0.50 / 0.71 / 0.71 | 87.07 / 112.70 / 112.70
500 | 481.17 / 516.53 / 516.53 | 441.95 / 475.72 / 475.72 | 72.48 / 95.49 / 95.49 | 5.52 / 6.09 / 6.09 | 0.90 / 0.93 / 0.93 | 92.70 / 115.49 / 115.49
1000 | 923.32 / 961 / 961 | 879.48 / 910.95 / 910.95 | 81.62 / 112.25 / 112.25 | 9.67 / 9.95 / 9.95 | 1.79 / 3.47 / 3.47 | 91.37 / 112.04 / 112.04

People | SQL per match | Database bytes | Host CPU busy | Available RAM MiB after
---|---:|---:|---:|---:
100 | 355 | 17,962,687 | 9.7% | 5403
500 | 771 | 32,604,687 | 16.4% | 5050
1000 | 1291 | 53,270,207 | 9.0% | 5275

Ordinary profile detail under four readers at 500 profiles recorded 1,002 reads at 9 statements and 29.55 / 34.15 / 52.52 ms. Dual-certificate detail recorded 100 reads at 115 statements and 152.81 / 168.50 / 187.96 ms. Both runs missed the dual-certificate target. The 1,000-person scan returned 996 insufficient, two qualified and two stale outcomes. Neither run establishes dense-evidence or production scalability.
