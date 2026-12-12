# PQ fork-transition benchmarks

Shared state fixtures and a common measurement procedure for Ethereum post-quantum consensus fork transitions.

**The experimental v0.3.1 fixture release supplies pre-epoch inputs and pinned A/B/C reference variants for protocol v0.3.0.** Compatible client runners are still pending; existing images retain their old after-epoch boundary.

## What is measured

The benchmark separates:

1. **Work before the last Heze block:** preprocessing and prepared caches, with input-availability assumptions documented.
2. **Work after that block, before the upgrade:** the entire interval from the supplied pre-epoch snapshot through final Heze epoch processing, the slot increment and cache maintenance. **Includes ordinary epoch processing; no baseline subtraction.**
3. **`upgrade_to_pq()` work:** the residual upgrade using that state and maintained caches.

The snapshot is after the final slot's `process_slot`, immediately before `process_epoch`. The final block has already been processed; work before that snapshot is outside the measured category-2 segment and must be disclosed if relevant. Runners execute one Heze epoch transition, increment the slot once and apply the upgrade once. No post-fork block is required.

The initial proposal is Potuz's PQ-Orbit registration/consolidation draft. We want both total transition costs and the effect of consolidation. The primary [A/B/C comparison](docs/consolidation-experiments.md#primary-abc-comparison-matrix) runs the full upgrade with pending consolidations (A), the same full upgrade with consolidations already applied (B), and a complete key-only baseline on the same logical input as B (C). B/C isolates code differences; A/B measures workload effects; A/C combines both. A checkpoint-based stage diagnostic remains secondary. Neither the matrix nor synthetic inputs claim to reproduce a complete alternative Heze deployment.

## Start here

- Read the [v0.3.1 fixture release](docs/RELEASE-v0.3.1.md) and [new benchmark definition](benchmarks/pq-orbit-pr5989-b9bcbcc-pre-epoch/README.md).
- Follow the [measurement procedure](docs/measurement.md), [reporting format](docs/results.md) and [container interface v3](docs/container-interface.md).
- Download [verified fixtures](docs/fixtures.md) and select the matching full/key-only oracle before running.

Clients choose their own preparation algorithms, cache contents, state representation and internal breakdowns. The contract fixes observable state boundaries and accounting, not implementation structure.

## Versions and availability

| Suite | Input boundary | Availability |
| --- | --- | --- |
| [Pre-epoch, protocol v0.3.0](benchmarks/pq-orbit-pr5989-b9bcbcc-pre-epoch/README.md) | Before final Heze epoch processing | Nine large inputs, 15 small cases and A/B/C oracles in [v0.3.1](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/tag/v0.3.1); [Lighthouse v0.3.1 image](clients/lighthouse/DOCKER.md) |
| [Original upgrade suite](benchmarks/pq-orbit-pr5989-b9bcbcc/README.md) | After epoch processing and slot increment | Six large fixtures and 11 small cases in [v0.1.0](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/tag/v0.1.0); protocols v0.1/v0.2 |

The [Lighthouse v0.3.1 image](clients/lighthouse/DOCKER.md) implements interface v3 with `full` and `key-only` variants. The [Lighthouse v0.2.0 image](clients/lighthouse/DOCKER-v0.2.0.md) implements the old after-epoch boundary, not interface v3. Use [archived instructions](docs/fixtures-v0.1.md) for those fixtures and [v0.2 reporting](docs/results-v0.2.md) for their results. Existing images, archives and expected roots are unchanged.

The proposal pin remains [`b9bcbcc1829e2e674492847542f7e61049f62678`](https://github.com/potuz/consensus-specs/tree/b9bcbcc1829e2e674492847542f7e61049f62678). It is a draft, not an adopted Ethereum fork. Later benchmark releases can target other drafts and configurations.

## Repository layout and contributions

- `benchmarks/`: version-specific definitions and fixture metadata.
- `docs/`: timing, reporting, fixture and container contracts, with archived versions.
- `schemas/`: versioned result envelopes.
- `clients/`: client adapters and instructions; check their supported boundary.
- `tools/`: generation/reference and identity-checking utilities for both fixture formats.
- Release assets: immutable compressed SSZ fixtures, published only after independent verification.

Report exact source/image/fixture identities, configuration, hardware, preparation assumptions and raw measurements. Verify output roots before interpreting timings. Changes to boundaries, required protocol, fixtures or spec pins require a new version; see [versioning](docs/versioning.md). Contract-only prereleases explicitly identify missing fixtures and implementations.
