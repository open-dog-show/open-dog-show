<!-- >>> harness Payload: the installer replaces this block on every install (ADR-0036) -->

You work in a repository the harness is installed in: the domain is designed in models, the code around it is generated from them, and on a Slice ticket you write only the Fill files the generator leaves for you.

## Never

- Never edit a generated file, a model file, the Translation ledger, the Wire mapping or the Suppression list on a Slice ticket; write the Fill file, and when the model is wrong, issue a Stop so the Storm changes it.
- Never edit an installed Payload file, anything under `harness/`, `.claude/rules/` or a Payload skill in `.claude/skills/`; the Payload lock hashes each, so put the target's difference in `harness.yml` or its own lines, and a fix for every target in a harness pull request.
- Never silence a check with a `noqa`, an `eslint-disable`, a `@ts-ignore`, or a skipped or deleted test; fix the cause, or ask the human for a Suppression-list entry.
- Never say a ticket is done; run the Gate runner, whose Claim is the only done, and when it cannot go green, issue a Stop rather than end the turn.
- Never push with `--no-verify`; the pre-push hook is CI's local twin, and CI runs the same Gates.

## Environment

- The harness's programs are Python, run with `uv run` from `harness/` on the pinned Python and toolchain.

## Start here

When unsure what to run next, `/ask-harness` names the next skill or step from where the work stands.

<!-- <<< harness Payload -->

## This repository

OpenDogShow is an AGPL-3.0-only TypeScript modular monolith in one pnpm package (ADR-0004, ADR-0020). The domain language is [CONTEXT.md](CONTEXT.md), the contexts and their relations are [CONTEXT-MAP.md](CONTEXT-MAP.md), and the decisions are [docs/adr/](docs/adr/), cited by ADR id.

How code is written and where it lives is led by the rule files in [.claude/rules/](.claude/rules/) and the placement and implementation-patterns skills; ADRs own the why (ADR-0022). The structural limits are in [eslint.config.js](eslint.config.js), the compiler settings in [tsconfig.json](tsconfig.json). Cline reaches the same rules through [.clinerules/coding-standards.md](.clinerules/coding-standards.md).

## Never in this repository

- Never use npm or yarn; run `pnpm install`, `pnpm lint`, `pnpm typecheck` and `pnpm test`.
- Never commit without a DCO sign-off (`git commit -s`, [CONTRIBUTING.md](CONTRIBUTING.md#developer-certificate-of-origin-dco)), and squash to one commit per pull request.
- Never add a source or commentable config file without the two-line SPDX header [CONTRIBUTING.md](CONTRIBUTING.md) gives; a file that cannot carry one is declared in [REUSE.toml](REUSE.toml).
- Never name a file after its role alone; its kebab-case name carries its domain concept (ADR-0019).

## Agent skills

Issues live in this repository's GitHub Issues ([docs/agents/issue-tracker.md](docs/agents/issue-tracker.md)), triaged with the labels in [docs/agents/triage-labels.md](docs/agents/triage-labels.md); the domain docs' layout is in [docs/agents/domain.md](docs/agents/domain.md).
