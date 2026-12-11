# PQ fork-transition benchmarks

Shared state fixtures and a common measurement procedure for Ethereum post-quantum consensus fork transitions.

The first benchmark measures `upgrade_to_pq` in Potuz's PQ-Orbit registration/consolidation draft. Its primary question is how much additional fork-transition work, beyond ordinary epoch processing, cannot be completed before the final Heze block, and how registration and consolidation patterns affect that work. Clients can use the same prepared SSZ states without implementing the fixture-generation pipeline themselves.

This repository can host later revisions and other PQ transition proposals. Each benchmark release pins its own specification, configuration, input fixtures, and expected outputs. The repository name does not imply that the initial draft is final or adopted.

## Start here

1. Choose a **versioned release** and read its benchmark definition. Do not mix fixtures, configuration, or expected roots from different releases.
2. Download its compressed fixtures and checksum file from [Releases](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases).
3. Run the small correctness cases before the mainnet-sized scenarios.
4. Follow the [measurement procedure](docs/measurement.md), then share raw results with the [required metadata](docs/results.md).

The [v0.2.0 measurement protocol](docs/measurement.md) permits client-defined preprocessing and caching. Report preparation costs and assumptions separately from work remaining at the fork, with whatever internal breakdown is useful. No particular cache inventory, state ownership model, or preparation algorithm is prescribed. It reuses the v0.1.0 fixtures unchanged; see the [contract update](docs/RELEASE-v0.2.0.md).

For compatible preparation-aware runners, implement [container interface v2](docs/container-interface.md). It retains common arguments and a result envelope while allowing client-defined policies and preparation metadata. The [Lighthouse v0.2.0 adapter](clients/lighthouse/DOCKER.md) supports complete key preparation with explicit three-category accounting; its final-block/epoch PQ maintenance remains unmeasured. The original v0.1.0 image remains an interface-v1 baseline. Client-specific commands and cache choices do not define the shared measurement requirements.

**Initial experimental release:** [v0.1.0](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/tag/v0.1.0) includes six independently verified mainnet-sized fixtures, 11 small correctness cases, and a reproducible Lighthouse integration patch. Start with the [download instructions](docs/fixtures.md). The full archive set is approximately 838 MiB; individual large scenarios are 131–180 MiB compressed.

## Benchmarks

| Benchmark | Specification | Status |
| --- | --- | --- |
| [PQ-Orbit upgrade, PR #5989](benchmarks/pq-orbit-pr5989-b9bcbcc/README.md) | [`b9bcbcc1829e2e674492847542f7e61049f62678`](https://github.com/potuz/consensus-specs/tree/b9bcbcc1829e2e674492847542f7e61049f62678) | v0.1.0, experimental; fixtures independently verified |

The spec pin is a draft commit, not an official Ethereum specification release.

## What is measured

Reports explicitly separate [three categories](docs/results.md#three-category-reporting-format): **(1)** `preprocessing` before the final Heze block, **(2)** additional `pre_upgrade` work after that block becomes available and before the upgrade, excluding ordinary existing processing, and **(3)** per-run `upgrade_ms` for work in `upgrade_to_pq()`. Categories 1 and 2 state whether their costs are measured, unmeasured, or not applicable; clients choose their own internal breakdown.

The initial suite starts with a prepared **Heze `BeaconState` after epoch processing and the slot increment, immediately before `upgrade_to_pq`**. The main comparison uses prepared execution: bulk work that can finish before the final Heze block is prepared, and ordinary operational caches are available as they would be in a running client. The upgrade timer covers the residual transition, including final-input-dependent checks and updates. Report earlier preparation separately using a client-defined breakdown. Cold runs and deliberately incomplete caches are optional secondary experiments, not the main comparison. Explain any precomputable work still left in the measured path rather than presenting it as an unavoidable fork cost.

Any additional PQ work dependent on the final block that an implementation moves into epoch processing must also be reported; the after-epoch fixture must not hide it. Keep that cost separate from ordinary epoch processing and from `upgrade_ms`, identifying overlap or an unmeasured cost. Loading and decoding the input, hashing the output, and building client-specific caches are reported separately. There is no post-fork block or additional epoch processing. These measurements describe upgrade cost; they do not establish full slot-boundary latency or production client readiness.

Inputs use the pinned spec's SSZ schema and carry provenance, checksums, configuration, and independently verified expected output roots when available. The mainnet-sized fixtures are synthetic states derived from a finalized mainnet snapshot; they are not replay-verified future chain histories.

## Repository layout

- `benchmarks/`: version-specific definitions and small fixture metadata.
- `docs/`: the common timing, reporting, and versioning conventions.
- `clients/`: implementation-specific adapters or integration instructions.
- `tools/`: fixture verification and supporting utilities.
- **Release assets**: compressed SSZ fixtures and checksums. Large states are not stored in Git history.

## Contributing

Client implementations and results are welcome. Identify the benchmark release, fixture checksum, exact client commit, build settings, hardware, ownership/cache policy, and all measured repetitions. Verify the post-state root before submitting timings.

Changes to a spec, fixture, configuration, seed, or timing boundary require a new benchmark release. See [versioning](docs/versioning.md). Suggestions and implementation questions can be opened as issues.
