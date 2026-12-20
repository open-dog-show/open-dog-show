---
paths:
  - "src/**/domain/**/*.ts"
  - "src/**/application/**/*.ts"
---

# Rules for the domain and application layers

Generated from the judgement set; each line's id names its row, the row its grounding.

## Gate rules

A Gate fails the Claim that breaks one of these.

- CA-DEP-02: Never name a framework, a driver or a wire format in domain or application code. Instead, keep it in an adapter and pass plain data inward.
- CA-DEP-04: Never import a concrete, volatile package in domain or application code unless the allowlist names it. Instead, depend on a port of your own and implement it in infrastructure.
- CC-ERR-04: Never call a third-party API directly from domain or application code. Instead, wrap it in an adapter behind a port you own.

## Review rules

- DDD-LAY-01: Business rules live in the domain layer; application code only coordinates.
- HEX-VAL-02: A check that needs the current state is a business rule in the domain, not input validation.
