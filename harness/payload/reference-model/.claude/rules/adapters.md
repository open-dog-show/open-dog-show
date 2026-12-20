---
paths:
  - "src/**/infrastructure/**/*.ts"
  - "src/**/interfaces/**/*.ts"
---

# Rules for the infrastructure and interfaces layers

Generated from the judgement set; each line's id names its row, the row its grounding.

## Gate rules

A Gate fails the Claim that breaks one of these.

- DDD-AGG-10: Never write an aggregate update without a version predicate. Instead, save with the version the aggregate was loaded at, and fail the save when it no longer matches.
- DDD-REPO-01: Never commit a transaction inside a repository on its own account. Instead, let the handler's one save decide the commit, and make that save atomic.
- DDD-EVT-02: Never save an aggregate's state without the events it records, in the same transaction. Instead, append the events to the outbox in the save that writes the state.
- DDD-EVT-03: Never change or delete an event an event store holds. Instead, only append, and record a correction as a new event.
- EAA-UOW-01: Never commit part of a business transaction. Instead, commit its state, version and events in one save, or nothing.

## Review rules

- REV-CONC-01: A read followed by a write on shared state is atomic, or guarded by a version.
