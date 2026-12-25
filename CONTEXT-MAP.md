# Context Map

The domain of the open-source conformation dog-show platform, split into bounded contexts. Per-context terms live (for now) as sections in [`CONTEXT.md`](./CONTEXT.md); they will move to `src/<context>/CONTEXT.md` when code lands. Architectural rationale is in [ADR-0002](./docs/adr/0002-bounded-contexts-and-event-driven-integration.md); the ruleset mechanism is in [ADR-0001](./docs/adr/0001-kennel-club-rulesets-as-data-first-policies.md).

## Contexts

| Context                     | Class      | Responsibility                                                                                                                                                                      |
| --------------------------- | ---------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| **Rulesets**                | Core       | Owns the rule vocabulary and the `Effective Ruleset` (data + the policy ports from ADR-0001 + catalogue-publication rules). The upstream Published Language.                        |
| **Entries & Registration**  | Core       | Dog identity (incl. owner-asserted `Title`s), exhibitor-side people, and the online-entry loop (entry, open/close, extras).                                                         |
| **Judging & Results**       | Core       | Per-Show ring outcomes: grades, placements, awards.                                                                                                                                 |
| **Show Organisation**       | Supporting | Club + Show Secretary set up Shows, classes, and rings. Upstream to Entries, Judging, and Catalogue.                                                                                |
| **Catalogue & Publishing**  | Supporting | Catalogue (produced after entries close, published under ruleset timing rules) and results publication (live or post-show).                                                         |
| **Payments**                | Generic    | Entry-fee collection. Behind an anticorruption layer to an external payment provider.                                                                                               |
| **Identity & Access**       | Generic    | User accounts, login, permissions. Behind an anticorruption layer to an external identity provider.                                                                                 |
| **Platform Administration** | Supporting | Platform operator's back office: club onboarding, the `Ruleset Catalog` (installed rulesets + their layer editions), and global config. Upstream to Show Organisation and Rulesets. |
| **Membership**              | _(Fog)_    | Parked add-on; not required to enter. No model yet.                                                                                                                                 |

## Relationships

Integration is via **domain events + reference-by-ID** — contexts never share mutable entities; they emit facts and reference each other by id (see ADR-0002).

- **Rulesets → Show Organisation**: **Published Language / Conformist.** Show Organisation conforms to the `Effective Ruleset` shapes and policy-port interfaces Rulesets publishes; Rulesets never depends on it.
- **Rulesets → Entries & Registration**: **Published Language / Conformist.** Entries & Registration conforms to the `Effective Ruleset` shapes and policy-port interfaces Rulesets publishes; Rulesets never depends on it.
- **Rulesets → Judging & Results**: **Published Language / Conformist.** Judging & Results conforms to the `Effective Ruleset` shapes and policy-port interfaces Rulesets publishes; Rulesets never depends on it.
- **Rulesets → Catalogue & Publishing**: **Published Language / Conformist.** Catalogue & Publishing conforms to the `Effective Ruleset` shapes and policy-port interfaces Rulesets publishes; Rulesets never depends on it.
- **Show Organisation → Entries & Registration**: upstream/downstream. A Show (with its pinned `Effective Ruleset` and classes) must exist before entries open. Emits `ShowOpened`, and `EntriesClosed` when its closing moment passes — Show Organisation is its only emitter.
- **Show Organisation → Judging & Results**: rings and the Show's schedule are needed before judging.
- **Show Organisation → Catalogue & Publishing**: the Catalogue and the results are published per Show.
- **Entries & Registration → Payments**: `Entry` requests fee collection; Payments (ACL to provider) emits `EntryPaid` / `PaymentFailed`.
- **Entries & Registration → Judging & Results**: on `EntriesClosed`, the closed Entries become the judging schedule, handed on as a fact of its own (named in its Design storm); Judging consumes it.
- **Judging & Results → Catalogue & Publishing**: ring results drive results publication. Emits `ClassJudged`, `AwardGranted`; Catalogue publishes live or post-show.
- **Entries & Registration → Catalogue & Publishing**: closed entries drive catalogue generation (ruleset-timed publication).
- **Identity & Access → Show Organisation**: **ACL.** Provides authenticated `User`s and `Role Grant`s; Show Organisation's ACL adapter translates them into its own identity type (e.g. `AuthenticatedShowSecretary`).
- **Identity & Access → Entries & Registration**: **ACL.** Provides authenticated `User`s and `Role Grant`s; Entries & Registration's ACL adapter translates them into its own identity type.
- **Identity & Access → Judging & Results**: **ACL.** Provides authenticated `User`s and `Role Grant`s; Judging & Results's ACL adapter translates them into its own identity type.
- **Identity & Access → Platform Administration**: **ACL.** Provides authenticated `User`s and `Role Grant`s; Platform Administration's ACL adapter translates them into its own identity type.
- **Platform Administration → Show Organisation**: onboards/provisions Clubs. Emits `ClubOnboarded`.
- **Platform Administration → Rulesets**: curates the `Ruleset Catalog` (which rulesets and Ruleset Layer Editions are available); Rulesets draws on it when resolving a Show's `Effective Ruleset`.

Exhibitor is the default capability of any Active User and requires no Role Grant.

**Titles are not a context** — a `Title` is owner-asserted data on the Dog (Entries & Registration); the platform never computes or confirms Titles (authoritative confirmation is external, NCO/FCI).

```mermaid
flowchart TD
  RS[Rulesets<br/>core / published language]
  IAM[Identity & Access<br/>generic / ACL]
  SO[Show Organisation<br/>supporting]
  EN[Entries & Registration<br/>core]
  JR[Judging & Results<br/>core]
  CP[Catalogue & Publishing<br/>supporting]
  PAY[Payments<br/>generic / ACL]
  PA[Platform Administration<br/>supporting]

  PA --> SO
  PA --> RS
  IAM --> PA
  RS --> SO
  RS --> EN
  RS --> JR
  RS --> CP
  IAM --> SO
  IAM --> EN
  IAM --> JR
  SO --> EN
  SO --> JR
  SO --> CP
  EN --> PAY
  EN --> JR
  EN --> CP
  JR --> CP
```
