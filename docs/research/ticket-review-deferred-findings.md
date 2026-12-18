# Deferred findings in the review harness don't survive re-review

**Location note:** saved under `docs/research/` (a new directory). I checked the two existing
candidates first: `docs/agents/` holds runtime conventions skills consult while executing (e.g.
`docs/agents/issue-tracker.md`'s `gh` recipes, `docs/agents/triage-labels.md`) — operational
reference, not a research writeup. `docs/skill-perf/` holds auto-generated per-skill performance
dashboards (e.g. `docs/skill-perf/respond-pr-review.md`, machine-written from `usage.jsonl`) — not
a place for hand-written proposals. Neither fits a primary-source research memo with a concrete
proposal, so this is a new document in a new `docs/research/` directory, matching what
`implementation-patterns/RULES.md` reportedly expects at that path (that file lives in the
gitignored `implementation-patterns/` harness checkout per ADR-0022's note that "the harness dir
is gitignored," so it isn't readable from this repo clone to verify directly).

**A documentation note surfaced during this research:** both `.claude/skills/ticket-review/route.mjs`
(line 2) and `.claude/skills/review-axes/PROTOCOL.md` (line 3) and `.claude/skills/spec-review/SKILL.md`
(line 8) cite "ADR-0014" as the rationale for the review harness. `docs/adr/0014-application-layer-unit-of-work-port.md`
is, in fact, about the application-layer `UnitOfWork` port — unrelated to review axes, routing, or
isolation. No ADR under `docs/adr/` documents the review harness at all (confirmed by grepping the
whole directory for "review harness," "isolated axis," "ticket-review," and "spec-review" — only
`0001` and `0006` match, both false positives on the word "review" in an unrelated sentence). This
looks like a stale/incorrect citation left over from an earlier ADR-numbering pass, not a
resolvable pointer. It doesn't block this research, but it means the harness's own design rationale
is currently undocumented in `docs/adr/` — worth a follow-up ticket independent of this proposal.

## Problem statement

This repo's review harness runs isolated, parallel, per-axis sub-agent reviews — `ticket-review`
routes a subset of 16 axes per `.claude/skills/ticket-review/route.mjs`'s deterministic diff-shape
rules (`.claude/skills/ticket-review/SKILL.md` §2, lines 16–48); `spec-review` always runs all 16
(`.claude/skills/spec-review/SKILL.md` §4, lines 41–43). Both build sub-agent prompts from
`.claude/skills/review-axes/PROTOCOL.md`, whose "Aggregation" section (lines 73–77) is explicit that
isolation is the point: "Findings ranked only within their axis... Never pick a single winner
across axes — that reranking is what the separation prevents." Each sub-agent sees only its own
axis body, the diff slice, and the standards sources listed in its frontmatter — nothing about what
a prior review pass decided.

`ticket-review/SKILL.md` line 8 states the skill "reports; it never applies fixes." The disposition
of each finding — fixed, judged a non-issue, or deliberately deferred — is decided downstream, by
whatever invoked the review (per `.claude/skills/implement/SKILL.md` line 13: "run `/ticket-review`
... act on its findings, and re-run the checks"). Nothing in `implement/SKILL.md`, `ticket-review/SKILL.md`,
or `spec-review/SKILL.md` requires that a "not fixed" disposition leave any trace beyond whatever the
calling agent writes into the PR description. `spec-review/SKILL.md` §6 (lines 49–58) does persist
dispositions for a **spec-level** run into a GitHub Findings issue with a triage checklist — but
that issue is never fed back into a later review's sub-agent prompts; it's for human triage, and the
spec closes once it closes (line 8), not once a later pass confirms the findings are gone.

Two real PRs in this repo show the resulting failure mode directly:

- **PR #220** ("Land mechanical batch from #209 spec-review triage"): the first `/ticket-review` pass
  (all 16 axes) reported 27 findings; 8 were fixed immediately, 13 were confirmed as non-issues
  ("no findings" / "verified correct" / "verified as an improvement"), and **6 were left "not
  fixed"/"verified, accepted" with only a one-line justification in the PR body's table** — no code
  pointer. A `/grilling` session then worked through those 6 (plus 2 already resolved), turning each
  into either a real fix or an in-code anchor comment. A **second** `/ticket-review` pass, run over
  the grilling-decision commit, still surfaced 3 more findings — this time each independently caught
  by 5–6 of the 16 axes, and each fixed immediately rather than deferred again.
- **PR #221** ("Dispatcher: enforce handler-timeout as a real dispatch failure (#210)"): the first
  `/ticket-review` pass (10 routed axes) found 10 issues, all fixed. A **second** pass over the
  fix commit — "a manual re-check after the first pass's fixes landed, same practice as PR #220" —
  found 15 more findings; 6 had strong multi-axis consensus (2–3 axes) and were fixed immediately,
  but **9 were left "verified, not fixed at the time"**, each flagged by exactly one axis. A
  `/grilling` session then interviewed all 9, landing on 3 real fixes and 6 anchored decisions
  (`review: anchor or fix every not-fixed finding from the #210 grilling session`).

In both PRs, the fix was the same ad hoc, human-initiated step: a `/grilling` session, requested
after the fact, that turned loose PR-description bullets into in-code anchors specifically "so a
_third_ ticket-review pass wouldn't re-flag any of them with no trace of this reasoning" (PR #221
body). Nothing in `ticket-review`, `spec-review`, or `implement` currently requires this — it
happened because a human asked for it, twice, independently.

### What the two PRs show about calibration

Tabulating every finding in both PRs' tables by how many axes independently flagged it and what
happened to it:

|                                             | Findings with 2+ axis consensus                                                                                                                                       | Findings from a single axis                                     |
| ------------------------------------------- | --------------------------------------------------------------------------------------------------------------------------------------------------------------------- | --------------------------------------------------------------- |
| **Fixed immediately**                       | 9 of 9 (100%) — PR #220's 3 second-pass findings (6, 5, 1 axes); PR #221's first-pass docstring finding (2 axes) and second-pass `TransactionFailed` finding (3 axes) | most, but not all                                               |
| **Left "not fixed" / deferred to grilling** | 0 of 9 (0%)                                                                                                                                                           | 6 of 6 in PR #220's first pass; 9 of 9 in PR #221's second pass |

Every finding either PR's tables show with two or more axes independently converging on it got
fixed in the same pass it was found — in neither PR did a multi-axis finding survive to the "not
fixed" column. Every item that _did_ survive to "not fixed" — and therefore needed a `/grilling`
session to close — was a single axis's judgement call (a Duplication & Coupling call that a
guard clause wasn't worth a new abstraction; an Error Handling & Safety call about a cast; a
Boundaries & Crossing Data call about a parameter shape; etc.). This matters directly for the
threshold question in solution shape (B) below: **gating only on 2+-axis consensus, as literally
specified, would have caught zero of the 15 findings that actually needed grilling in these two
PRs** — the multi-axis findings already self-select for immediate fixing under current practice.
The recurring, needs-an-anchor category is exactly the single-axis judgement call, which a
consensus threshold would wave through untouched.

## Prior art: how other tools keep a "not fixed" decision from being re-derived

### ESLint — `eslint-disable` / `eslint-disable-next-line`

ESLint's own configuration docs (<https://eslint.org/docs/latest/use/configure/rules>, "Disabling
Rules" section) recommend, but do not enforce, a reason:

> "Document the Reason. Provide a comment explaining the reason for disabling a particular rule
> after the `--` section of the comment. This documentation should clarify why the rule is being
> disabled and why it is necessary in that specific situation."

The syntax itself (`/* eslint-disable no-alert, no-console */`) works with or without a `--`
explanation — ESLint core does not parse or require one. Enforcement is opt-in, via a separate
plugin: `@eslint-community/eslint-comments`'s `require-description` rule
(<https://eslint-community.github.io/eslint-plugin-eslint-comments/rules/require-description.html>):

> "require include descriptions in ESLint directive-comments. This rule warns directive comments
> without description. A description is separated by the directive name (and optional
> instructions) with two hyphens (e.g., `/* eslint-disable no-await-in-loop -- Sequential */`)."

**(a) In-code, survives grep.** **(b) Optional by default; enforced only if the repo opts into the
separate `eslint-comments/require-description` rule.** **(c) A future ESLint run automatically
respects any `eslint-disable` unconditionally — there is no re-approval step, and no distinction
between a reasoned and unreasoned disable; both suppress forever until someone removes the comment.**

### SARIF — the OASIS suppression object

The OASIS SARIF v2.1.0 (plus Errata 01) spec (<https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html>,
§3.35 "suppression object") defines a `suppressions` array on a `result`. §3.35.1 states the intent
directly:

> "The suppression object is valuable in compliance scenarios, where teams must show an auditor
> that they have looked at all results that corporate policy requires, and either fixed them or
> explicitly decided not to fix them. The `kind` property enables a review process that ensures
> that the engineering team agrees with the suppression, and makes the agreement explicit in the
> log file."

- `kind` (§3.35.2, required): `"inSource"` (a language construct/comment at the flagged location) or
  `"external"` (a persistent store, e.g. "a database containing historical information about the
  results from analysis tools").
- `status` (§3.35.3, optional): `"accepted"` / `"underReview"` / `"rejected"`.
- `justification` (§3.35.6, optional): "a user-supplied string that explains why the result was
  suppressed."

Separately, §3.27.17 (`partialFingerprints`) is what lets a **re-run** recognize "this is the same
result as before" without a human re-approving it: a result carries a stable, versioned fingerprint,
and "a result management system" uses the latest fingerprint version common to two results to decide
they're "logically identical" — which is how a stored suppression (`kind: "external"`, e.g. in a
baseline file or a result-management database) is picked up automatically on the next scan instead
of flagging the same result as new.

**(a) Either — `kind` explicitly supports both in-source (survives grep) and external/tool-database
(does not).** **(b) `justification` is optional at the spec level** — nothing in SARIF requires a
justification string to be present for `kind`/`status` to be valid. **(c) Automatic, by design** —
that's the entire point of `partialFingerprints`: a "result management system" (e.g. a SARIF
baseline consumer) matches a new run's results against previously-suppressed ones and doesn't
resurface them, with no human re-approval built into the spec itself.

### GitHub CodeQL — inline suppression comments

The syntax (`// codeql[query-id]`, on the line **before** the flagged line) is documented in
GitHub's own CodeQL CLI changelog for the release that introduced it
(<https://codeql.github.com/docs/codeql-overview/codeql-changelog/codeql-cli-2.12.0/>):

> "The `AlertSuppression.ql` query has been updated to support the new `// codeql[query-id]`
> suppression comments. These comments can be used to suppress an alert and must be placed on a
> blank line before the alert... the legacy `// lgtm` and `// lgtm[query-id]` comments can now also
> be placed on the line before an alert."

The suppression grammar itself, defined in GitHub's own query source
(`shared/util/codeql/util/suppression/AlertSuppression.qll` in `github/codeql`), matches
`codeql\s*\[[^\]]*\]` — a rule-id list, nothing else; there is no parsed justification field in the
syntax (unlike ESLint's `--` or golangci-lint's `// reason`, below). Notably, searching GitHub's
main product docs repo (`github/docs`, via `gh api search/code`) for this comment syntax returns
zero matches: the inline-comment mechanism lives in the CodeQL CLI/query docs
(`codeql.github.com`), not in the GitHub product docs' code-scanning-alert-management pages
(`docs.github.com`), which instead document only UI/API dismissal (a dropdown reason plus an
optional free-text comment, stored server-side as alert state).

**(a) In-code** for the `codeql[...]` comment mechanism (survives grep) — but with **no built-in
reason field**; a UI/API dismissal, by contrast, is **tool-external** (GitHub's alert database).
**(b) No reason is required or even parseable** in the inline-comment form. **(c) Automatic on the
CodeQL side** — a suppression comment changes what `AlertSuppression.ql` reports, so the alert
simply doesn't reappear in the next scan's SARIF output; no re-approval step.

### SonarQube / SonarCloud — issue resolutions and `sonar-resolve`

Sonar's own docs (<https://docs.sonarsource.com/sonarqube-server/latest/user-guide/issues/managing/>)
describe two distinct mechanisms, and they differ sharply on requiredness:

**UI/API resolution** ("Accepted" / "False positive"): "Enter your change comment (optional) and
select Resolve." A comment is explicitly optional, requires the "Administer Issues" permission, and
is stored in SonarQube's own issue database (`docs.sonarsource.com`, "Marking an issue as False
positive" / "Accepting issues" sections) — this is tool-external state, not in the source tree.

**`sonar-resolve` in-code annotation** (C/C++/Objective-C only, must be enabled per-project) is the
closer analogue to this repo's problem, and it makes the reason mandatory:

> "Each annotation has the form `sonar-resolve [status] ruleKey(s) comment` and must specify: an
> optional resolution status in brackets: `[accept]` (default) or `[fp]`... at least one rule key...
> **a mandatory comment**... The philosophy here is that the code should not lie. If enabled,
> `sonar-resolve` has priority on the previous state of the issue when the code is scanned. If an
> existing issue is resolved in the code with `sonar-resolve`, and `sonar-resolve` is disabled or
> the specific `sonar-resolve` is removed, the issue is reopened by the next analysis."

Sonar's docs also document a blanket `//NOSONAR` suppression and explicitly discourage it: "we
recommend not to use this approach as it creates a significant blind spot... `//NOSONAR`
indiscriminately suppresses every issue (current and future) on a given line."

**(a) Both, and the docs are explicit about the tradeoff** — UI resolution is external (survives
across the team, doesn't survive a `grep`); `sonar-resolve` is in-code (survives grep, plus is
re-evaluated by the tool). **(b) Required for `sonar-resolve`** ("a mandatory comment"); **optional
for UI resolution.** **(c) Automatic and self-correcting for `sonar-resolve`** — the annotation is
"evaluated on every analysis and takes precedence over previous issue state," and removing the
annotation (or the line it decorates) causes the issue to reopen on the next scan, with no human
back-and-forth needed either way.

### golangci-lint — `//nolint:rule // reason` and `nolintlint`

The `//nolint` directive syntax itself carries no requirement
(<https://golangci-lint.run/docs/linters/false-positives/>: `//nolint:govet` suppresses without any
reason text). Enforcement is a separate, opt-in linter, `nolintlint`
(<https://golangci-lint.run/docs/linters/configuration/#nolintlint>), described on golangci-lint's
own linters page as: "Reports ill-formed or insufficient nolint directives." Its configuration
block, quoted verbatim from the docs:

```yaml
linters:
    settings:
        nolintlint:
            # Disable to ensure that all nolint directives actually have an effect.
            # Default: false
            allow-unused: true
            # Exclude following linters from requiring an explanation.
            # Default: []
            allow-no-explanation: []
            # Enable to require an explanation of nonzero length after each nolint directive.
            # Default: false
            require-explanation: true
            # Enable to require nolint directives to mention the specific linter being suppressed.
            # Default: false
            require-specific: true
```

**(a) In-code** (survives grep). **(b) Optional by default** — `require-explanation` and
`require-specific` both default to `false`; a repo has to opt in, exactly like ESLint's separate
`require-description` plugin rule. **(c) Automatic** — golangci-lint re-parses the directive on
every run; there's no separate re-approval step, only the (opt-in) `nolintlint` check that the
directive is well-formed each time it's encountered.

### RuboCop — `# rubocop:disable ... -- reason`

RuboCop's own configuration docs (<https://docs.rubocop.org/rubocop/configuration.html>, "Disabling
Cops within Source Code") document the reason-comment convention directly:

> "You can add a comment to the disabling/enabling directive by prefixing it with `--`. For
> example: `# rubocop:disable Layout/LineLength -- A comment explaining why the cop is disabled`.
> The syntax of directives can be checked using the cop `Lint/CopDirectiveSyntax`."

The docs also note a `rubocop:todo` alias, "to differentiate intentionally-disabled cops vs. cops
you'd like to revisit later" — i.e., RuboCop's own convention already distinguishes an accepted,
permanent suppression from a deferred one, in the syntax itself. `Lint/CopDirectiveSyntax` checks
that a directive comment is well-formed (valid cop/department names, correct `--` separator), not
that a `--` explanation is present — RuboCop, unlike golangci-lint's `nolintlint`, does not ship a
cop that requires the explanation to exist.

**(a) In-code** (survives grep). **(b) Optional and, unlike ESLint/golangci-lint, RuboCop ships no
built-in cop that enforces a reason be present** — only that the directive's own syntax (cop names,
`--`) is well-formed. **(c) Automatic** — a `# rubocop:disable` block is honored on every run with
no re-approval step.

### Cross-tool summary

| Tool          | Anchor location                                                                | Reason required?                                                   | Re-run behavior                                                                                           |
| ------------- | ------------------------------------------------------------------------------ | ------------------------------------------------------------------ | --------------------------------------------------------------------------------------------------------- |
| ESLint        | In-code                                                                        | No (opt-in via separate `require-description` plugin rule)         | Automatic, unconditional                                                                                  |
| SARIF         | Either (`kind: inSource` / `external`)                                         | No (`justification` optional)                                      | Automatic, via `partialFingerprints` matching                                                             |
| CodeQL        | In-code (no parsed reason field) or GitHub UI/API (external, optional comment) | No                                                                 | Automatic (comment changes what `AlertSuppression.ql` reports)                                            |
| SonarQube     | Either (`sonar-resolve` in-code; UI/API external)                              | **Yes** for `sonar-resolve` ("a mandatory comment"); no for UI/API | Automatic and self-correcting — `sonar-resolve` "takes priority... on every analysis," reopens if removed |
| golangci-lint | In-code                                                                        | No (opt-in via `nolintlint`'s `require-explanation: true`)         | Automatic, unconditional                                                                                  |
| RuboCop       | In-code                                                                        | No (no built-in enforcing cop)                                     | Automatic, unconditional                                                                                  |

The pattern that matters most for this repo's failure mode: **every tool surveyed makes the
suppression's re-recognition on the next run fully automatic** — none of them make a human
re-derive or re-approve a prior decision periodically. The dimension tools disagree on is whether a
_reason_ is required at all, and only SonarQube's `sonar-resolve` makes it mandatory by construction
(the annotation is syntactically invalid without one) rather than optional-with-an-opt-in-linter.
This repo's failure mode is specifically the "automatic re-recognition" half being entirely missing
— `ticket-review`/`spec-review`'s isolated sub-agents have no mechanism analogous to
`partialFingerprints` matching or `sonar-resolve` precedence, so even a well-anchored in-code
comment only helps a _human_ reading the file, not the next automated pass, unless the next pass's
prompt is explicitly given the anchor to check against.

## Comparing the solution shapes

**(A) Hard gate on every "not fixed" finding, every run.** Every finding not marked "Fixed" must get
an anchor before `ticket-review`'s or `spec-review`'s aggregation step (`PROTOCOL.md` lines 73–77)
reports done. Cost: per the PR data above, this is _not_ the expensive case — multi-axis findings
already get fixed immediately in practice, so the volume subject to gating is the single-axis
"not fixed" bucket, which was 6 items (PR #220) and 9 items (PR #221) across two unusually
review-heavy PRs. Writing a one-line anchor comment is cheap; the risk is applying this
indiscriminately to `ticket-review`, which `ticket-review/SKILL.md` line 6 explicitly frames as
"the light review that closes every implement action" — forcing an anchor-or-fix resolution on
every trivial single-axis nit on every commit adds friction disproportionate to what most tickets'
findings actually need (most of PR #220's and #221's _first_-pass findings were fixed outright, not
deferred; deferral was concentrated in the harder, judgement-call _second_ passes).

**(B) Same gate, but thresholded at 2+ axes.** Per the calibration table above, **this literally
would have caught nothing** in either PR — 0 of the 15 real "not fixed" items in these two PRs had
2+-axis consensus; every 2+-axis finding was already fixed immediately by existing practice. A
consensus threshold is a good signal for "fix this now, don't even bother deferring" (which is
already happening organically and needs no new enforcement) but it is the wrong signal for "this
needs an anchor" — the anchor-needing case is precisely the single-axis judgement call this
threshold would exempt.

**(C) A structured decision ledger a future run actively consults.** This is the shape none of
`ticket-review`, `spec-review`, or `PROTOCOL.md` currently has, and it's the one every external tool
surveyed implements in some form (SARIF's `partialFingerprints`-matched suppression object,
CodeQL's alert-hash-aware suppression comment, Sonar's `sonar-resolve` precedence). Concretely for
this repo: `PROTOCOL.md`'s existing "Standards sources" mechanism (lines 38–53) is a resolved
extension point — it's already how every axis conditionally loads e.g. `agents:file-naming` or
`adr:contexts` once per run and "skip[s] silently if absent." Adding one more key here costs nothing
architecturally; it's the same load-once-per-run pattern already in place. This directly closes the
observed gap — a second pass's isolated axes currently have _no way_ to know a prior pass already
weighed and accepted a given finding, which is exactly why they re-derive it blind.

**(D) Route to tracked GitHub issues.** This repo already does this at the _spec_ level — PR #220's
body: "Closes #209 once the three items promoted to separate tickets (#212, #216, #219 — all
`ready-for-human`)." `spec-review/SKILL.md` §6 already files a Findings issue with a triage
checklist for dismissed/fixed/promoted items (lines 49–58) and gates spec closure on it (line 8).
This is the right mechanism for findings that are real but genuinely out of scope for the current
ticket (needing a human decision or separate implementation work) — but it doesn't solve the
re-derivation problem on its own, for the same reason (C) is needed: a GitHub issue number in a PR
body is invisible to an isolated sub-axis's diff-scoped prompt unless something explicitly loads it.
PR #220's own body makes this point directly: "a GitHub issue with no code pointer is invisible to
both a future automated review and a human reading the file in isolation" — the standing policy the
grilling session in that PR adopted.

## Recommendation

**Combine (C) and (A), narrowly scoped, with (D) kept as-is for genuinely out-of-scope items — and
do not make `/grilling` run automatically.** Concretely:

### 1. `.claude/skills/review-axes/PROTOCOL.md` — add a ledger as a standards source

Add one row to the "Standards sources" table (after line 51, the `spec` row):

```
| `deferred-findings` | `.claude/skills/review-axes/DEFERRED.md` — the running ledger of prior "not fixed" dispositions (below) |
```

Create `.claude/skills/review-axes/DEFERRED.md` (initially empty, or a header only) as an
append-only ledger. Each entry is one line, keyed by axis + smell + file (there's no numeric finding
ID today, and inventing one is unnecessary complexity — file path plus smell name is already
effectively unique within an axis):

```
- **{axis} / {smell}** — `{file}` — {one-line reason} — anchored in {commit-sha or PR#}
```

Add `deferred-findings` to every axis file's `standards:` frontmatter list (18 files: the 7 under
`clean-code-review/axes/`, the 8 under `ddd-clean-architecture-review/axes/`, plus `ticket-review/axes/spec.md`
— trivial one-line frontmatter edits) so `PROTOCOL.md`'s existing "load each source once per run"
step (line 53) picks it up automatically the same way it already resolves `agents:file-naming`.

Add one sentence to the brief template in "Prompt construction" (after the existing brief, line 64):
"Before reporting a finding, check it against the loaded `deferred-findings` ledger; if the same
file and smell already has an entry with a stated reason, do not re-flag it — note in your summary
that it's already anchored, in one line, instead of writing it up as a fresh finding." This is the
direct analogue of SARIF's `partialFingerprints` match or Sonar's `sonar-resolve` precedence-on-rescan
— the mechanism every tool surveyed has and this harness currently lacks.

Add one rule to "Aggregation" (after line 77): "A finding reported as anything other than **Fixed**
must get a one-line anchor (an in-code comment stating the reason) and a matching entry appended to
`review-axes/DEFERRED.md` before the run can be reported done. Findings verified as non-issues (no
defect found) need no anchor and no ledger entry — only genuine, accepted 'not fixed' dispositions
do."

### 2. `.claude/skills/implement/SKILL.md` — close the gap where "act on its findings" currently dead-ends

Replace line 13's "act on its findings" with an explicit requirement:

> Once done, run `/ticket-review` to review the work... act on its findings: fix what you can; for
> anything you don't fix, add a one-line anchor comment at the finding's site and append an entry to
> `.claude/skills/review-axes/DEFERRED.md` before committing. Ticket-review's own report is not
> "done" until every finding is either Fixed or Anchored — an unanchored "not fixed" blocks the
> commit step.

This is the actual extension point identified in step 1 of the research task: today, nothing after
"act on its findings" enforces anything, so a "not fixed" table entry is a valid terminal state.
This one line makes it not one.

### 3. `.claude/skills/spec-review/SKILL.md` — mirror the same rule at triage time

In §6 (lines 49–58), add to the Findings-issue triage instructions: a checklist item ticked
"dismissed" must, like ticket-review's disposition, get a `DEFERRED.md` entry and a code anchor
before it can be ticked — reusing the same ledger so a later `spec-review`'s isolated axes see it
too. Items "promoted" to a separate ticket (shape D, already working per #212/#216/#219) are exempt
from the anchor requirement, since the promoted issue _is_ the tracked disposition — but the
`DEFERRED.md` entry should still note the issue number, so a future pass recognizes "this is
tracked, not silently dropped" rather than re-flagging it.

### 4. `/grilling` stays manual, but gets one explicit trigger condition

Do not wire `/grilling` to run automatically inside `ticket-review` or `implement` — both PRs show a
`/grilling` session resolving _multiple_ findings in one batched, human-guided pass (6 items in
PR #220, 9 in PR #221), which is a poor fit for `ticket-review`'s stated "light... closes every
implement action" design (`ticket-review/SKILL.md` line 6) if triggered per-finding, per-run. Add
one line to `implement/SKILL.md`'s new instruction (step 2 above): "If a finding's reasoning isn't a
one-line call — it involves weighing a real tradeoff — route it through `/grilling` before writing
the anchor, rather than anchoring a guess." This codifies, rather than automates, exactly the
practice both PRs already used organically; it does not make `/grilling` a mandatory step for every
trivial single-line judgement call (e.g. PR #220's "directory names are out of scope for the naming
rule" needed no interview, just a one-line note).

### Estimated cost impact

- **Sub-agent calls: +0 in the common case.** The anchor-or-fix step happens inline in the same
  `implement`/ticket-review action that already produced the finding — no new `Agent` calls, no new
  wave. `spec-review` already spawns 16 sub-agent calls per run (`SKILL.md` §4) and `ticket-review`
  spawns however many the router selects (10 in PR #221's case, up to 16); this proposal adds zero
  to that count.
- **File loads: +1 per run.** `DEFERRED.md` is loaded once per run through the existing "load each
  source once" mechanism (`PROTOCOL.md` line 53) that already loads `agents:file-naming`,
  `adr:contexts`, etc. — negligible relative to the 10–16 sub-agent calls already made.
- **`/grilling` sessions: unchanged in frequency from current ad hoc practice** (both PRs used
  exactly one batched session each), but now **triggered by an explicit rule** ("not a one-line
  call") instead of only happening when a human remembers to ask — which is precisely what was
  missing per the problem statement.
- **What this is expected to fix:** the specific observed failure — a second, independent review
  pass re-deriving findings the first pass already weighed and accepted. With the ledger loaded and
  consulted per the new brief instruction, a second pass's isolated axes gain exactly the visibility
  SARIF's fingerprint matching and Sonar's `sonar-resolve` precedence give their respective tools:
  recognition that a finding is not new, without a human re-litigating it.

## Sources

- This repo: `.claude/skills/ticket-review/SKILL.md`, `.claude/skills/ticket-review/route.mjs`,
  `.claude/skills/spec-review/SKILL.md`, `.claude/skills/review-axes/PROTOCOL.md`,
  `.claude/skills/implement/SKILL.md`, `.claude/skills/grilling/SKILL.md`,
  `.claude/skills/clean-code-review/axes/names.md`,
  `.claude/skills/ddd-clean-architecture-review/axes/aggregates-invariants.md`,
  `docs/adr/0014-application-layer-unit-of-work-port.md`, `docs/agents/issue-tracker.md`,
  `docs/skill-perf/respond-pr-review.md`.
- `gh pr view 220 --json body,title -R open-dog-show/open-dog-show`
- `gh pr view 221 --json body,title,commits -R open-dog-show/open-dog-show`
- ESLint, "Disabling Rules": <https://eslint.org/docs/latest/use/configure/rules>
- `eslint-plugin-eslint-comments`, `require-description`:
  <https://eslint-community.github.io/eslint-plugin-eslint-comments/rules/require-description.html>
- OASIS SARIF v2.1.0 (Plus Errata 01), §3.35 (suppression object) and §3.27.17 (`partialFingerprints`):
  <https://docs.oasis-open.org/sarif/sarif/v2.1.0/sarif-v2.1.0.html>
- CodeQL CLI 2.12.0 changelog (introduces `codeql[query-id]` suppression comments):
  <https://codeql.github.com/docs/codeql-overview/codeql-changelog/codeql-cli-2.12.0/>
- CodeQL `AlertSuppression.qll` suppression-comment grammar (`github/codeql`,
  `shared/util/codeql/util/suppression/AlertSuppression.qll`)
- SonarQube Server, "Managing issues" (Accepted/False positive resolution, `sonar-resolve`, `//NOSONAR`):
  <https://docs.sonarsource.com/sonarqube-server/latest/user-guide/issues/managing/>
- golangci-lint, "False positives" (`//nolint` syntax): <https://golangci-lint.run/docs/linters/false-positives/>
- golangci-lint, linters configuration (`nolintlint` options): <https://golangci-lint.run/docs/linters/configuration/#nolintlint>
- RuboCop, "Configuration" ("Disabling Cops within Source Code"): <https://docs.rubocop.org/rubocop/configuration.html>
