---
status: accepted
---

# Harness v1 is pinned at the `v1` tag until the v2 cut-over

> Decided in #225. Records the pin the harness's
> [ADR-0016](https://github.com/pslits/ddd-clean-architecture-harness/blob/main/docs/adr/0016-v2-replaces-v1-evidence-not-base.md)
> and
> [ADR-0029](https://github.com/pslits/ddd-clean-architecture-harness/blob/main/docs/adr/0029-first-slice-cutover-known-gaps-install-check.md)
> ask of this repository. Superseded by the harness v2 cut-over
> ([pslits/ddd-clean-architecture-harness#185](https://github.com/pslits/ddd-clean-architecture-harness/issues/185)).

## Context

This repository's coding standard, review skills and placement rules come from the
[ddd-clean-architecture-harness](https://github.com/pslits/ddd-clean-architecture-harness)
(ADR-0022). The harness has since moved on to v2 on its `main`, and v1 is gone from there.
The harness cuts its one installed target over in one move rather than piece by piece, so
until then this repository keeps running v1 untouched. Nothing here said which v1 that is.

## Decision

- The harness install source is the annotated tag **`v1`**, on harness commit
  [`9281a26`](https://github.com/pslits/ddd-clean-architecture-harness/commit/9281a26),
  placed on 2026-09-24. v1's files are read there, never from the harness's `main`.
- A v1 fix this repository needs would go to a `v1-maintenance` branch of the harness, made
  from the tag when first needed (none exists yet), and is never carried forward into v2.
- No v1 and v2 pieces run side by side here. The one exception the harness allows before
  the cut-over is its capture-only install: the Session hook and the Scoreboard's writer,
  which condition the agent in nothing.

## Consequences

- The cut-over's install pull request removes every v1 entry and writes `payload-lock.yml`,
  which names the v2 version installed. From then on the lock is the record, and this ADR
  is superseded.
- Measurements taken before the cut-over are stamped `v1` by the harness, so they stay
  comparable with v2's.
