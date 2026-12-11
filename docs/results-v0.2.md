# Reporting results

Submit raw per-run measurements plus a brief summary. Native runners can preserve their own output and provide a metadata file covering the fields below. Preparation-aware container adapters use [interface v2](container-interface-v2.md), with client-defined preparation metadata and breakdowns. Existing baseline outputs follow [interface v1](container-interface-v1.md).

## Required identity and environment

| Field | Meaning |
| --- | --- |
| Benchmark release and ID | Measurement-protocol revision, fixture release, and version-specific benchmark directory |
| Fixture identity | Scenario/seed, `state.ssz` SHA-256, pre-state root |
| Specification | Full commit and configuration identity |
| Correctness | Expected post-state root, observed post-state root, verification outcome |
| Implementation | Client, full commit, integration patch checksum if applicable, local modifications |
| Build | Release/debug mode, compiler/runtime version, flags and allocator/GC settings |
| Machine | CPU model, core count, RAM, OS/architecture, VM/container if applicable |
| Concurrency | Configured worker/thread count and whether other workloads overlapped |
| State/preparation policy | Ownership, existing caches, advance preparation, input-availability assumptions, and reuse policy |
| Trial mode | Fresh-process single upgrade or repeated upgrades in one process |

Do not include credentials, user home paths, private hostnames, or unrelated machine details.

## Three-category reporting format

Every new report should explicitly account for all three categories. Client-specific breakdowns, algorithms, cache contents, and instruments remain unrestricted.

| Category | Scope | Reporting field |
| --- | --- | --- |
| **1. Preprocessing** | Work that can complete before the final Heze block, including advance cache construction and maintenance. State which existing operational caches are reused. | `preprocessing` |
| **2. Additional pre-upgrade work** | Additional PQ work that must wait for the final Heze block or its resulting epoch processing and runs before `upgrade_to_pq()`. Exclude ordinary existing block/epoch processing. | `pre_upgrade` |
| **3. Upgrade work** | All work executed in `upgrade_to_pq()` with the declared prepared input, including final checks, remaining cache misses, state changes and construction. | Per-run `upgrade_ms` |

Use `preprocessing` and `pre_upgrade` objects at the top level for shared costs, or inside result rows for per-run costs. A row-level object overrides the corresponding top-level object for that row; it is not an additional cost to sum. Describe shared and incremental components inside the object's own breakdown if both are needed. `upgrade_ms` remains a measured, nonnegative duration in every result row.

For categories 1 and 2, use this common reporting convention:

| Field | Meaning |
| --- | --- |
| `status` | `measured`, `not_measured`, or `not_applicable` |
| `duration_ms` | Measured wall-clock milliseconds for the stated scope, or `null` when no meaningful single duration is available |
| `scope` | Client-defined description such as once per process, per transition, reused across trials, or incremental over a stated window |
| `notes` | Inputs and availability, work included/excluded, reuse/overlap, measurement method, and reasons for missing or inapplicable measurements |
| Other fields | Any client-defined breakdown, samples, maintenance costs, or memory metrics |

For `measured`, supply `duration_ms` or a documented measured breakdown; concurrent or incremental work need not be forced into one duration. For `not_measured` or `not_applicable`, use `duration_ms: null` and explain why in `notes`. `not_applicable` means the implementation has no work in that category; it must not stand for a missing measurement. Zero is reserved for an actual measurement, not an unavailable value.

Identify ordinary operational caches supplied at the boundary without charging their entire historical construction as additional PQ work. If a standalone harness rebuilds an ordinary cache, identify that as setup rather than a new fork cost. Explain any precomputable work deferred into categories 2 or 3.

Example excerpt (illustrative values, not benchmark results):

```json
{
  "preprocessing": {
    "status": "measured",
    "duration_ms": 1200.0,
    "scope": "once per process, reused across all upgrade trials",
    "notes": "PQ key derivation from pubkeys known before the final Heze block; ordinary operational lookups were already available."
  },
  "results": [
    {
      "iteration": 0,
      "run_kind": "first-in-process",
      "pre_upgrade": {
        "status": "not_measured",
        "duration_ms": null,
        "scope": "additional work for this transition before upgrade_to_pq",
        "notes": "The loaded fixture is already after epoch processing; additional final-block-dependent work was not instrumented."
      },
      "upgrade_ms": 2500.0
    }
  ]
}
```

This excerpt omits the existing identity/build/root fields; those remain required in a complete container result. A complete [illustrative JSON example](examples/three-category-result.json) uses real fixture identity with explicitly synthetic timing values. The [v2 schema](../schemas/runner-result-v2.schema.json) names both category objects while retaining arbitrary client metadata. Older v2 results remain schema-valid, but absent categories are missing accounting, not zero-cost observations or complete three-category reports.

Compare categories 2 and 3 together when assessing additional work after the cutoff. Their durations may be summed only when scopes match and do not overlap; a shared cost must not be charged again for every trial. Preserve the measured upgrade duration as category 3 even when category 2 is unknown. Do not publish a complete post-cutoff total when a constituent cost is unmeasured.

## Per-run measurements

Record a process/run identifier, iteration index, first-in-process flag, `upgrade_ms` for work remaining at the fork, and observed post-state root. Report preprocessing costs alongside these observations, with a client-defined breakdown and a clear explanation of whether costs are per-run, shared, incremental, or external. The main comparison is prepared execution with an advance-preparation cutoff before the final Heze block. Identify cold or deliberately incomplete-cache results as secondary experiments. There is no required list of preparation phases. Identify what was prepared, its input basis, reuse, and any final reconciliation; do not multiply a shared cost by the number of trials or count overlapping phases as a serial total.

Identify ordinary operational caches supplied at the input boundary and any precomputable work left inside the upgrade. Separately report additional PQ work requiring the final block or epoch results if it is performed outside `upgrade_to_pq`, including work added to epoch processing. Use client-defined metrics and explain scope and overlap; if this cost is unmeasured, say so rather than reporting zero or claiming the upgrade timing is the entire additional cost. The fixture starts after epoch processing and cannot itself measure that preceding work.

Include root computation, loading/decoding, validation, cache building, and cleanup timings when available, using explicit names and units. Record unsupported metrics as unavailable, not zero. Retained preparation memory and maintenance costs are useful when available, but a particular memory instrument or cache structure is not required.

For fresh processes, include `peak_process_rss_bytes` and its measurement method. For repeated trials, a process lifetime peak must be labeled as such. Include phase times and operation counts when available, with definitions. Particularly useful counts are registry size, registrations, accepted self registrations, applied consolidations, placeholder-key derivations, ranked candidates, and proposer sampling attempts.

Keep first-run samples visible. Distinguish fresh-process, repeated-process, and preparation reuse policies. Report sample count, median, minimum, and maximum where useful; include raw samples so other summaries can be computed. List any excluded runs and the reason rather than silently dropping slow ones.

## Comparison limits

Do not compare absolute client timings from different hardware as if they were controlled measurements. Preserve fixture/seed identity and preparation policy when aggregating results. Present advance preparation costs together with fork-time latency, and explain differences in when inputs are assumed available. Preparing from the final fixture is a useful experiment but is not by itself evidence that all that work can finish before the final Heze block on a live chain. Do not interpret differences between clients that include different amounts of precomputable work as inherent fork costs. A result using unverified expected roots is exploratory, not a verified benchmark result.

Link to the exact release and implementation revision. This makes the report useful even after the specification and benchmark evolve.
