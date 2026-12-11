# Reporting results

Submit raw per-run measurements plus a brief summary. Native runners can preserve their own output and provide a metadata file covering the fields below. Container adapters use the common [interface v1 JSON envelope](container-interface.md), with additional client-specific fields allowed.

## Required identity and environment

| Field | Meaning |
| --- | --- |
| Benchmark release and ID | Repository tag and version-specific benchmark directory |
| Fixture identity | Scenario/seed, `state.ssz` SHA-256, pre-state root |
| Specification | Full commit and configuration identity |
| Correctness | Expected post-state root, observed post-state root, verification outcome |
| Implementation | Client, full commit, integration patch checksum if applicable, local modifications |
| Build | Release/debug mode, compiler/runtime version, flags and allocator/GC settings |
| Machine | CPU model, core count, RAM, OS/architecture, VM/container if applicable |
| Concurrency | Configured worker/thread count and whether other workloads overlapped |
| State policy | Uniquely owned or retained/shared input; existing caches and warmup policy |
| Trial mode | Fresh-process single upgrade or repeated upgrades in one process |

Do not include credentials, user home paths, private hostnames, or unrelated machine details.

## Per-run measurements

Record a process/run identifier, iteration index, first-in-process flag, complete `upgrade_ms`, and observed post-state root. Include root computation, loading/decoding, validation, cache building, and cleanup timings when available, using explicit names and milliseconds. Record unsupported metrics as unavailable, not zero.

For fresh processes, include `peak_process_rss_bytes` and its measurement method. For repeated trials, a process lifetime peak must be labeled as such. Include phase times and operation counts when available, with definitions. Particularly useful counts are registry size, registrations, accepted self registrations, applied consolidations, placeholder-key derivations, ranked candidates, and proposer sampling attempts.

Keep first-run samples visible. Summarize fresh-process and repeated-process trials separately. Report sample count, median, minimum, and maximum; include all raw samples so other summaries can be computed. List any excluded runs and the reason rather than silently dropping slow ones.

## Comparison limits

Do not compare absolute client timings from different hardware as if they were controlled measurements. Preserve fixture/seed identity when aggregating results. A result using unverified expected roots is exploratory, not a verified benchmark result.

Link to the exact release and implementation revision. This makes the report useful even after the specification and benchmark evolve.
