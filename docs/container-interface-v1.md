# Client-neutral container interface, version 1

This contract lets a common harness run different clients against the same released fixture. An implementation may use its own language, state representation, and internal benchmark framework. A thin adapter can expose the interface below.

The container interface version, benchmark/spec version, and client revision are separate identities. Interface v1 initially targets the released `pq-orbit-pr5989-b9bcbcc` fixtures. A later image may support additional benchmark versions, but must identify them explicitly.

## Inputs and invocation

An image must accept this command after its default entrypoint:

```text
run --fixture /fixtures --runs N --cache-policy cold --output /results/result.json
```

| Argument | Contract |
| --- | --- |
| `--fixture PATH` | Directory containing the released `state.ssz`, `manifest.json`, `config.yaml`, and `presets/` |
| `--runs N` | Positive number of sequential measured upgrades; freshly decode the original input for each iteration |
| `--cache-policy cold` | Required baseline: uniquely owned freshly decoded input; no explicit pre-state tree-hash warmup or migration-specific precomputation |
| `--cache-policy tree-warm` | Optional: explicitly hash the pre-state outside the upgrade timer and report its cost; reject if unsupported |
| `--output PATH` | JSON result file written after all requested iterations pass validation |

The harness mounts `/fixtures` read-only and `/results` writable. The runner must work without runtime network access, accept a numeric UID/GID supplied by Docker, and need no writes outside its result mount for this invocation. Additional client-specific options are allowed but must not silently change the baseline. Unsupported policies must fail rather than fall back to a different policy.

The harness verifies the archive against the selected release's checksums and selects a compatible image. Images may specialize to a pinned benchmark's configuration; a generic implementation can load the supplied files. Use the effective settings for the advertised benchmark, not arbitrary client defaults. Supporting other schemas or configuration variants is outside the initial fixture contract.

Advertise the interface with OCI label `org.ethereum.pq-benchmark.interface.version="1"` and identify the supported benchmark ID and implementation revision in labels or accompanying documentation. The harness must record the exact image ID/digest as well as the repository/fixture release.

## Timing semantics

Follow the [original v0.1.0 measurement contract](https://github.com/ethDreamer/pq-fork-transition-benchmarks/blob/v0.1.0/docs/measurement.md). For this suite the input has already completed epoch processing and the slot increment; run only `upgrade_to_pq`.

All migration-specific preprocessing belongs inside `upgrade_ms`: legacy-key derivation, lookup/index construction, consolidation decisions and writes, validator migration, and committee/proposer initialization. Loading/decoding, output hashing, and client-specific cache building are separately reported. Deferred mandatory work and ownership/copying behavior must be disclosed.

One `--runs 10` invocation produces ten fresh-decode upgrades in the same process. Ten separate invocations with `--runs 1` produce ten fresh-process observations. Preserve the distinction; Docker startup is outside the program's primary timer.

## Output JSON

The machine-readable envelope is defined in [runner-result-v1.schema.json](../schemas/runner-result-v1.schema.json). Required top-level fields are:

| Field | Meaning |
| --- | --- |
| `manifest` | Fixture identity and available manifest metadata, including input checksum, spec commit, and expected post-state root; the complete original manifest remains part of the fixture release |
| `cache_policy` | Requested policy, using `cold` or `tree-warm`; the initial Lighthouse adapter's `Cold`/`TreeWarm` spellings are also accepted |
| `build` | Implementation revision plus client-specific compiler/runtime/build metadata |
| `results` | Exactly `N` rows in execution order |

Every result row requires:

| Field | Meaning |
| --- | --- |
| `iteration` | Zero-based contiguous index within this process |
| `run_kind` | `first-in-process` for index 0, `repeated-in-process` for later rows |
| `upgrade_ms` | Complete upgrade wall-clock duration in milliseconds |
| `post_root` | Actual computed post-state root, matching `manifest.expected_post_root` |

Use full `0x`-prefixed 32-byte roots and the manifest's full spec commit/checksums. Optional common timing fields include `decode_ms`, `pre_validation_ms`, `tree_warmup_ms`, `post_root_ms`, `post_invariants_ms`, and `teardown_ms`. `peak_process_rss_bytes` is the runner process's lifetime high-water mark, including preparation and post-processing; it is neither whole-container memory nor migration-only allocation.

Client-specific cache timings, phase timings, operation counts, and richer build metadata are allowed as additional fields. Name and document them. Omit unsupported optional metrics or emit `null`; do not report an unmeasured cost as zero. The initial Lighthouse `key_and_committee_cache_ms` covers only its benchmark-local caches and is not a mandatory cross-client cache definition.

`build.implementation_revision` is the common source-revision field. `build.bench_revision` is accepted for the initial Lighthouse adapter. Include compiler/runtime version, optimization mode, flags, and thread/GC policy where applicable. The harness records host CPU/RAM, resource limits, image digest, platform, and VM/container environment separately; those are not necessarily observable accurately inside a container.

## Validation and failures

The initial published fixture set supplies an independently verified expected root. A compliant run verifies input identity and computes the actual post-state root for every iteration outside the primary timer. Never substitute the expected root for the computed value.

Exit zero only when all requested iterations succeed, with the complete result document present. Fail nonzero on malformed/unsupported input, checksum mismatch, unsupported benchmark/spec, invalid arguments, or a post-root mismatch. Put diagnostics on stderr; stdout may contain progress messages and is not the result API. Do not leave a new successful-looking result file for a failed invocation. The harness should choose a new output filename for every invocation so an old file cannot be mistaken for the failed run's result.

Exploratory fixtures without a verified expected root are outside this verified interface, even if a client has a separate mode that accepts them.

## Conformance before comparison

Run all released small correctness cases through the image with a read-only input mount and a writable results mount. Check the JSON schema, requested row count, contiguous indices, first/repeated labels, matching manifest identity, and each actual post-root. Also check that an intentionally wrong expected root and corrupt input fail nonzero without producing a new successful result file.

For performance comparisons, use a native host architecture and record CPU/memory limits. Emulated execution and Docker Desktop's VM must be identified separately from native Linux results. Images do not need to be published to a registry: a locally built image with recorded source revision and image digest can implement this interface.
