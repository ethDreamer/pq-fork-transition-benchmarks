# v0.1.0: experimental PQ-Orbit fork-transition fixtures

This first release pins Potuz's draft PR #5989 at `b9bcbcc1829e2e674492847542f7e61049f62678`. It provides a shared input boundary and measurement contract for comparing client implementations of `upgrade_to_pq`.

## Included

- Six independently verified mainnet-sized fixtures: all-self registration, distributed consolidation, high fan-in, and low-balance survivors with original selection inputs plus two deterministic seed variants.
- Eleven small correctness cases with expected output SSZ, verified byte-for-byte against the literal Python specification.
- Effective configuration/presets and provenance manifests for every fixture.
- Independent reference evidence, archive checksums, and a machine-readable fixture catalog.
- A complete Lighthouse integration patch against upstream `b1a5f6cb5065a48bfeb9d1da918fa641877ef110`, plus build/run and cross-client measurement instructions.

Download individual scenarios or the entire set (approximately 838 MiB compressed). Start with the approximately 107 KiB correctness archive. See the [download instructions](https://github.com/ethDreamer/pq-fork-transition-benchmarks/blob/v0.1.0/docs/fixtures.md).

## Boundary and validation

The input uses the **exact pinned Heze SSZ schema**, after epoch processing and slot increment, immediately before the PQ upgrade. Do not process another epoch or slot. The primary timer includes all migration-specific preprocessing and the complete upgrade. Decoding, output hashing, and client cache construction are reported separately.

The generated Python spec independently decoded every large fixture and matched its pre-state root, then computed the expected post-state root with the fixture's effective configuration. Rust matched all six expected roots. The large Python reference uses indexed lookups, cached immutable inputs, and an equivalent single-index shuffle projection; these substitutions were checked against the literal small cases and direct permutation comparisons.

The Lighthouse integration passed its unit tests, `cargo check`, and application of the patch to a clean index at the pinned upstream base. Performance results remain dependent on machine, client implementation, ownership, cache, and measurement policy; this release does not assert a cross-client performance ranking.

## Scope

These are synthetic, mainnet-derived benchmark inputs. Their SSZ schema is portable; their synthetic preparation and historical roots are not a replay-verified future chain history. Structural PQ key bytes are not operational signing keys.

This is an experimental benchmark of a draft proposal, not an adopted protocol release or a production client fork. It excludes post-fork blocks, networking, signing, and complete client readiness. Future releases can target revised specifications without changing these archived fixtures.
