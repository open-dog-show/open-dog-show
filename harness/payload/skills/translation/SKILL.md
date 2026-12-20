---
name: translation
description: Translates a bounded context's signed Context model into its Code model and opens the Translation PR for the human to approve. Use after a storm PR has merged to main, or to re-run a held Translation once a Storm has amended its models.
license: MIT
---

# Translation

Run this one command from the repository's root, exactly as written. Do not alter it, add flags, or run its steps by hand:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python -m payload.programs.translation.publish "$CLAUDE_PROJECT_DIR/${HARNESS_HOME:-.}"
```

It runs on a clean work tree, on main or on the context's Translation branch. It fills each open Hole with the filler and the Verifier on their Model assignments, regenerates the shell, commits, pushes the branch and opens the Translation PR, or updates the one already open.

Then report what it printed, and stop:

- **Exit 0**: give the pull request's number and its orphans, if any. The human approves the ledger there.
- **Exit 1**: the Translation stopped. Quote its `translation:` lines. A Slice it returned goes back to its Storm. Never edit a model, the ledger or a generated file to make it pass.
- **Exit 2**: it refused the work tree or the branch. Say why, as it printed.
