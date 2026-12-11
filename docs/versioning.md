# Versioning and reproducibility

This repository is intended to outlive its first PQ-Orbit draft. A repository release identifies a reproducible benchmark bundle, not an Ethereum protocol release.

## Identity

Every result must identify:

- The repository release tag and benchmark ID.
- The measurement-protocol revision and fixture release separately, when a newer protocol reuses existing fixtures.
- The full specification commit and configuration/preset bundle.
- The scenario and seed variant, if any.
- The uncompressed input's SHA-256 and pre-state root.
- The expected and observed post-state roots.
- The client implementation commit and measurement policy.

A fixture's checksum is its final identity. Scenario names alone are insufficient.

## Changes

Publish a new tagged release when changing fixture bytes, expected outputs, configuration, specification, timing boundaries, or the required measurement protocol. Never silently replace an existing released archive. If a released artifact is incorrect, document the error, mark that release superseded, and publish a corrected version.

Retain old benchmark definitions and releases so previous results remain interpretable. A later spec may need a different input schema or transition boundary; its benchmark definition must say so explicitly. Do not assume that an old fixture can be decoded or upgraded by a newer spec.

Documentation clarifications may land on `main`, but reproducible results should link to the documentation at their release tag. Before 1.0, minor releases may change the experimental benchmark contract; no compatibility is implied by the version number alone.

## Release contents

A release contains the benchmark definition, complete configuration, fixture manifests, a checksum list for its compressed archives, verification evidence, and implementation instructions. Every stable mainnet-sized fixture must have an independently computed expected post-state root. Unverified experiments must be labeled separately and must not be presented as verified fixtures.

The small reference suite checks correctness and is distributed alongside performance fixtures. State archives live in release assets rather than Git history.

## Client adapters and container interfaces

A later client-adapter revision can target an existing immutable fixture release. Record both identities: the fixture release/checksum and the adapter's repository commit or image digest. Adding an optional container adapter does not change existing fixture bytes or expected outputs. The container interface has its own version; an adapter must identify the benchmark/spec versions it supports. Do not infer fixture compatibility from the image tag alone.

## Contract-only prereleases

A contract-only prerelease may publish a new boundary and result format before fixture generation or client implementation. It must be labeled prerelease and explicitly state that fixtures/images are unavailable. Do not imply old artifacts support it, invent checksums/roots, or overwrite released assets. A subsequent fixture-bearing release must independently verify the new inputs and intermediate/final roots. Pin the contract commit separately from later fixture and adapter releases.

Protocol v0.3.0 changes category 2 to full epoch/pre-upgrade work and uses container interface v3 with manifest format v2. It is incompatible with the after-epoch meaning of v0.2; retain historical documents and schema versions.

Fixture release v0.3.1 implements the pre-epoch protocol without changing its v0.3.0 timing contract. It adds pinned full/key-only reference variants, matched B/C input identities and distinct variant output oracles. These identities are separate from client adapter/image versions. Existing v0.1.0 archives, v0.2.0 images and the v0.3.0 contract tag remain unchanged.
