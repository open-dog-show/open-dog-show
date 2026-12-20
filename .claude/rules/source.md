---
paths:
  - "src/**/*.ts"
---

# Rules for all production code

Generated from the judgement set; each line's id names its row, the row its grounding.

## Gate rules

A Gate fails the Claim that breaks one of these.

- DDD-BC-02: Never import another context's domain types. Instead, translate the other context's published contract into a local type at the boundary.
- CA-DEP-01: Never import from an outer layer into an inner one. Instead, declare a port in the inner layer and implement it in the outer one.
- CA-DEP-03: Never create an import cycle. Instead, move what both sides need into the inner module they share, or invert one edge through a port.
- CA-BND-01: Never pass a class or a domain type across a context's boundary. Instead, cross it with records of primitives.
- CA-MAIN-01: Never import the composition root, and never import an adapter anywhere else. Instead, wire every adapter to its port in the composition root alone.
- CC-FN-02: Never hide a side effect: no write to module state and no port call in a function that decides or validates. Instead, return the decision or the value, and let the caller do the effect.
- CC-FN-04: Never pass a boolean flag argument. Instead, split the function into one function per case.
- CC-ERR-02: Never throw without a message naming what failed. Instead, throw an error whose message names the failure and the input, with its cause.
- CC-NUL-01: Never return null. Instead, return a value that states the absence, an empty collection, or throw.
- CC-NUL-02: Never pass null as an argument. Instead, make the parameter optional, or split the function.
- CC-CMT-02: Never commit commented-out code. Instead, delete it; the history keeps it.
- CC-G04: Never disable a lint rule, suppress a compiler error or type a value as any, and in a Fill file never assert a type. Instead, fix the cause the check names.
- CC-G05: Never duplicate a block of logic. Instead, extract it once and call it from each place.
- CC-G09: Never leave dead code: an unused export, local, parameter or dependency, or a condition that cannot change. Instead, delete it.
- CC-G23: Never switch over a type's cases without handling each one. Instead, switch exhaustively, so a new case fails to compile until it is handled.
- CC-G36: Never reach through an object to call a method on what it returns. Instead, ask the nearest object for what you need.
- CC-CON-01: Never share mutable data between modules. Instead, pass the data as arguments, or keep it in one owner behind its functions.
- RF-SPEC-01: Never add a parameter, an abstraction or a hook no caller uses yet. Instead, build it when the first caller needs it.
- RF-GLOB-01: Never declare mutable module-level state. Instead, pass state in, or declare a constant whose value the type system keeps fixed.

## Review rules

- DDD-AGG-03: Only an aggregate root is loaded from a repository; every other object is reached by traversal from its root.
- DDD-AGG-04: Only the aggregate's own commands change its state; code outside it only reads that state.
- DDD-UL-01: Names in code are the ubiquitous language's terms, spelled as the glossary spells them.
- DDD-EVT-04: A recorded event is never changed.
- CA-SCR-01: The folder structure names the use cases, not the framework.
- EAA-MNY-01: Money is never held in a floating-point type.
- CC-FN-03: A function either changes state or answers a question, never both.
- CC-FN-05: When calls must happen in order, the code makes the order explicit.
- CC-CMT-01: A comment never contradicts the code it describes; an obsolete comment is fixed or deleted.
- CC-G25: A magic number becomes a named constant.
- CC-G26: A decision is precise: a first match is never taken to be the only match.
- CC-CON-02: Concurrency code is kept apart from the code it coordinates.
- RF-CLUMP-01: Data items that travel together become one object.
- REV-BUG-01: Code gives the right result on every input it accepts.
- REV-SEC-01: Code trusts no unchecked input and never skips the allowed-actor check.
- REV-DATA-01: Formats, conversions and comparisons are correct: units, encodings, precision and equality.
- REV-FUN-01: A change does what its ticket or its Scenarios ask.
- REV-DOC-01: Docs that name a changed or deleted symbol change with it.
- REV-STD-01: Every documented repository rule holds, and a finding against one quotes it.
