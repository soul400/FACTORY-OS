# Windows capacity and performance — B5.1

## Executive findings

In the three rounds of six timed requests, board SQL statements per request fell from 251 to 11 and unit-list statements from 579 to 5. The median of the three round p50 values fell from 299.55 ms to 51.67 ms for the board and 674.47 ms to 36.85 ms for units. These are observations on one laptop with changing background load. The statement count benefit is more portable than the timings. No production SLO or GPU concurrency is certified.

## Host and safety envelope

Windows, Intel Core i7-13620H, 10 physical and 16 logical cores. OS-visible memory 16,473,616 KiB, available 4,092,348 KiB at first check. CPU load 39%. Intel UHD and NVIDIA GeForce RTX 3050 Laptop GPU. NVIDIA total 4,096 MiB, free 3,282 MiB and utilization 33% at first sample. SSD 512,110,190,592 bytes with 46,858,354,688 bytes free on C at inspection. Python 3.14.11, Node 26.13.0, pnpm 10.33.0, Next 15.5.29, PostgreSQL 18.3, Ollama 0.40.25. Local inventory qwen2.5:3b and qwen3.5:9b. Only qwen2.5:3b used for native regression. No new model installed. Existing listeners on 5432 and 11434 were left untouched. The laboratory used a random separate DB port and web/API 3016/8016.

The load harness stopped escalation below 1,800 MiB available RAM, 12,000 MiB disk free or 400 MiB NVIDIA free at stage checks. These are experiment safeguards, not approved thresholds. No escalation above four worker threads given limited laptop RAM, shared foreground use, observed scheduling variation and a concurrent regression process. No concurrent GPU inference load test. The native run had nine actual calls separately from load adapters. Load tests used local deterministic OllamaAdapter discovery and a fixed 12 input / 4 output token response, no inference. Neither device telemetry samples nor aggregate native calls establish inference latency under concurrency.

## Reproduction design

Fresh loopback clusters restricted to factory_os_test and a non-admin login. Target-data directory verified at startup, then test connection and port verified. First diagnostic before1 stopped when a redundant data_directory check was refused to the low-privilege role. Retained the admin startup check and matched the test connection to the cluster port without privilege changes. The valid comparison uses before2 / after1.

- Authenticated TestClient, no web transport overhead. One internal factory and default units, 32 one-step synthetic plan drafts. One warm-up then three rounds. Count SQLAlchemy before_cursor_execute callbacks per request. The response includes all 32 drafts on the default page. PCI/GPU samples are not process-specific.
- Independent fresh bulk fixtures loadbefore / loadafter. Change one dimension at a time. Start 10 empty managed companies, add 100 reusable synthetic active **legacy test agents** with pinned assignments, enqueue 1,000 neutral synthetic tasks. Then 30 scopes, 500 such agents, 10,000 tasks total. These are not 500 manufactured, professionally certified or concurrently running employees. Finally insert 100,000 synthetic audit events for one company. Database fixtures are separate from administrative approval paths.
- At 1,000 tasks test one run_once worker. At 10,000 test one then four. After audit growth test four. Each group warms with one claim per worker then three timed rounds of three claims each per thread. Workers use independent sessions in a thread pool, not independent OS processes. Queues were deliberately not drained. Each run completed 100 tasks including warm-up. Never equate backlog with throughput.
- Percentiles use nearest rank within each short round. p95 and p99 often both equal the maximum. CPU is sampled system-wide using Windows time counters. Invalid values outside 0–100 are excluded and shown as NA. Free RAM is host-wide. Busy fraction is summed call durations divided by elapsed wall time and thread count, including blocking. Natural lock samples are endpoint observations, not continuous traces. No assertion of zero contention.

## API measurements

Fixture | Endpoint | Round | n | SQL/request | p50/p95/p99 ms | req/s | CPU % | Free MiB | errors
---|---|---:|---:|---:|---|---:|---:|---:|---:
before2 | board | 1 | 6 | 251 | 314.42/421.41/421.41 | 3.01 | 49 | 3434 | 0
before2 | board | 2 | 6 | 251 | 299.55/333.22/333.22 | 3.39 | 45.9 | 3484 | 0
before2 | board | 3 | 6 | 251 | 275.89/451.51/451.51 | 3.09 | 47.6 | 3475 | 0
before2 | units | 1 | 6 | 579 | 602.91/1005.26/1005.26 | 1.49 | 45.2 | 3464 | 0
before2 | units | 2 | 6 | 579 | 674.47/755.6/755.6 | 1.5 | 47.9 | 3459 | 0
before2 | units | 3 | 6 | 579 | 717.65/865.26/865.26 | 1.44 | 49.5 | 3455 | 0
after1 | board | 1 | 6 | 11 | 51.67/61.94/61.94 | 18.3 | 34.7 | 4181 | 0
after1 | board | 2 | 6 | 11 | 62.19/74.57/74.57 | 15.97 | 45 | 4207 | 0
after1 | board | 3 | 6 | 11 | 49.05/71.75/71.75 | 18.34 | 50.2 | 4204 | 0
after1 | units | 1 | 6 | 5 | 37.97/54.62/54.62 | 24.06 | 19.4 | 4198 | 0
after1 | units | 2 | 6 | 5 | 36.85/50.33/50.33 | 25.42 | 38.5 | 4194 | 0
after1 | units | 3 | 6 | 5 | 28.1/33.89/33.89 | 34.8 | NA | 4197 | 0
loadbefore | tasks1000 | 1 | 6 | 4 | 51.28/63.71/63.71 | 18.84 | 47 | 3362 | 0
loadbefore | tasks1000 | 2 | 6 | 4 | 51.4/73.73/73.73 | 18.77 | 56.1 | 3365 | 0
loadbefore | tasks1000 | 3 | 6 | 4 | 49.29/71.72/71.72 | 18.28 | 52.4 | 3370 | 0
loadbefore | tasks10000 | 1 | 6 | 4 | 67.72/85.5/85.5 | 14.54 | 60.1 | 3398 | 0
loadbefore | tasks10000 | 2 | 6 | 4 | 55.65/81.55/81.55 | 17.14 | 51.9 | 3479 | 0
loadbefore | tasks10000 | 3 | 6 | 4 | 52.24/75.33/75.33 | 17.76 | 52 | 3476 | 0
loadbefore | audit | 1 | 3 | 4 | 106.24/114.69/114.69 | 9.57 | 46 | 3437 | 0
loadbefore | audit | 2 | 3 | 4 | 110.49/136.79/136.79 | 8.73 | 44.5 | 3433 | 0
loadbefore | audit | 3 | 3 | 4 | 97.83/123.93/123.93 | 9.52 | 50.2 | 3454 | 0
loadafter | tasks1000 | 1 | 6 | 4 | 39.86/49.69/49.69 | 24.53 | 60.3 | 4199 | 0
loadafter | tasks1000 | 2 | 6 | 4 | 41.49/49.25/49.25 | 23.26 | 35 | 4200 | 0
loadafter | tasks1000 | 3 | 6 | 4 | 34.6/37.48/37.48 | 28.76 | 48.9 | 4205 | 0
loadafter | tasks10000 | 1 | 6 | 4 | 34.55/51.81/51.81 | 26.04 | 21.3 | 4262 | 0
loadafter | tasks10000 | 2 | 6 | 4 | 38.11/46.98/46.98 | 26.11 | 24.2 | 4262 | 0
loadafter | tasks10000 | 3 | 6 | 4 | 28.58/30.47/30.47 | 35.03 | 20.5 | 4263 | 0
loadafter | audit | 1 | 3 | 4 | 123.64/124.98/124.98 | 8.29 | 38.6 | 4188 | 0
loadafter | audit | 2 | 3 | 4 | 150.07/162.49/162.49 | 6.53 | 30.1 | 4186 | 0
loadafter | audit | 3 | 3 | 4 | 107.33/137.3/137.3 | 8.75 | 34.4 | 4187 | 0
loadplan | 0013tasks | 1 | 5 | 4 | 41.75/52.19/52.19 | 23.7 | 25 | 4538 | 0
loadplan | 0013tasks | 2 | 5 | 4 | 44.4/67.37/67.37 | 21.41 | 13.9 | 4533 | 0
loadplan | 0013tasks | 3 | 5 | 4 | 35.33/47.33/47.33 | 25.39 | 32.7 | 4522 | 0
loadplan | 0013audit_events | 1 | 5 | 4 | 31.07/44.18/44.18 | 31.26 | 37.7 | 4568 | 0
loadplan | 0013audit_events | 2 | 5 | 4 | 53.93/54.82/54.82 | 19.07 | 42 | 4564 | 0
loadplan | 0013audit_events | 3 | 5 | 4 | 47.68/52.19/52.19 | 21.68 | 25.7 | 4563 | 0
loadplan | 0014tasks | 1 | 5 | 4 | 47.82/62.32/62.32 | 19.68 | 38 | 4564 | 0
loadplan | 0014tasks | 2 | 5 | 4 | 50.98/329.13/329.13 | 9.57 | 40.3 | 4547 | 0
loadplan | 0014tasks | 3 | 5 | 4 | 52.89/58.83/58.83 | 19.72 | 16.2 | 4599 | 0
loadplan | 0014audit_events | 1 | 5 | 4 | 34.03/47.35/47.35 | 28.98 | 38.4 | 4597 | 0
loadplan | 0014audit_events | 2 | 5 | 4 | 32.99/53/53 | 26.99 | 34.3 | 4595 | 0
loadplan | 0014audit_events | 3 | 5 | 4 | 30.7/33.52/33.52 | 32.35 | 34.6 | 4594 | 0

## Queue observations

Group A has 10 scopes and 1k tasks, B1/B4 have 30 scopes and 10k tasks with one/four workers, C has the additional 100k events. All sampled nonqueued task states were Completed. Age is seconds since oldest queued task creation per tenant, min–max over tenants. Tenant order in the raw local arrays follows synthetic company ID. Scheduled backlog age is not proof of starvation or fairness.

Fixture | Group | Round | n | Threads | p50/p95/p99 ms | tasks/s | busy | depth | age range s | CPU % | Free MiB | waiting locks
---|---|---:|---:|---:|---|---:|---:|---:|---|---:|---:|---:
loadbefore | A | 1 | 3 | 1 | 98.95/116.07/116.07 | 9.51 | 0.992 | 996 | 3.7–3.7 | 46 | 3373 | 0
loadbefore | A | 2 | 3 | 1 | 94.01/99.12/99.12 | 10.69 | 0.998 | 993 | 4–4 | 52.6 | 3438 | 0
loadbefore | A | 3 | 3 | 1 | 106.63/112.58/112.58 | 9.51 | 0.999 | 990 | 4.3–4.3 | 51.6 | 3450 | 0
loadbefore | B1 | 1 | 3 | 1 | 239.73/277.03/277.03 | 4.12 | 0.998 | 9986 | 13.7–23.1 | 59.2 | 3437 | 0
loadbefore | B1 | 2 | 3 | 1 | 226.48/240.05/240.05 | 4.54 | 0.999 | 9983 | 14.3–23.8 | 48.7 | 3523 | 0
loadbefore | B1 | 3 | 3 | 1 | 234.41/265.2/265.2 | 4.16 | 0.999 | 9980 | 15.1–24.6 | 46.6 | 3522 | 0
loadbefore | B4 | 1 | 12 | 4 | 409.02/581.4/581.4 | 8.82 | 0.922 | 9964 | 17.4–26.8 | 52.5 | 3466 | 0
loadbefore | B4 | 2 | 12 | 4 | 260.03/388.93/388.93 | 13.08 | 0.943 | 9952 | 18.3–27.8 | 48.5 | 3467 | 0
loadbefore | B4 | 3 | 12 | 4 | 339.86/487.24/487.24 | 10.36 | 0.887 | 9940 | 19.5–29 | 54.9 | 3448 | 0
loadbefore | C | 1 | 12 | 4 | 440.53/591.73/591.73 | 8.46 | 0.957 | 9924 | 29.8–39.2 | 55.6 | 3323 | 0
loadbefore | C | 2 | 12 | 4 | 394.56/465.37/465.37 | 10.11 | 0.903 | 9912 | 31–40.4 | 48 | 3378 | 0
loadbefore | C | 3 | 12 | 4 | 395.24/570.52/570.52 | 8.83 | 0.927 | 9900 | 32.4–41.8 | 56.9 | 3344 | 0
loadafter | A | 1 | 3 | 1 | 103.39/106.72/106.72 | 9.68 | 0.998 | 996 | 2.7–2.7 | 31.6 | 4204 | 0
loadafter | A | 2 | 3 | 1 | 105.61/113.91/113.91 | 9.5 | 0.996 | 993 | 3–3 | 39 | 4202 | 0
loadafter | A | 3 | 3 | 1 | 100.88/113.41/113.41 | 9.89 | 0.998 | 990 | 3.3–3.3 | 33.9 | 4207 | 0
loadafter | B1 | 1 | 3 | 1 | 148.61/167.46/167.46 | 6.82 | 0.999 | 9986 | 10.3–17.6 | 28.6 | 4261 | 0
loadafter | B1 | 2 | 3 | 1 | 177.81/181.54/181.54 | 5.64 | 0.999 | 9983 | 10.9–18.2 | 34.6 | 4330 | 0
loadafter | B1 | 3 | 3 | 1 | 135.53/135.83/135.83 | 7.48 | 0.999 | 9980 | 11.3–18.6 | 5.2 | 4342 | 0
loadafter | B4 | 1 | 12 | 4 | 295.99/326.5/326.5 | 13.23 | 0.974 | 9964 | 12.8–20.1 | 25.8 | 4303 | 0
loadafter | B4 | 2 | 12 | 4 | 268.22/366.53/366.53 | 13.42 | 0.942 | 9952 | 13.7–21 | 30.7 | 4292 | 0
loadafter | B4 | 3 | 12 | 4 | 283.93/379.37/379.37 | 12.32 | 0.93 | 9940 | 14.7–22 | 41.2 | 4283 | 0
loadafter | C | 1 | 12 | 4 | 315.39/409.69/409.69 | 11.63 | 0.919 | 9924 | 25.6–32.9 | 39.5 | 4181 | 0
loadafter | C | 2 | 12 | 4 | 304.53/374.78/374.78 | 12.26 | 0.966 | 9912 | 26.6–33.9 | 31.6 | 4174 | 0
loadafter | C | 3 | 12 | 4 | 317.43/444.11/444.11 | 11.33 | 0.951 | 9900 | 27.7–35 | 27.4 | 4171 | 0

## Plans, observed scan work and lock probe

EXPLAIN ANALYZE BUFFERS JSON on latest 100 rows by company and creation time. Examined is leaf actual rows plus rows removed by filter where reported, not all heap pages. The separate board plan probe selects history for an empty draft and is not evidence of a faster join. In fresh bulk fixtures prior to dedicated statistics refresh, the audit leaf visited 100,007 index entries both times. Performance for the audit burst varied adversely after the change. Index existence is not a guarantee of selection.

The controlled loadplan laboratory used one 30/500/10,000 fixture plus 100,000 audit rows with staggered timestamps. ANALYZE ran on both tables before the pair. The same database and rows were probed at 0013 then after upgrade to 0014. The 0013 phase used the unchanged listing handlers in the current checkout. A separate forced two-session row-lock probe used pg_locks.waitstart and an intentional 80 ms minimum hold after a waiter was observed. Observed waits were 183.158 and 95.006 ms. This measures the forced wait, not a causal reduction. No production lock change.

Fixture | Query | Leaf | Examined | DB ms | sampled waiters
---|---|---|---:|---:|---:
before2 | empty events | Index Scan | 0 | 0.038 | 0
after1 | empty events | Index Scan | 0 | 0.026 | 0
loadbefore | tasks A | Index Scan | 100 | 0.303 | 0
loadbefore | tasks B | Bitmap Index Scan | 516 | 1.309 | 0
loadbefore | audit C | Bitmap Index Scan | 100007 | 60.06 | 0
loadafter | tasks A | Index Scan | 100 | 0.278 | 0
loadafter | tasks B | Bitmap Index Scan | 516 | 1.873 | 0
loadafter | audit C | Bitmap Index Scan | 100007 | 64.519 | 0
loadplan | 0013 tasks 1 | Bitmap Index Scan | 514 | 1.008 | 0
loadplan | 0013 tasks 2 | Bitmap Index Scan | 514 | 1.04 | 0
loadplan | 0013 tasks 3 | Bitmap Index Scan | 514 | 1.253 | 0
loadplan | 0013 audit 1 | Index Scan | 631 | 0.181 | 0
loadplan | 0013 audit 2 | Index Scan | 631 | 0.217 | 0
loadplan | 0013 audit 3 | Index Scan | 631 | 0.299 | 0
loadplan | 0014 tasks 1 | Index Scan | 100 | 0.778 | 0
loadplan | 0014 tasks 2 | Index Scan | 100 | 0.631 | 0
loadplan | 0014 tasks 3 | Index Scan | 100 | 0.181 | 0
loadplan | 0014 audit 1 | Index Scan | 631 | 0.305 | 0
loadplan | 0014 audit 2 | Index Scan | 631 | 0.483 | 0
loadplan | 0014 audit 3 | Index Scan | 631 | 0.28 | 0

The refreshed task plan reduced leaf work from 514 to 100. API wall time did not consistently improve. The refreshed audit scan still examined 631 entries. Revisit index value with realistic tenant distributions and write amplification. No reliance on production optimizer settings.

## Hardware snapshots

Fixture | Stage | RAM free MiB | Disk free MiB | GPU utilization %, used MiB, free MiB
---|---|---:|---:|---
before2 | start | 3479 | 44482 | 50, 673, 3290
before2 | done | 3453 | 44477 | 23, 683, 3280
after1 | start | 4178 | 44590 | 0, 2352, 1611
after1 | done | 4196 | 44591 | 0, 2352, 1611
loadbefore | start | 3335 | 44426 | 28, 731, 3232
loadbefore | 10,0,0 | 3350 | 44426 | 28, 731, 3232
loadbefore | 10,100,0 | 3358 | 44426 | 32, 732, 3231
loadbefore | 10,100,1000 | 3351 | 44426 | 28, 740, 3223
loadbefore | workers1 | 3370 | 44409 | 26, 742, 3221
loadbefore | 30,100,1000 | 3451 | 44408 | 64, 740, 3223
loadbefore | 30,500,1000 | 3369 | 44409 | 23, 740, 3223
loadbefore | 30,500,10000 | 3319 | 44407 | 31, 741, 3222
loadbefore | workers1 | 3476 | 44401 | 26, 721, 3242
loadbefore | workers4 | 3522 | 44401 | 24, 729, 3234
loadbefore | audit | 3448 | 44404 | 23, 730, 3233
loadbefore | workers4 | 3454 | 44330 | 26, 730, 3233
loadbefore | done | 3344 | 44330 | 30, 731, 3232
loadafter | start | 4208 | 44541 | 0, 2352, 1611
loadafter | 10,0,0 | 4200 | 44542 | 0, 2352, 1611
loadafter | 10,100,0 | 4192 | 44542 | 0, 2352, 1611
loadafter | 10,100,1000 | 4201 | 44524 | 0, 2352, 1611
loadafter | workers1 | 4205 | 44522 | 0, 2352, 1611
loadafter | 30,100,1000 | 4207 | 44524 | 0, 2352, 1611
loadafter | 30,500,1000 | 4196 | 44523 | 0, 2352, 1611
loadafter | 30,500,10000 | 4184 | 44520 | 0, 2352, 1611
loadafter | workers1 | 4263 | 44515 | 0, 2352, 1611
loadafter | workers4 | 4342 | 44515 | 0, 2352, 1611
loadafter | audit | 4283 | 44513 | 0, 2352, 1611
loadafter | workers4 | 4187 | 44395 | 0, 2352, 1611
loadafter | done | 4171 | 44395 | 0, 2352, 1611
loadplan | start | 4610 | 44312 | 0, 2352, 1611
loadplan | 10,0,0 | 4598 | 44312 | 0, 2352, 1611
loadplan | 10,100,0 | 4615 | 44312 | 0, 2352, 1611
loadplan | 10,100,1000 | 4628 | 44297 | 0, 2352, 1611
loadplan | 30,100,1000 | 4564 | 44295 | 0, 2352, 1611
loadplan | 30,500,1000 | 4557 | 44296 | 0, 2352, 1611
loadplan | 30,500,10000 | 4564 | 44294 | 0, 2352, 1611
loadplan | Audit insertion | 4540 | 44289 | 0, 2352, 1611
loadplan | 0013 | 4516 | 44197 | 0, 2352, 1611
loadplan | 0014 | 4522 | 44184 | 0, 2352, 1611
loadplan | done | 4593 | 44185 | 0, 2352, 1611

## Proposed owner review targets only

For the 32-draft local fixture, propose p95 under 100 ms for both scoped reads and at most 20 statements per request, against observed post-change round p95 maxima of 74.57 and 54.62 ms. For deterministic four-worker C, propose at least 9 completed tasks/s in steady state. No cross-tenant errors, duplicate effects, unexplained charges or silent fallbacks allowed. Validate again with at least 1,000 timed reads per endpoint, mixed tenants, cold and warm runs, sustained concurrency, hardware peaks and a tail-latency review before adopting any SLO. Separate device sampling during actual inference and a longer per-tenant fairness study remain open.
