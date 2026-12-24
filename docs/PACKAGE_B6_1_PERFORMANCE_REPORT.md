# B6.1 — Windows search and capacity measurements

## Scope

Local Windows host, B5.1 reference i7-13620H, 16 GB RAM, RTX 3050 Laptop 4 GB. Preflight free disk 46,046,257,152 bytes. This benchmark did not invoke model inference. The independent Ollama operational run completed its inference phase before the final measurement. Other isolated regression processes ran on the same host. CPU and available physical memory below are whole-machine observations and cannot be attributed solely to the directory.

A disposable PostgreSQL 18 database was populated progressively. One technically validated profile was created via the service. Remaining synthetic B3 identities were created through Foundry and given direct draft fixture rows for the read benchmark. Those rows test authorized administrative browsing without issuing artificial certificates. Each stage ran ANALYZE on profiles. Directory and literal bilingual-capable search (q=neutral) returned 25 results. Page uses the first continuation. Profile loads the same uncredentialed professional entry, including training and history. There were no private production records or active assignments in the load population.

## Method and results

FastAPI TestClient, authenticated factory owner, warm local loop, wall time measured per request to response, SQLAlchemy before_cursor_execute statement counts. Nearest-rank percentiles in milliseconds. Stages 100 and 1,000 used one reader and 100 samples per operation. Stage 500 used four concurrent readers, three groups of 334 per operation. Free RAM in MiB sampled after each operation group. CPU is the system busy percentage between group boundaries. Database size is pg_database_size in bytes sampled after setup at each tier. Growth is relative to 13653695 bytes before population growth and includes B3 data and indexes.

| Employees | Operation | Samples | SQL/request | p50 | p95 | p99 | Free RAM | CPU % | DB bytes | Growth |
|---:|---|---:|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | directory | 100 | 7 | 29.52 | 37.47 | 42.63 | 3735 | 51.1 | 14481087 | 827392 |
| 100 | search | 100 | 7 | 28.48 | 36.74 | 40.43 | 3760 | 52.4 | 14481087 | 827392 |
| 100 | profile | 100 | 16 | 27.08 | 32.3 | 35.05 | 3757 | 56.3 | 14481087 | 827392 |
| 100 | page | 100 | 7 | 25.27 | 27.88 | 29.97 | 3759 | 39.9 | 14481087 | 827392 |
| 500 | directory | 1002 | 7 | 72.62 | 101.37 | 116.99 | 3982 | 54.1 | 17381055 | 3727360 |
| 500 | search | 1002 | 7 | 66.02 | 95.39 | 114.24 | 3969 | 45.1 | 17381055 | 3727360 |
| 500 | profile | 1002 | 16 | 56.65 | 82.55 | 94.13 | 4090 | 45.7 | 17381055 | 3727360 |
| 500 | page | 1002 | 7 | 70.32 | 100.63 | 113.45 | 4005 | 51.2 | 17381055 | 3727360 |
| 1000 | directory | 100 | 7 | 63.36 | 80.21 | 84.21 | 3764 | 62.3 | 21094927 | 7441232 |
| 1000 | search | 100 | 7 | 62.77 | 89.84 | 94.17 | 3714 | 66.8 | 21094927 | 7441232 |
| 1000 | profile | 100 | 16 | 29.76 | 38.74 | 39.61 | 3880 | 60.6 | 21094927 | 7441232 |
| 1000 | page | 100 | 7 | 50.48 | 62.16 | 68.7 | 3889 | 47.1 | 21094927 | 7441232 |

### Repeatability at 500

| Operation | Round | Samples | p50 | p95 | p99 |
|---|---:|---:|---:|---:|---:|
| directory | 1 | 334 | 77.52 | 109.55 | 126.5 |
| directory | 2 | 334 | 65.33 | 87.74 | 97.28 |
| directory | 3 | 334 | 75.05 | 104.65 | 114.73 |
| search | 1 | 334 | 66.75 | 93.64 | 128.57 |
| search | 2 | 334 | 66.19 | 103.44 | 110.25 |
| search | 3 | 334 | 65.32 | 88.34 | 96.49 |
| profile | 1 | 334 | 56.25 | 87.23 | 95.48 |
| profile | 2 | 334 | 56.25 | 73.49 | 156.26 |
| profile | 3 | 334 | 58.77 | 83.29 | 89.2 |
| page | 1 | 334 | 71.45 | 100.76 | 112.06 |
| page | 2 | 334 | 67.22 | 95.42 | 108.62 |
| page | 3 | 334 | 72.36 | 101.88 | 149.87 |

## Findings

First-pass directory, search and next page each issued 43 statements. Profile issued 51. Batching live capability hints and removing unnecessary general source grants reduced these to 7 and 16 respectively. The initial and final concurrency levels and background load differ. No causal latency improvement is claimed.

At the four-reader 500-person stage the observed search p95 and p99 are below the experimental 200 and 500 ms targets, directory statements below 20, and profile p95 below 150 ms. This excludes network, browser rendering and inference. It does not characterize a fully certified portfolio. Live certificate checks can fan out per program and the B5.1 catalog can materialize a unit's governance history. Query count is not a fixed bound for other populations. Search uses substring predicates that may scan within the scope. No cold-cache isolation, dedicated process peak RSS, sustained saturation, matching workload or production capacity was established. Repeat with dense certificates, mixed rights, large histories and independent cold runs before setting service guarantees.

## Final certificate consistency fix and repeats

The figures above describe the first optimized build. The last fix changed the profile certificate metadata query to reuse one live validity decision. Directory, search and next page SQL did not change. The final profile repeats used the same uncredentialed entry and 16 statements. No model was called by the benchmark.

| Employees | Readers | Samples | p50 ms | p95 ms | p99 ms | Free MiB | CPU % |
|---:|---:|---:|---:|---:|---:|---:|---:|
| 100 | 1 | 100 | 24.52 | 28.85 | 30.98 | 3268 | 45.0 |
| 500 | 4 | 1002 | 157.04 | 195.93 | 219.07 | 2678 | 36.2 |
| 1000 | 1 | 100 | 68.89 | 99.09 | 103.29 | 2742 | 36.1 |
| 500 standalone | 4 | 1002 | 161.67 | 314.23 | 362.88 | 5683 | 19.3 |

The first repeat overlapped regression and the worker lease wait. The separate 500-person lab ran after other labs stopped. Its round p95 values were 332.11, 330.51 and 284.18 ms. The experimental profile target remains unmet for four readers. There is no evidence isolating a single cause. Capture SQL timing, session setup, connection waits and server-only traces separately before adopting an SLO. Do not extrapolate from the single-reader result or infer that other laboratories alone caused the difference.
