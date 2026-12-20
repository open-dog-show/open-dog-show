---
name: placement
description: Places code in a bounded context's canonical layout, the one the harness's generator emits into. Use when creating a file, folder, adapter or test in a target repo, when a ticket asks where code belongs, or before adding anything under a context's domain or application layer.
license: MIT
---

# Placement

You do not design the layout: the generator emits it, and this skill tells you where to read it and where the code you write by hand may go. Never copy a tree from memory or from this file. Read the one that was emitted.

## Where the layout is written down

Your context's Region manifest, `region-manifest.yml` at the context's home, is the list for your context: every file the generator wrote, and every Filled region with its home and its Fill file's path. Read it first.

The reference model shows every construct once, in a context the harness owns: its tree under `harness/payload/reference-model/src/` and `harness/payload/reference-model/tests/`, and `harness/payload/reference-model/README.md`, which says which of its files are generated and which are written by hand. When your context has no example of a construct yet, its place is the place the reference model gives it.

The decision behind the layout is [ADR-0058's layout](https://github.com/pslits/ddd-clean-architecture-harness/blob/main/docs/adr/0058-typescript-emitter-renders-building-blocks-as-plain-data-and-functions.md#decision) and its [amendment for the later constructs](https://github.com/pslits/ddd-clean-architecture-harness/blob/main/docs/adr/0058-typescript-emitter-renders-building-blocks-as-plain-data-and-functions.md#amendment-where-131-placed-its-constructs). The split between generated and hand-written files is [ADR-0033's](https://github.com/pslits/ddd-clean-architecture-harness/blob/main/docs/adr/0033-fill-files-generated-shell-committed-regenerate-and-compare.md). Read them for the why; read the manifest and the reference model for the where.

## Procedure

1. **Find the context's home.** One bounded context in the repo means a layer-first tree, and the home is the repo root. Two or more mean a context-first tree, and each context's home is its own folder, `src/<context>/`. The home holds the context's `CONTEXT.md`, its `context-model/`, its Code model and its Region manifest.
2. **No Region manifest at the home means a Legacy context.** Nothing there is generated. Place new code in the four layer folders the reference model's tree shows, follow the target's documented layout where it has one, and propose a restructure rather than starting one.
3. **A file the manifest lists as generated is never yours to create or edit.** That covers the rule files under `.claude/rules/` too. A change it needs is a change to the model and a regeneration, made in a Translation, never in an implement diff: the read-only Gate rejects the diff.
4. **In a stormed context's domain and application layers, write Fill files only.** Each Fill already exists, as the generator's scaffold, at the path the manifest gives its region; you replace its body. Its suffix names its home: `decide` beside the aggregate's module that calls it, `validate` beside the context's value types, `service` beside its domain service's module, and `project` for a projection that is not wholly declared. Never add a helper file beside a Fill: any other file added there is a hit, so a helper the Fill needs stays inside the Fill.
5. **Hand-written code outside those two layers goes where the reference model puts its own.** A real adapter sits in its technology's folder beside the in-memory fakes, as `harness/payload/reference-model/src/infrastructure/persistence/sqlite/` does. The composition root, the one place a framework is named, is `harness/payload/reference-model/src/infrastructure/di/composition-root.ts` in the reference model, and the same file at your context's home. A real adapter to an external system sits under `infrastructure/external/<system>/`; the generated recording fake stands in for it in the tests.
6. **A test mirrors the file it tests.** The tests folder mirrors the source folder, file for file, with what the generated tests share in its support folder. A real adapter's half of its repository's Contract test sits beside the adapter's path, named so that the unit suite leaves it to the integration suite, as in `harness/payload/reference-model/tests/infrastructure/persistence/sqlite/`.
7. **The Wire mapping is written in the Translation pull request alone.** The controllers and the wire declaration are generated from it, so an implement diff touches none of the three.

## Where a rule's check goes

The Translation has already chosen each Rule's home, and the trust ledger records it. You fill that home and add no second one:

- **A check on the command's own input** is the Input gate's, generated from the value types' declared constraints, before the aggregate is loaded. Who may issue the command, and whether a referenced aggregate exists, are checked by the generated handler too.
- **A check one value must pass on its own, beyond its declared constraint,** goes in that value type's `validate` Fill, so no invalid value exists anywhere in the domain.
- **A check that needs the aggregate's current state** goes in the command's `decide` Fill, which returns the Rule's declared rejection before any event.

## Never

- Never revive v1's per-aggregate value-objects, entities or events folders, or its shared base classes. Value types are context-wide, events stay in their aggregate's module, and nothing is a class.
- Never put a domain type in an adapter's signature across a context's boundary, or import another context's domain code: translate its published contract at the edge.
- Never move or rename a generated file to suit a preference. The generator writes it back where it was, and the regenerate-and-compare Gate fails the run.
