# Versioning and reproducibility

This repository is intended to outlive its first PQ-Orbit draft. A repository release identifies a reproducible benchmark bundle, not an Ethereum protocol release.

## Identity

Every result must identify:

- The repository release tag and benchmark ID.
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
