# Reading Notes: "The AI Agent Engineer's Guide — 60 Patterns for Building Autonomous Systems"

- **Source:** [freeCodeCamp — full book](https://www.freecodecamp.org/news/ai-agent-engineers-guide-60-patterns-for-building-autonomous-systems-book/)
- **Author:** Vahe Aslanyan (LUNARTECH)
- **Published:** 2026-08-20

This is a structural summary and pattern index, not a copy of the book. It's meant as
a navigation aid: what's in each part, and a one-line gloss of each of the 60 named
agent patterns. Read the source article for the actual explanations, trade-offs, failure
modes, and case studies — that content isn't reproduced here.

## How the book is organized

- **Chapter 0 — Should This Be an Agent at All?** A four-level ladder (static prompt →
  deterministic workflow → bounded agent → full agent) and heuristics for picking the
  right level before building anything.
- **Part I — Foundations (Ch. 1–4B):** the agent substrate (observation-action loop,
  policy vs. tool, planner), the engineer's toolkit (the five abstractions frameworks
  converge on), prompting as specification, deployment/observability/responsible
  operation, a chapter on 2025–2026 substrate shifts (long context, reasoning models,
  computer use, caching), and a chapter on the cost economics of agent patterns.
- **Part II — The Eight Capabilities (Ch. 5–12):** the core of the book. Sixty named
  agent patterns grouped under eight capabilities — Perception, Reasoning, Planning,
  Memory, Tool Use, Coordination, Learning, and Alignment. Each pattern gets a Problem /
  Why Naive Approaches Fail / Mechanism / Trade-offs / Production Failure Modes / Case
  Study treatment, plus a "Deeper Dive" appendix per chapter.
- **Part III — Composition (Ch. 12A–15):** real systems and frameworks surveyed against
  the pattern set, how to compose multi-capability agents (capability profiles, pattern
  stacks, four reference compositions), how to evaluate agentic systems, and a catalog
  of cross-cutting failure patterns (looped reasoning, tool spoofing, context
  exhaustion, goal drift, silent wrong-task success, citation fabrication,
  over-refusal).
- **Part IV — Operating Agents in Production (Ch. 16–20):** agent UX/product design,
  team roles and ownership, observability and incident response, versioning/deployment/
  rollback, and long-running autonomy (checkpointing, re-grounding, memory hygiene).
- **Appendices:** A — quick reference to all 60 patterns; B — composition decision
  cheat sheet; C — patterns deliberately excluded (too immature / duplicates /
  anti-patterns / out of scope); D — bibliography; E — glossary; F — operator dashboard
  sketches.

## The 60 patterns

Numbers match the book's "Agent N" labeling. Descriptions below are my own gloss of
what the pattern name implies, written for quick recall — not summaries of the book's
text.

### Perception (1–7) — turning raw signals into usable percepts

1. **Multimodal Grounding Agent** — ties references across text, image, audio, etc. to a shared, verifiable representation.
2. **Document Layout Agent** — recovers structure (tables, sections, reading order) from unstructured or scanned documents.
3. **Temporal Sensor-Fusion Agent** — combines multiple time-series/sensor streams into a coherent read of state over time.
4. **Anomaly-Spotter Agent** — flags out-of-distribution or suspicious signals in an incoming stream.
5. **Visual Question Decomposition Agent** — breaks a complex visual query into smaller, answerable sub-questions.
6. **Ambient Context Agent** — passively gathers and maintains background context rather than acting on explicit requests only.
7. **Schema-Inference Agent** — infers a structured schema from examples of unstructured or semi-structured input.

### Reasoning (8–15) — inferring beyond what's directly given

8. **Chain-of-Thought Auditor Agent** — checks a reasoning trace for validity rather than trusting it at face value.
9. **Counterfactual Reasoner Agent** — evaluates "what if" branches against the actual situation.
10. **Analogical Mapping Agent** — transfers a solution pattern from one domain/problem to a structurally similar one.
11. **Constraint-Satisfaction Agent** — searches for solutions that satisfy an explicit set of hard/soft constraints.
12. **Causal Graph Builder Agent** — constructs a causal (not just correlational) model of a system from data/observations.
13. **Symbolic-Neural Bridge Agent** — routes between symbolic/rule-based reasoning and neural inference where each is stronger.
14. **Probabilistic Belief Updater Agent** — updates confidence/beliefs incrementally as new evidence arrives.
15. **Self-Consistency Voter Agent** — samples multiple reasoning paths and reconciles them into one answer.

### Planning (16–22) — from goal to sequenced action

16. **Hierarchical Decomposer Agent** — breaks a high-level goal into nested sub-goals and sub-tasks.
17. **ReAct Loop Agent** — interleaves reasoning steps with tool-use actions in a single loop.
18. **Tree-of-Thought Explorer Agent** — explores multiple candidate reasoning/plan branches and prunes/selects among them.
19. **Plan-Then-Execute Agent** — separates an upfront full plan from a later execution phase, rather than interleaving them.
20. **Adaptive Replanner Agent** — revises an existing plan when execution deviates from expectations.
21. **Resource-Aware Scheduler Agent** — plans actions subject to budget, time, or resource constraints.
22. **Backward Goal-Regression Agent** — works backward from a goal state to determine the necessary preceding steps.

### Memory (23–29) — persistence across time

23. **Episodic Buffer Agent** — retains a rolling record of recent events/interactions.
24. **Semantic Memory Curator Agent** — extracts and organizes durable facts/knowledge out of raw interaction history.
25. **Working-Memory Manager Agent** — manages what stays in the active context window as the task proceeds.
26. **Forgetting-Policy Agent** — deliberately prunes or decays stored memory according to a policy.
27. **Memory-of-Self Agent** — maintains a persistent model of the agent's own state, history, and identity.
28. **Vector-Store Curator Agent** — manages embedding/retrieval store quality (dedup, freshness, relevance) over time.
29. **Persistent Identity Agent** — maintains a stable identity/persona and continuity across sessions.

### Tool Use (30–37) — reaching outside the model

30. **Tool Selector Agent** — chooses the right tool among many available ones for a given step.
31. **API-Schema Adapter Agent** — translates between the model's intent and a concrete external API's schema.
32. **Code-Execution Sandbox Agent** — writes and runs code in an isolated environment to accomplish a sub-task.
33. **Shell-Operator Agent** — issues and supervises shell/OS-level commands as part of task execution.
34. **Browser-Driver Agent** — controls a web browser to complete tasks that require interacting with live web pages.
35. **Database Query Synthesizer Agent** — turns a natural-language intent into a correct, safe database query.
36. **File-System Curator Agent** — manages reading, writing, and organizing files as part of a task.
37. **Side-Effect Auditor Agent** — tracks and reviews the real-world side effects an agent's actions have caused.

### Coordination (38–45) — many minds, one outcome

38. **Router/Dispatcher Agent** — directs incoming requests to the right downstream agent or handler.
39. **Debate Moderator Agent** — runs a structured debate between multiple agents/positions to surface the strongest answer.
40. **Consensus-Builder Agent** — reconciles multiple agents' outputs into one agreed result.
41. **Pipeline Orchestrator Agent** — sequences and supervises a multi-stage pipeline of agents/tools.
42. **Human-in-the-Loop Liaison Agent** — manages handoffs to and responses from a human reviewer/approver.
43. **Negotiation Agent** — negotiates terms or trade-offs with another agent or party on the system's behalf.
44. **Auctioneer Agent** — allocates tasks or resources among agents via a bidding/auction mechanism.
45. **Supervisor-Worker Agent** — a supervising agent delegates to and monitors subordinate worker agents.

### Learning (46–52) — becoming better at what it does

46. **Feedback Loop Agent** — incorporates outcome feedback to adjust future behavior.
47. **Reflection Agent** — critiques its own past outputs/actions to improve subsequent attempts.
48. **Skill-Library Builder Agent** — accumulates reusable skills/procedures it has learned into a callable library.
49. **Curriculum Designer Agent** — sequences training/practice tasks from easier to harder to build competence.
50. **Few-Shot Prompt Tuner Agent** — iteratively improves the few-shot examples used to steer behavior.
51. **Distillation Agent** — compresses a larger/more expensive model's behavior into a smaller, cheaper one.
52. **Active Learner Agent** — selects which examples/cases to seek feedback or labels on, rather than sampling randomly.

### Alignment (53–60) — behaving by design, not by accident

53. **Constitution-Bound Agent** — operates under an explicit written set of governing rules/principles.
54. **Refusal-Calibrator Agent** — tunes when the agent should refuse or defer versus act.
55. **Provenance Tracker Agent** — records the origin and lineage of claims, data, and generated content.
56. **Red-Team Auditor Agent** — proactively probes the system for adversarial failures before deployment.
57. **Privacy-Preserving Agent** — operates under explicit constraints to protect sensitive/personal data.
58. **Explainer Agent** — produces human-understandable explanations of the system's decisions/actions.
59. **Drift-Detector Agent** — monitors for behavioral or output drift from an established baseline over time.
60. **Off-Switch-Compatible Agent** — is designed to accept interruption/shutdown without resisting or working around it.

## Notes

- Chapters 5–12 each end with a "Deeper Dives" section revisiting every pattern in that
  chapter in more depth — not indexed separately above.
- Appendix C is worth reading directly: it lists patterns the author deliberately left
  out and why (too immature, duplicative, anti-patterns, out of scope, or not yet
  proven).
- For the actual mechanisms, trade-offs, production failure modes, and case studies
  behind each pattern, go to the source article linked above.
