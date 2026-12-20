---
name: grill-with-docs
description: A relentless interview to sharpen a plan or design, which also creates docs (ADR's and glossary) as we go.
disable-model-invocation: true
license: MIT
metadata:
  origin: mattpocock/skills skills/engineering/grill-with-docs at 006a52be, changed by the harness (a one-session change ends on the Feature cut's one-session route), MIT, Copyright (c) 2026 Matt Pocock
---

Call the Skill tool twice, for "grilling" and "domain-modeling".

## Ending on a Feature ticket

A thread on a small change that fits one session ends on the Feature cut's one-session route, which writes one Feature ticket from what the thread settled. So does a thread on a proposed Feature entry that a Feature review decided `built`, whether a storm, a revision or a promoted explorer find raised it: its ticket joins that entry's Effort ticket. A thread that only sharpened a plan or the glossary ends without it.

1. **Write the thread** to `${TMPDIR:-/tmp}/feature-thread.md`, in this shape, from what the human settled and nothing else:

   ```markdown
   ### Why

   <the goal the change serves>

   ### Who

   - <each actor whose behaviour it changes>

   ### What

   - **<the capability>**: <one example of its use>
     - Impact: <the impact it serves>
     - Context: <its bounded context on CONTEXT-MAP.md; several, comma-separated, where it spans them>

   ### Givens

   - <what the change takes as given>

   ## Decisions so far

   - <each decision the thread made, gisted>. Grounding: <source, prototype or say-so>[; still to check: <the check still to run>]

   ## Out of scope

   - <what the change leaves out>
   ```

   The What list holds exactly one capability. Key it honestly, never force-fit: a context the map lacks is keyed by the name it needs. Each decision's Grounding is `source` where it rests on the corpus or a primary document, `prototype` where a throwaway showed it, and `say-so` where it is the human's call; these become the ticket's Assumed and Still to check.

2. **Propose the ticket**, from the repository's root, with the Feature cut script, its path under the base directory this skill was loaded from:

   ```bash
   uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python "<this skill's base directory>/scripts/feature_cut.py" propose-thread "$CLAUDE_PROJECT_DIR" "${TMPDIR:-/tmp}/feature-thread.md" "${TMPDIR:-/tmp}/feature-cut.yml"
   ```

   For a proposed Feature entry decided `built`, name its Effort ticket, so the Feature ticket joins it:

   ```bash
   uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python "<this skill's base directory>/scripts/feature_cut.py" propose-thread "$CLAUDE_PROJECT_DIR" "${TMPDIR:-/tmp}/feature-thread.md" "${TMPDIR:-/tmp}/feature-cut.yml" --effort <effort-ticket>
   ```

   - **Exit 1, the list printed**: show the human the list as printed. A capability keyed to several contexts is one Feature ticket per context, and the human approving the list rules it. Under an Effort ticket, the printout says where each ticket goes in the effort's order, after the last Feature ticket of its phase, the phase being a Hole the human may change in `feature-cut.yml`. Once the human approves, set `approved: true` in `feature-cut.yml` and cut.
   - **Exit 1, `opened Big Picture storm`**: no context on `CONTEXT-MAP.md` holds the capability, or the target has no map, so a Big Picture storm places it first. The storm ticket holds the thread under **The thread**. Tell the human, give them the ticket, and end the session. Once the storm's pull request merges, a fresh session copies the thread from that ticket, keys its `- Context:` line to the context the storm decided, and proposes again.
   - **Exit 1, `waits on`**: that storm ticket is still open. Stop.
   - **Exit 2**: it names what it refused, a capability keyed to no context or a thread holding other than one capability, or what it could not read. Settle it with the human, write the thread again, and rerun.

3. **Cut** once the human has approved:

   ```bash
   uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python "<this skill's base directory>/scripts/feature_cut.py" cut "$CLAUDE_PROJECT_DIR" "${TMPDIR:-/tmp}/feature-cut.yml"
   ```

   - **Exit 0**: it opened the Feature ticket, labelled `feature`, standalone or under the Effort ticket in its place. Give the human each ticket it names.
   - **Exit 1**: the proposal is not approved, or a Hole has no choice yet; it printed the list the choices now cut. Ask the human again.
   - **Exit 2**: the thread or the context map changed since the proposal, or it could not read one. Propose again.

## Commits

End every commit you make in this session with a `Deviations:` trailer, the message's last paragraph: `Deviations: none`, or one `Deviations:` line per instruction you did not follow as written, giving the instruction, quoted; what you did instead; and why: the instruction was wrong, an input was missing, two instructions contradicted, a tool was absent, or you did not follow it and noticed afterwards.
