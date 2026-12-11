# Client-neutral container interface, version 2

This contract lets a common harness run different clients against the same released fixture. An implementation may use its own language, state representation, and internal benchmark framework. A thin adapter can expose the interface below.

The container interface version, benchmark/spec version, and client revision are separate identities. Interface v2 allows client-defined preparation policies and targets the same released `pq-orbit-pr5989-b9bcbcc` fixtures. It keeps the common result envelope, permits arbitrary policy identifiers and client-defined preparation metadata, and does not require every client to implement the reference cold baseline. The [original v1 contract](container-interface-v1.md) remains applicable to the published Lighthouse v0.1.0 image.

## Inputs and invocation

An image must accept this command after its default entrypoint:

```text
run --fixture /fixtures --runs N --cache-policy POLICY --output /results/result.json
```

| Argument | Contract |
| --- | --- |
| `--fixture PATH` | Directory containing the released `state.ssz`, `manifest.json`, `config.yaml`, and `presets/` |
| `--runs N` | Positive number of measured upgrades, each starting from the same logical fixture state; preparation may be reused as documented |
| `--cache-policy POLICY` | Client-defined preparation/cache policy identifier; advertise supported values and reject unsupported ones |
| `--output PATH` | JSON result file written after all requested iterations pass validation |

The harness mounts `/fixtures` read-only and `/results` writable. The measured runner must work without runtime network access and accept a numeric UID/GID supplied by Docker. Client-specific preparation commands, extra read-only input/cache mounts, writable preparation volumes, and additional options are allowed when documented. Preparation can happen in the same invocation or a separate stage; there is no prescribed `prepare` command or cache file format. Record the actual invocation and preparation costs. Unsupported policies must fail rather than fall back silently.

For compatibility, `cold` means the original uniquely owned, freshly decoded, unprepared baseline, and `tree-warm` adds only explicit pre-state hashing. A client can offer either, both, or neither. Use a distinct policy name for migration preparation or a normal-client cache/ownership strategy.

The harness verifies the archive against the selected release's checksums and selects a compatible image. Images may specialize to a pinned benchmark's configuration; a generic implementation can load the supplied files. Use the effective settings for the advertised benchmark, not arbitrary client defaults. Supporting other schemas or configuration variants is outside the initial fixture contract.

Advertise the interface with OCI label `org.ethereum.pq-benchmark.interface.version="2"` and identify the supported benchmark ID and implementation revision in labels or accompanying documentation. The harness must record the exact image ID/digest, measurement-protocol revision, and fixture release. Existing interface-v1 images remain baseline implementations; publishing this contract does not add preprocessing capabilities to those binaries.

## Timing semantics

Follow the [measurement contract](measurement-v0.2.md). For this suite the input has already completed epoch processing and the slot increment; run only `upgrade_to_pq`.

The reporting categories are explicit:

1. `preprocessing`: work that can complete before the final Heze block.
2. `pre_upgrade`: additional work requiring the final block or epoch results, performed before `upgrade_to_pq()`, excluding ordinary existing processing.
3. Per-run `upgrade_ms`: all work in the upgrade with the declared prepared input.

Follow the [three-category reporting format](results-v0.2.md#three-category-reporting-format), including measured/unmeasured/not-applicable status for categories 1 and 2. Extra work performed while processing the final block belongs in category 2 as well. The fixture directly measures category 3; it cannot establish a zero cost for category 2.

`upgrade_ms` measures the residual upgrade with the declared prepared state. The main comparison uses preparation that can complete before the final Heze block, with ordinary operational caches available. Clients choose their own preparation strategy and report its cost separately, using their own breakdown; cold and deliberately incomplete-cache policies are secondary experiments. State what was prepared, what inputs were used and when they would be available, and how prepared data is reused or refreshed. Final checks, reconciliation, cache misses, and all other work remaining in the upgrade belong in `upgrade_ms`. Loading/decoding, output hashing, and client-specific cache building are separately identified, including any overlap.

The after-epoch input boundary does not excuse additional PQ work that depends on the final block and has been moved into epoch processing or another step before the upgrade. Report that work separately, identifying overlap or an unmeasured cost. Do not add ordinary epoch processing to `upgrade_ms`, replay an epoch on this fixture, or silently classify last-block-dependent work as earlier preparation. The `pre_upgrade` object records this category explicitly; no new command or cache serialization format is required.

One `--runs 10` invocation produces ten upgrade observations under the documented reuse policy. It need not repeat preparation ten times. Distinguish once-per-process, per-run, externally prepared, and incremental costs in the report without imposing one implementation structure. Docker startup is outside the program's primary timer.

## Output JSON

The machine-readable envelope is defined in [runner-result-v2.schema.json](../schemas/runner-result-v2.schema.json). Required top-level fields are:

| Field | Meaning |
| --- | --- |
| `manifest` | Fixture identity and available manifest metadata, including input checksum, spec commit, and expected post-state root; the complete original manifest remains part of the fixture release |
| `cache_policy` | Nonempty client-defined policy identifier; the original baseline spellings remain valid |
| `build` | Implementation revision plus client-specific compiler/runtime/build metadata |
| `results` | Exactly `N` rows in execution order |

Every result row requires:

| Field | Meaning |
| --- | --- |
| `iteration` | Zero-based contiguous index within this process |
| `run_kind` | `first-in-process` for index 0, `repeated-in-process` for later rows |
| `upgrade_ms` | Wall-clock milliseconds for the work remaining at the fork after declared preparation |
| `post_root` | Actual computed post-state root, matching `manifest.expected_post_root` |

For new reports, explicitly include both `preprocessing` (category 1) and `pre_upgrade` (category 2), even when unmeasured or not applicable. Either object can be top-level for shared accounting or row-level for per-run accounting; row-level values override the corresponding top-level value rather than adding to it. Use `status`, `duration_ms`, `scope`, and `notes` as described in the reporting format, and add any client-specific breakdown. Shared preparation need not be duplicated in every row. The legacy optional `preprocessing_ms` row field remains accepted, but does not by itself describe the three categories.

The schema keeps these objects optional to preserve compatibility with older v2 outputs. Schema validity alone does not imply complete three-category accounting: reviewers must check that each row has an applicable category 1 and category 2 report, either directly or inherited from the top level. No fixed cache inventory or internal phase taxonomy is imposed.

Use full `0x`-prefixed 32-byte roots and the manifest's full spec commit/checksums. Optional common timing fields include `decode_ms`, `pre_validation_ms`, `tree_warmup_ms`, `post_root_ms`, `post_invariants_ms`, and `teardown_ms`. `peak_process_rss_bytes` is the runner process's lifetime high-water mark; describe whether preparation occurred in that process. It is neither whole-container memory nor migration-only allocation.

Client-specific cache timings, phase timings, operation counts, and richer build metadata are allowed as additional fields. Name and document them. Omit unsupported optional metrics or emit `null`; do not report an unmeasured cost as zero. The initial Lighthouse `key_and_committee_cache_ms` covers only its benchmark-local caches and is not a mandatory cross-client cache definition.

`build.implementation_revision` is the common source-revision field. `build.bench_revision` is accepted for the initial Lighthouse adapter. Include compiler/runtime version, optimization mode, flags, and thread/GC policy where applicable. The harness records host CPU/RAM, resource limits, image digest, platform, and VM/container environment separately; those are not necessarily observable accurately inside a container.

## Validation and failures

The initial published fixture set supplies an independently verified expected root. A compliant run verifies input identity and computes the actual post-state root for every iteration outside the primary timer. Never substitute the expected root for the computed value.

Exit zero only when all requested iterations succeed, with the complete result document present. Fail nonzero on malformed/unsupported input, checksum mismatch, unsupported benchmark/spec, invalid arguments, or a post-root mismatch. Put diagnostics on stderr; stdout may contain progress messages and is not the result API. Do not leave a new successful-looking result file for a failed invocation. The harness should choose a new output filename for every invocation so an old file cannot be mistaken for the failed run's result.

Exploratory fixtures without a verified expected root are outside this verified interface, even if a client has a separate mode that accepts them.

## Conformance before comparison

Run all released small correctness cases through the image with a read-only input mount and a writable results mount. Check the JSON schema, requested row count, contiguous indices, first/repeated labels, matching manifest identity, and each actual post-root. Also check that an intentionally wrong expected root and corrupt input fail nonzero without producing a new successful result file.

For prepared modes, also check the output after the client's normal preparation/reuse path. Document cache invalidation behavior and additional correctness checks where relevant; the interface does not require a specific preparation algorithm or a new shared fixture history.

For performance comparisons, use a native host architecture and record CPU/memory limits. Emulated execution and Docker Desktop's VM must be identified separately from native Linux results. Images do not need to be published to a registry: a locally built image with recorded source revision and image digest can implement this interface.
