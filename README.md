# PQ fork-transition benchmarks

Shared state fixtures and a common measurement procedure for Ethereum post-quantum consensus fork transitions.

The first benchmark measures `upgrade_to_pq` in Potuz's PQ-Orbit registration/consolidation draft. It asks how much work the fork transition requires with a mainnet-sized validator registry, and how registration and consolidation patterns affect that work. Clients can use the same prepared SSZ states without implementing the fixture-generation pipeline themselves.

This repository can host later revisions and other PQ transition proposals. Each benchmark release pins its own specification, configuration, input fixtures, and expected outputs. The repository name does not imply that the initial draft is final or adopted.

## Start here

1. Choose a **versioned release** and read its benchmark definition. Do not mix fixtures, configuration, or expected roots from different releases.
2. Download its compressed fixtures and checksum file from [Releases](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases).
3. Run the small correctness cases before the mainnet-sized scenarios.
4. Follow the [measurement procedure](docs/measurement.md), then share raw results with the [required metadata](docs/results.md).

For compatible container runners across clients, implement the [container interface v1](docs/container-interface.md): common arguments, read-only fixture/writable results mounts, a versioned JSON envelope, and explicit failure behavior. Client internals and additional diagnostic metrics can differ.

A [Lighthouse Docker runner](clients/lighthouse/DOCKER.md) implements that interface. Its native Linux ARM64 build passed the correctness suite and a full mainnet-sized fixture; AMD64 has not been runtime-tested here. The adapter uses the existing v0.1.0 fixture release unchanged.

**Initial experimental release:** [v0.1.0](https://github.com/ethDreamer/pq-fork-transition-benchmarks/releases/tag/v0.1.0) includes six independently verified mainnet-sized fixtures, 11 small correctness cases, and a reproducible Lighthouse integration patch. Start with the [download instructions](docs/fixtures.md). The full archive set is approximately 838 MiB; individual large scenarios are 131–180 MiB compressed.

## Benchmarks

| Benchmark | Specification | Status |
| --- | --- | --- |
| [PQ-Orbit upgrade, PR #5989](benchmarks/pq-orbit-pr5989-b9bcbcc/README.md) | [`b9bcbcc1829e2e674492847542f7e61049f62678`](https://github.com/potuz/consensus-specs/tree/b9bcbcc1829e2e674492847542f7e61049f62678) | v0.1.0, experimental; fixtures independently verified |

The spec pin is a draft commit, not an official Ethereum specification release.

## What is measured

The initial suite starts with a prepared **Heze `BeaconState` after epoch processing and the slot increment, immediately before `upgrade_to_pq`**. The primary timer covers the complete upgrade, including migration-specific indexes, key derivation, consolidation, validator conversion, and committee/proposer initialization.

Loading and decoding the input, hashing the output, and building client-specific caches are reported separately. There is no post-fork block or additional epoch processing. These measurements describe upgrade cost; they do not establish full slot-boundary latency or production client readiness.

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
