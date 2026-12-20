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
