---
name: implementation-patterns
description: Write-time patterns for the six cross-cutting concerns, errors, boundary data, validation, absence, transactions and logging, in the code the generator leaves to a hand. Use when filling a Fill file, or writing a real adapter or the composition root, that returns a rejection or throws, maps data across a layer or context boundary, validates a value, models absence, saves an aggregate, or logs.
license: MIT
---

# Implementation patterns

In a stormed context most of each concern is already decided by generated code: the Input gate, the handler, the crash wrapper, the repository port and the types a Fill must satisfy. What is left to a hand is the body of a Fill file and the hand-written residue, the real adapters and the composition root. Write both to the generated types, and never work around one.

The rules these patterns serve are the rule files under `.claude/rules/`, each loaded for the layer it scopes and each line naming its row. The worked examples are the reference model's own hand-written files under `harness/payload/reference-model/src/`. Where to put a file is the `placement` skill's question, not this one's.

## Errors

A rule the command breaks is a rejection, returned, never thrown. A `decide` Fill returns the decision type from `harness/payload/reference-model/src/domain/shared/decision.ts`, events or one rejection, and only a rejection its command's Rules declare: the generated handler treats any other as a crash. An exception that escapes a Fill is a crash by definition: the generated guard in `harness/payload/reference-model/src/domain/shared/crash.ts` logs it once and rethrows it, so throw only for what can never happen when the model and the Fill are right, with a message naming what failed and the input. Never catch an exception inside a Fill to hide it, and never throw the region-unfilled error yourself: it belongs to the scaffold. In a real adapter, a save that lost a race returns the conflict the repository port declares; any other failure propagates.

## Boundary data

Everything a Fill receives and returns is plain data: primitives, branded primitives, and readonly records, arrays and unions of them. Never add a class, a method or a function-valued field to an event, a rejection or a state. Build a value type through its generated constructor; inside a Fill, where the inputs are already valid, unwrap the result with the generated `valid`, as `harness/payload/reference-model/src/domain/service/quote-price.service.ts` does. Compare two values with attributes by their generated equality function, never by reference. A real adapter maps the store's or the wire's form to the generated state type and back, and crosses a context's boundary with records of primitives only.

## Validation

Shape checks on the command's input are the Input gate's, generated from the declared constraints: never repeat one in a Fill. A value-level check beyond the declaration is a `validate` Fill that returns the violation as text, or nothing for a valid value, as `harness/payload/reference-model/src/domain/model/name.validate.ts` does. A check that needs the aggregate's state is a `decide` Fill's, before it records any event, returning the Rule's declared rejection, as `harness/payload/reference-model/src/domain/model/room/change-capacity.decide.ts` does.

## Absence

Absence is `undefined` where the generated type allows it, an optional field, or an empty array; never `null`. A repository's load answers a missing aggregate with `undefined`, and the generated handler turns it into the not-found outcome before the Fill runs, so a `decide` Fill never sees a missing aggregate.

## Transactions

The generated handler owns the business transaction: one load, one decision, one save at the version it loaded. A Fill never saves, never calls a port and keeps no state between calls; a domain service it needs arrives as an argument. A real repository adapter makes the save atomic: it writes the state under the expected version and appends the events in the same transaction, or writes nothing and reports the conflict, as `harness/payload/reference-model/src/infrastructure/persistence/sqlite/sqlite-room-repository.ts` does. Its half of the generated Contract test proves it.

## Logging

A Fill does not log: logging is a side effect, and the crash's one log line is generated. A real adapter or the composition root may log at the edge, through the target's own logger, wired in the composition root; never pass a logger into a Fill.

## Where the target decides

In the hand-written residue, the target's documented standards win where they speak: its `CONTEXT.md`, its ADRs under `docs/adr/` and its own instruction files. A stray pattern in existing code is not a standard. In a Fill, the generated types win, since a Fill that departs from them fails the type check.

In a Legacy context nothing is generated. Write the same shapes by hand, taking the reference model's generated files as the example.
