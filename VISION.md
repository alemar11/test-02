# Vision

<!-- vision: author-approved 2026-12-03 -->

`test-02` exists so that AI agent skills and plugins can be exercised and evaluated against a real repository.
It serves the people who build those skills and plugins, and the agents that run them.
It owns exactly one thing: the Python client and CLI that consume the `test-01` API, as the consumer side of a cross-repository contract.
Its features are designed, tested, and implemented by skill runs, and the repository's purpose is to serve as an eval.

## A test target, not a product

The client has no users, no release, and no roadmap.
A feature is worth building when it gives a skill something realistic to do: a command to add, a response to validate, a contract change to follow, a bug to fix.
A change made only to test a workflow is welcome, such as a coordination probe, a smoke document, or a temporary pull request.
Experiments that are not meant to land are closed, not merged, and their pull request says so.

## Interoperable with `test-01`

The client on `main` works against the provider on `test-01` `main`.
A provider change and its consumer change land so that neither `main` breaks the other.
Compatibility is subset-based: additive provider fields and capabilities are accepted, and required semantics are validated.
The provider is contract evidence, pinned by commit, and never Git ancestry for this repository.

## Fail closed, print deterministically

Malformed input is rejected before any request.
Transport, HTTP, JSON, and shape failures each raise a distinct `ApiError`, and the CLI prints one `error: ...` line and exits `1`.
Successful output is sorted-key JSON, so the same provider state prints the same bytes.
The client consumes provider-owned aggregates and never recounts them.
The standard library is preferred unless a task needs a dependency.

## Proven by default

A change states how it was verified, on the real surface, including a live run against `test-01` when it touches the contract.
The unit tests run without the network and cover full, empty, additive, malformed, and inconsistent responses.

## Scope

`test-02` is not a product, an SDK for production use, or a place for real data or personal material.
It has no UI, no database, and no write operation against the provider.

A change aligns when it gives a skill or plugin a realistic task, keeps the client working against `test-01` `main`, and proves its claim with a check that fails without it.
A change should be resisted when it breaks the contract with `test-01` `main`, relaxes validation without a provider change behind it, or adds a second way to do something the client already does.
