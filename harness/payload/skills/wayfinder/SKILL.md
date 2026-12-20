---
name: wayfinder
description: Plan a huge chunk of work (more than one agent session can hold) as a shared map of decision tickets on your issue tracker, and resolve them one at a time until the way to the destination is clear.
disable-model-invocation: true
license: MIT
metadata:
  origin: mattpocock/skills skills/engineering/wayfinder at 006a52be plus 8295b8e1, changed by the harness (Effort brief first, why-and-who stop, Out of scope filled and Deferred lists read at charting, living What list, Grounding per decision, close to the Feature cut never reopened, a decision-only map closing on its decisions, GitHub tracker operations and labels shipped, a Storm ticket type, a second Fit check before the close), MIT, Copyright (c) 2026 Matt Pocock
---

A loose idea has arrived, too big for one agent session, and wrapped in fog: the way from here to the **destination** isn't visible yet. Wayfinding is about finding that way, not charging at the destination. This skill charts the way as a **shared map** on the repo's issue tracker, then works its **decision tickets** (questions whose resolution is a decision, not slices of a build to execute) one at a time until the route is clear.

Naming the destination is the first act of charting: it shapes every ticket. The destination is written as an **Effort brief**: why the effort exists, who it changes things for, the impacts it is after, the capabilities that would bring them about, how much it may cost, and what it leaves out (see [The Effort brief](#the-effort-brief)). The brief's capability list is the effort's output: when nothing is left to decide, the map closes and the **Feature cut** (`to-features`) turns the list, with the map's Out of scope and Decisions so far, into an Effort ticket and its Feature tickets. A map whose capability list is empty when it closes decided only: its Decisions so far, and the ADRs they wrote, are its output, and no Feature cut runs.

## Plan, don't do

Wayfinder is **planning** by default: each ticket resolves a decision, and the map is done when the way is clear, with nothing left to decide before someone goes and does the thing. The pull to just do the work is usually the signal you've reached the edge of the map and it's time to hand off. An effort can override this in its **Notes**, carrying execution into the map itself, but absent that, produce decisions, not deliverables. The hand-off is the Feature cut, or none for a map that decided only: work after a map closes lives in the tickets the cut opens, never in a second map used as a backlog of tasks.

## Refer by name

Every map and ticket is an issue, so it has a **name**: its title. In everything the human reads (narration, the map's Decisions-so-far), refer to it by that name, never by a bare id, number, or slug. A wall of `#42, #43, #44` is illegible; names read at a glance. The id and URL don't vanish; a name wraps its link, but they ride _inside_ the name, never stand in for it.

## The Map

The map is a single issue on this repo's issue tracker, labelled `wayfinder:map`, the canonical artifact. Its tickets are child issues of the map.

The map is an **index**, not a store. It lists the decisions made and points at the tickets that hold their detail; a decision lives in exactly one place, its ticket, so the map never restates it, only gists it and links. The one thing the map holds itself is the Effort brief, since no ticket owns the effort as a whole.

**Where the map, its child tickets, blocking, and frontier queries physically live is tracker-specific.** Where this repo's tracker doc (today `docs/agents/issue-tracker.md`) has a "Wayfinding operations" section, it says how _this_ repo expresses the map, child tickets, blocking, the frontier query, claiming and resolving; follow it. Otherwise, on a GitHub repo, follow [TRACKER.md](TRACKER.md), the same operations for GitHub that ship with this skill. If the repo is on neither, stop and ask the human where its tracker lives.

### Labels

Nothing else creates the map's labels on a repo, so charting creates all six before it first uses one. `--force` makes each command safe to repeat:

```bash
gh label create wayfinder:map --color 5319e7 --description "Wayfinder map" --force
gh label create wayfinder:research --color 5319e7 --description "Wayfinder research" --force
gh label create wayfinder:prototype --color 5319e7 --description "Wayfinder prototype" --force
gh label create wayfinder:grilling --color 5319e7 --description "Wayfinder grilling" --force
gh label create wayfinder:storm --color 5319e7 --description "Wayfinder storm" --force
gh label create wayfinder:task --color 5319e7 --description "Wayfinder task" --force
```

### The map body

The whole map at low resolution, loaded once per session. Open tickets are **not** listed: they are open child issues, found by query.

```markdown
## Effort brief

### Why

<the goal, recovered from the offered solution where the idea arrived as one; with a success measure where one exists>

### Who

<the actors whose behaviour the effort changes, including who can obstruct it>

### How

<the impacts on those actors, one line each, each a short name the What list quotes>

### What

<!-- the capability candidates; kept living as decisions close (see "The Effort brief") -->

- **<capability>**: <a one-line example of its use>
  - Impact: <the How line it serves, word for word>
  - Context: <the bounded context it belongs to: a name on CONTEXT-MAP.md where one fits, a new name where none does; several, comma-separated, where it spans them; `none` where it cannot be keyed or no context map exists>
  - Decisions: <the decisions that shaped it: closed tickets by name and link, and the Fit check's ruling where it ruled this line; none yet at charting>

### Appetite

<a Slice budget: the number of Slices this effort may take>

### Givens

<the decisions taken before charting that this effort does not reopen>

## Notes

<domain; skills every session should consult; standing preferences for this effort>

## Decisions so far

<!-- the index: one line per closed ticket, enough to judge relevance, then zoom the link for the detail the ticket holds -->

- [<closed ticket title>](link): <one-line gist of the answer, naming any ADR it wrote>. Grounding: <source, prototype or say-so>[; still to check: <the check>]

## Not yet specified

<!-- see "Fog of war": in-scope fog you can't ticket yet; graduates as the frontier advances -->

## Out of scope

<!-- see "Out of scope": the brief's "not in this effort", written at charting; closed, never graduates -->
```

### The Effort brief

The brief replaces a one-line destination with the questions a scope comes from: a why and a who before any what. **How** holds the impacts the effort is after; a capability that serves none of them is dropped. **What** holds the capability candidates, each traced to the impact it serves and keyed to the bounded context it belongs to. Key it honestly, never force-fit to the map: a capability that fits no context, spans several, or needs a context the map lacks is what the Fit check raises for the human to rule, once at the end of charting and once more before the map closes. **Appetite** is a bound the human sets, counted in Slices, and judges the room against at each Feature review; it is never an estimate, and no session enforces it as a stop rule. **Not in this effort** is the map's **Out of scope** section, filled while charting, not only when a resolution exposes a boundary.

**The What list is living.** A resolution that adds, drops or re-keys a capability edits the list in the same session in which it appends its Decisions-so-far line, and adds itself to the Decisions of each capability it shaped. At the map's close the list holds every capability the effort settled on, so the Feature cut reads the brief, Out of scope and the Decisions-so-far index, never the ticket threads.

**Every Decisions-so-far line ends with its Grounding**: `source` where it rests on the corpus or a primary document, `prototype` where a throwaway showed it, `say-so` where it is the human's call. A decision that rests on a memo or a prototype not yet tested on real diffs adds one clause naming the check still to run. The Feature cut carries these forward as each Feature ticket's Assumed and Still to check.

### Tickets

Each ticket is a **child issue** of the map; the tracker's issue id is its identity. Its body is the question, sized to one 100K token agent session:

```markdown
## Question

<the decision or investigation this ticket resolves>
```

Each ticket carries a `wayfinder:<type>` label, one of `research`, `prototype`, `grilling`, `storm`, `task` (see [Ticket Types](#ticket-types)). `wayfinder:` labels are the only labels a map and its tickets carry, never a triage label like `ready-for-agent`: they are decisions, not implementation work.

A session **claims** a ticket by assigning it to the dev driving the map, **first**, before any work, so concurrent sessions skip it. That assignee _is_ the claim: an open, unassigned ticket is unclaimed.

Blocking uses the tracker's **native** dependency relationship: essential because it renders the frontier _visually_ in the tracker's own UI, so the human sees what's takeable without opening the map. Only a tracker that lacks native blocking falls back to a body convention. A ticket is **unblocked** when every ticket blocking it is closed; the **frontier** is the open, unblocked, unclaimed children, the edge of the known.

The answer isn't part of the body; it's recorded on resolution (see [Work through the map](#work-through-the-map)). Assets created while resolving a ticket are linked from the issue, not pasted in.

## Ticket Types

Every ticket is either **HITL** (human in the loop, worked _with_ a human who speaks for themselves) or **AFK**, driven by the agent alone. A HITL ticket only resolves through that live exchange; the agent never stands in for the human's side of it (a grilling agent that answers its own questions has broken this).

- **Research** (AFK): Reading documentation, third-party APIs, or local resources like knowledge bases to surface a fact a decision waits on. Resolved by a subagent that calls the Skill tool with "research". Use when knowledge outside the current working directory is required.
- **Prototype** (HITL): Raise the fidelity of the discussion by making a cheap, rough, concrete artifact to react to (an outline, a rough take, a stub, or UI/logic code) by calling the Skill tool with "prototype". Links the prototype as an asset. Use when "how should it look" or "how should it behave" is the key question.
- **Grilling** (HITL): Conversation. The default case. Always call the Skill tool twice, for "grilling" and "domain-modeling".
- **Storm** (HITL): A Big Picture storm over the scope its body names, opened by a Fit check, at the end of charting or before the map closes. Call the Skill tool with "big-picture-storm", never "grilling": a boundary is found in the flow of events, not by asking. Its distillate re-keys the What list on the new context map.
- **Task** (HITL or AFK): Manual work that must happen before a _decision_ can be made: nothing to decide, prototype, or research, but the discussion is blocked until it's done. Signing up for a service so its API can be judged, provisioning access, moving data so its shape can be seen. This is the one type that _does_ rather than decides, and it earns its place by unblocking a decision, not by delivering the destination. The agent drives it alone where it can (AFK); otherwise it hands the human a precise checklist (HITL). Resolved when the work is done; the answer records what was done and any resulting facts (credentials location, new URLs, row counts) later tickets depend on.

## Fog of war

The map is _deliberately_ incomplete: don't chart what you can't yet see. Beyond the live tickets lies the **fog of war**: the dim view of decisions and investigations you can tell are coming but can't yet pin down, because they hang on questions still open. Resolving a ticket clears the fog ahead of it, graduating whatever's now specifiable into fresh tickets, one at a time, until the way to the destination is clear and no tickets remain.

The map's **Not yet specified** section is where that dim view is written down: the suspected question, the area to revisit later. It's the undiscovered frontier _toward_ the destination: everything here is in scope, just not sharp enough to ticket. Write as loosely or as fully as the view allows; it doubles as a signpost for collaborators reading where the effort is headed.

**Fog or ticket?** The test is whether you can state the question precisely now, _not_ whether you can answer it now.

- **Ticket when** the question is already sharp, even if it's blocked and you can't act on it yet.
- **Not yet specified when** you can't yet phrase it that sharply. Don't pre-slice the fog into ticket-sized pieces: it's coarser than a ticket, and one patch may graduate into several tickets, or none, once the frontier reaches it.

**Not yet specified** excludes what's already decided (Decisions so far), what's already a live ticket, and what's out of scope (the next section).

## Out of scope

Fog only ever gathers _toward_ the destination. The destination fixes the scope, so work beyond it is **out of scope**: it isn't fog, and it doesn't belong in **Not yet specified**. It gets its own **Out of scope** section on the map: work you've consciously ruled out of _this_ effort. Scope, not sharpness, lands it here. Charting writes its first lines, the brief's "not in this effort", before any ticket exists. It is not the Effort ticket's Deferred list, which holds what the effort wanted but postponed.

Out-of-scope work never graduates (the frontier stops at the destination), so it returns only if the destination is redrawn, and then as a fresh effort, not a resumption.

Ruling something out of scope is a scoping act, not a step on the route. When a ticket that already exists turns out to sit past the destination (mis-scoped in while charting, or exposed by a resolution), **close it** (a closed ticket is unambiguously off the frontier) and leave one line in the **Out of scope** section: the gist plus why it's out of scope, linking the closed ticket. It stays out of **Decisions so far**, which records the route actually walked; a scope boundary isn't a step on it.

## Invocation

Two modes. Either way, **never resolve more than one ticket per session**, with the exception of research tickets.

### Chart the map

User invokes with a loose idea.

1. **Write the Effort brief.** Read `CONTEXT.md`, `CONTEXT-MAP.md` where it exists, and the **Deferred** list of every earlier Effort ticket: the capabilities earlier Feature reviews accepted but postponed past their budget. The Feature cut labels every Effort ticket it opens `effort`, so one query for that label finds them all. Then call the Skill tool twice, for "grilling" and "domain-modeling", to pin down the brief in order: why, who, how, what, the appetite, what is not in this effort, and the givens. A Deferred entry is a candidate for What, never a given: it joins What only where it serves one of this effort's How lines, and the rest stay on their Effort tickets. The brief fixes the scope, so it's settled first. **If the effort fails the why-and-who test** (no goal it serves or no actor whose behaviour it changes can be named), you may stop: say which is missing and chart nothing. A documented stop is a result.
2. **Map the frontier.** Grill again, **breadth-first** this time: fan out across the whole space rather than deep on any one thread, surfacing the open decisions and the first steps takeable now. **If this surfaces no fog** (the way to the destination is already clear, the whole journey small enough for one session), you don't need a map. Stop and ask the user how they'd like to proceed.
3. **Create the labels, then the map** (label `wayfinder:map`): the Effort brief and Notes filled in, **Out of scope** filled with what is not in this effort, Decisions-so-far empty, the fog sketched into **Not yet specified**.
4. **Create the tickets you can specify now** as child issues of the map, then wire blocking edges in a **second pass** (issues need ids before they can reference each other). Write cross-references in that pass too, with real ids: a placeholder `#<n>` auto-links to an unrelated issue. Wiring sorts them into the frontier and the blocked; everything you can't yet specify stays in the fog: the **Not yet specified** section.
5. **Fire the research subagents.** For each `research` ticket you just created, spin up a subagent that calls the Skill tool with "research" to resolve it in parallel, capturing its findings on a throwaway `research/<name>` branch with a context pointer from the ticket. Push the branch but open no PR: it is never merged.
6. Stop: charting is one session's work; it hand-resolves nothing.

### Work through the map

User invokes with a map (URL or number). A ticket is **optional**: without one, you pick the next decision, not the user.

1. Load the **map**: the low-res view, not every ticket body.
2. Choose the ticket. If the user named one, use it. Otherwise take the first frontier ticket in order. **Claim it**: assign it to yourself before any work.
3. Resolve it as the type its `wayfinder:<type>` label names (see [Ticket Types](#ticket-types)). Read the label, not just the body: the body never states the type. **Zoom as needed**: fetch the full body of any related or closed ticket on demand; call the Skill tool for whichever skills the `## Notes` block names. If in doubt, call the Skill tool twice, for "grilling" and "domain-modeling".
4. Record the resolution: post the answer as a **resolution comment**, **close** the issue, and **append a context pointer** to the map's Decisions-so-far, ending with its Grounding. If the answer adds, drops or re-keys a capability, edit the brief's **What** list now, in the same edit (see [The Effort brief](#the-effort-brief)).
5. Add newly-surfaced tickets (create-then-wire); graduate any fog the answer has made specifiable, clearing each graduated patch from **Not yet specified** so it lives only as its new ticket. If the answer reveals that a ticket (this one or another) sits beyond the destination, **rule it out of scope** rather than resolving it on the route. If the decision invalidates other parts of the map, update or delete those tickets.
6. **Check the What list once more** when no child ticket is open and **Not yet specified** is empty. Tickets resolved after charting may have added or re-keyed capabilities, so the Fit check runs again, signals only: each line keyed to no context or to one not on `CONTEXT-MAP.md`, and each line keyed to several contexts that no earlier Fit check ruled while it was keyed as it is now. The human rules each item as at charting. A ruling that opens a ticket keeps the map open until it closes, a Big Picture storm first. Once its line is recorded under Decisions so far, it is not run again.
7. **Close the map** when no child ticket is open and **Not yet specified** is empty: nothing is left to decide. Close the map first, then hand it to the Feature cut (`to-features`), which reads the closed map's Effort brief, Out of scope and Decisions so far. If the What list is empty, the map decided only: close it and hand off to nothing. A closed map is never reopened: a capability found later is a proposed Feature entry on the Effort ticket, and a new effort is a new map.

The user may run unblocked tickets in parallel, so expect other sessions to be editing the tracker concurrently.

## Commits

End every commit you make in this session with a `Deviations:` trailer, the message's last paragraph: `Deviations: none`, or one `Deviations:` line per instruction you did not follow as written, giving the instruction, quoted; what you did instead; and why: the instruction was wrong, an input was missing, two instructions contradicted, a tool was absent, or you did not follow it and noticed afterwards.
