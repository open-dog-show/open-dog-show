# Cline rules — pointer

This file restates no rule. The coding rules are the harness's generated,
path-scoped rule files, written and locked by the install:

- [`.claude/rules/`](../.claude/rules/) — one file per scope; the `paths:`
  front matter of each names the files it governs. Before you touch a file,
  read every rule file whose `paths:` match it.
- [`.claude/skills/placement/`](../.claude/skills/placement/) — where code
  belongs in a bounded context.
- [`.claude/skills/implementation-patterns/`](../.claude/skills/implementation-patterns/)
  — how to write errors, boundary data, validation, absence, transactions
  and logging.

[`AGENTS.md`](../AGENTS.md) holds the prohibitions and the project's
conventions; read it first.

Cline auto-loads `.clinerules/`. Claude Code loads `.claude/rules/` itself, so
this pointer keeps Cline on the same rules rather than on a copy of them.
