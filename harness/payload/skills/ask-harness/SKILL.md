---
name: ask-harness
description: The harness's entry pointer. Names the next skill or step from where the work stands, and offers the next ticket from the frontier, to storm or to build. Use when unsure what to run next, or to take the next Feature or Slice ticket.
argument-hint: "[storming|building]"
disable-model-invocation: true
license: MIT
---

# Ask the harness

You route; the human chooses. You never do a step's work here: you name the skill or the program that does it, and for the next ticket you run the frontier and hand over the command it prints.

## Never

- **Never reorder the frontier.** Its order is the plan's: the Walking skeleton first, then the order the effort set. Recommend the first offer, and let the human take another.
- **Never offer a ticket the frontier holds back.** A blocked ticket waits for its blocker's work on main, an assigned one is someone's, and a stopped one waits for whoever its Stop hands it to.
- **Never run a storm or the implement action from this session.** Each runs on its own Model assignment: the launcher opens a Design storm as a new conversation, and the implement action runs headless, often for most of an hour. Hand the command to the human, to run in a terminal at the repository's root.
- **Never assign or label a ticket by hand.** The implement action takes its ticket, and a Stop lets it go.

## Where the work stands

When the human does not say, ask where the work stands, then name the one next step:

| Where the work stands | Next |
|---|---|
| An idea too big for one session, and no map | `/wayfinder` charts the effort: the Effort brief, the decision tickets and the Fit check. |
| A small change that fits one session | `/grill-with-docs`, to one standalone Feature ticket. |
| A map with open decision tickets | `/wayfinder` takes the next one, one per session; `/research`, `/prototype` and `/grilling` answer a ticket of their kind. |
| A word or a boundary is the problem | `/domain-modeling`. |
| A closed map | The Feature cut, `to-features`, turns it into the Effort ticket, its Feature tickets and the Journeys ticket, once the human approves the list. |
| Feature tickets not yet signed | The storming frontier, below: a Design storm on its first offer. |
| A Hot spot ticket a storm deferred | `/hot-spot` on it, in a fresh session. |
| A signed Spec not yet translated | The Translation; merging its pull request, once the human approves the ledger, opens the Slice tickets. |
| Open Slice tickets | The building frontier, below: the implement action on its first offer. |
| A ticket labelled `stopped:<kind>` | Its Handover, on the ticket, names where it goes: the Storm, the human, or a repair ticket. |
| A Findings issue with its Review sheet | The Feature review, below: the human uses the running product with the sheet in hand, then closes the issue once every item is disposed. |

## The Feature review

The Review sheet is posted on the Findings issue once the Spec's last Slice is deployed. The human decides everything here; you only run the Feature review script for what they decide, from the repository's root, its path under the base directory this skill was loaded from:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python "<this skill's base directory>/scripts/feature_review.py" <command> "$CLAUDE_PROJECT_DIR/${HARNESS_HOME:-.}" ...
```

- A departure from a signed Rule or Scenario: `depart <findings-issue> "<Rule or Scenario>" "<what they saw>"`. The human disposes it on the Findings issue, as the defect in a filled region, the defect in the generated shell or an adapter, or the missing Scenario it is.
- A Spec wrong for its user, or a capability the effort lacks: `propose <effort-ticket> "<capability>" "<impact>" "<context>" "<who raised it>"`. With no Effort ticket, the feature is a standalone Feature ticket: propose the capability as a new standalone Feature ticket through `/grill-with-docs` instead.
- Each open proposed Feature entry, against the Slice budget on the sheet: `decide <effort-ticket> E<n> built|deferred|struck "<reason>"`. A built one goes on through `/grill-with-docs` to a Feature ticket under the Effort ticket.

## The frontier

Run the frontier script from the repository's root, its path under the base directory this skill was loaded from, with `storming` or `building`:

```bash
uv run --locked --no-dev --directory "${HARNESS_PROJECT:-$CLAUDE_PROJECT_DIR/harness}" python "<this skill's base directory>/scripts/frontier.py" "$CLAUDE_PROJECT_DIR" storming
```

It prints the offers in pick order, each with why it stands there, then the command that takes the first offer, then each ticket held back with why.

- **For storming**, it offers the Feature tickets not yet signed: the Walking skeleton's first, then the rest in the Effort ticket's order, a feature that supplies a domain service before those it supplies. The command opens a Design storm on the first offer.
- **For building**, it offers the Slice tickets: the Walking skeleton's first, then each Feature ticket's in the Effort ticket's order, along the baseline path its storm wrote them up in. The command runs the implement action on the first offer, at its context's home.
- **Exit 2**: a read failed. Quote what it printed, and stop.

Show the human the offers as printed, and recommend the first with its reason. When they take another, its command is the printed one with that ticket's number, and for a Slice ticket the home printed beside it. When nothing is on the frontier, say what holds each held-back ticket.

## The implement action

The implement action fills one Slice ticket, with nobody watching. It takes the ticket, then runs headless on the `implement` Model assignment. The run works the Slice Rule by Rule, red-green against the generated Scenario tests: validations first, then invariants, then the happy and alternative paths, then policies. After green it makes one refactor pass inside the Fill files, then runs the Gate runner until its Evidence report is green, or issues a Stop.

When another model answers than the assignment names, or the model refuses, the action halts. It posts a Stop of kind model unavailable, naming both models, and lets the ticket go; it never retries on another model. The human decides what comes next.

## Commits

End every commit you make in this session with a `Deviations:` trailer, the message's last paragraph: `Deviations: none`, or one `Deviations:` line per instruction you did not follow as written, giving the instruction, quoted; what you did instead; and why: the instruction was wrong, an input was missing, two instructions contradicted, a tool was absent, or you did not follow it and noticed afterwards.
