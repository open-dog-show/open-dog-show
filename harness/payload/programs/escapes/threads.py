"""The Copilot thread reader (HAR-SELF-02, ADR-0034): each thread a Candidate for the Verifier.

A Copilot review thread on a merged pull request may be a defect the
Ticket review missed or a remark of taste, so no thread is an Escape by
itself, nor is one whose lines changed before the merge. The reader takes
each thread Copilot opened after the review closed, the time of CI's last
review comment on the pull request, and no later than thirty days after the
merge, with its path, line, author and whether it is outdated, and hands it
to the review's definite-defect Verifier under the review's own bar: a
definite defect or a quoted rule broken. The prompt holds the thread, the
lines it is on as the commit it was made on holds them, the rules the review
offered for the merged diff and what the change is for. The thread the
Verifier proves, naming a row the judgement set or the target's rule files
hold, is an Escape of each ticket the pull request closes, its verdict rung
3; a thread disproved, unproven or unreadable is said and left. Where the
human takes the Verifier's role, every thread is left to the human.
"""

from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from jinja2 import Environment, FileSystemLoader, StrictUndefined

from payload.programs import git
from payload.programs.escapes.escape import Escape, Source, inside_window
from payload.programs.escapes.reading import Attributed
from payload.programs.escapes.sources import Found, merged_of
from payload.programs.gates.gate import Diff
from payload.programs.headless.answer import AnswerInvalidError, json_answer
from payload.programs.headless.claude import ToollessClaudeCli
from payload.programs.headless.step import ask
from payload.programs.judgement_set.model import DATA, ReviewClass, load_judgement_set
from payload.programs.model_assignment import checking_model
from payload.programs.review.findings import Verdict
from payload.programs.review.prompts import TEMPLATES as REVIEW_TEMPLATES
from payload.programs.review.sources import Given, read_inputs
from payload.programs.runner.counter import CI_AUTHOR, parse_record
from payload.programs.schemas import Definition

if TYPE_CHECKING:
    from collections.abc import Collection, Sequence

    from payload.programs.escapes.escape import Merged
    from payload.programs.github import Comment, GitHub, PullRequest, ReviewThread
    from payload.programs.headless.claude import Headless
    from payload.programs.review.inputs import ReviewInputs

TEMPLATES = Path(__file__).parent / "prompts"
COPILOT = frozenset(
    {"Copilot", "copilot-pull-request-reviewer", "copilot-pull-request-reviewer[bot]"}
)
VERIFIER_KEY = f"review.{ReviewClass.DEFECT.value}.verifier"
VERDICT = Definition("thread-verdict.schema.json", "verdict")
BY_VERIFIER = "the Verifier"
# The row of a verdict the Verifier's answer leaves unreadable: the schema's row for no proof.
NO_ROW = "none"
# Lines of the file shown on each side of the thread's line, or from the top for a whole file.
AROUND = 8
COMMIT_LENGTH = 40


@dataclass(frozen=True)
class ThreadVerdict:
    """What the Verifier found of a thread: its verdict, the row it names, and its proof."""

    verdict: Verdict
    row: str
    proof: str


@dataclass(frozen=True)
class Judged:
    """A thread, the Verifier's verdict on it, and the commit it was made on."""

    thread: ReviewThread
    verdict: ThreadVerdict
    found_at: str


def review_closed_at(comments: Sequence[Comment]) -> str | None:
    """Return when CI last posted a review's Claim on the pull request; None if it never did."""
    stamps = [
        comment.at
        for comment in comments
        if comment.author == CI_AUTHOR
        and (record := parse_record(comment.body)) is not None
        and record.review
    ]
    return max(stamps, default=None)


def after_review(
    threads: Sequence[ReviewThread], closed_at: str, merged_at: str
) -> tuple[ReviewThread, ...]:
    """Return each Copilot thread opened after the review closed and within the merge's window."""
    return tuple(
        thread
        for thread in threads
        if thread.author in COPILOT
        and thread.at > closed_at
        and (thread.at <= merged_at or inside_window(merged_at, thread.at))
    )


def numbered(source: bytes | None, line: int | None) -> tuple[str, ...]:
    """Return the file's lines around `line`, each with its number; from the top with no line."""
    if source is None:
        return ()
    lines = source.decode("utf-8", errors="replace").splitlines()
    first = 1 if line is None else max(1, line - AROUND)
    last = 2 * AROUND + 1 if line is None else line + AROUND
    return tuple(f"{at:>4}  {lines[at - 1]}" for at in range(first, min(last, len(lines)) + 1))


def thread_prompt(thread: ReviewThread, inputs: ReviewInputs, lines: Sequence[str]) -> str:
    """Return the prompt that asks the Verifier whether the thread stands, from these alone."""
    templates = Environment(
        loader=FileSystemLoader([TEMPLATES, REVIEW_TEMPLATES]),
        undefined=StrictUndefined,
        keep_trailing_newline=True,
        trim_blocks=True,
        lstrip_blocks=True,
        autoescape=False,  # noqa: S701 - renders a Markdown prompt, not HTML, so nothing is escaped
    )
    rules = [
        *inputs.rules[ReviewClass.COMPLIANCE],
        *inputs.rules[ReviewClass.DEFECT],
    ]
    view = {
        "context": inputs.context,
        "thread": thread,
        "lines": lines,
        "rules": rules,
        "intent": inputs.intent,
    }
    return templates.get_template("thread.md.j2").render(view)


def read_thread_verdict(text: str) -> ThreadVerdict:
    """Return the Verifier's verdict on a thread.

    Raises:
        AnswerInvalidError: the answer is no verdict object.
    """
    document = json_answer(text, VERDICT, "the thread Verifier's answer")
    return ThreadVerdict(Verdict(document["verdict"]), document["row"], document["proof"])


def carrier_of(row: str, compliance: Collection[str]) -> str:
    """Return the Review class that should have caught a break of `row`: compliance or defect."""
    return (ReviewClass.COMPLIANCE if row in compliance else ReviewClass.DEFECT).value


def known_rows(inputs: ReviewInputs) -> frozenset[str]:
    """Return every row a proved thread may name: the judgement set's, and the rules offered."""
    catalogue = {row.id for row in load_judgement_set(DATA).catalogue()}
    offered = {line.row for review in ReviewClass for line in inputs.rules[review]}
    return frozenset(catalogue | offered)


@dataclass(frozen=True)
class Verifying:
    """One pull request's threads at the Verifier: its inputs, the model and the port."""

    home: Path
    pull: PullRequest
    inputs: ReviewInputs
    verifier: str
    headless: Headless

    def judged(self, thread: ReviewThread) -> Judged:
        """Return the thread with the Verifier's verdict on it and the commit it was made on."""
        at = self.found_at(thread)
        lines = numbered(git.show_optional(self.home, at, thread.path), thread.line)
        text = ask(self.headless, self.verifier, thread_prompt(thread, self.inputs, lines)).text
        try:
            verdict = read_thread_verdict(text)
        except AnswerInvalidError as invalid:
            verdict = ThreadVerdict(Verdict.UNPROVEN, NO_ROW, f"no readable verdict: {invalid}")
        return Judged(thread, verdict, at)

    def found_at(self, thread: ReviewThread) -> str:
        """Return the commit the thread was made on, or the merge where the read does not say."""
        commit = thread.commit
        if len(commit) == COMMIT_LENGTH and git.resolves(self.home, commit):
            return commit
        return self.pull.merge_commit


@dataclass(frozen=True)
class ThreadReader:
    """The reader of a merged pull request's threads: the home, the port and the Verifier's port.

    `headless` is None for the port on the real Claude Code.
    """

    home: Path
    github: GitHub
    headless: Headless | None = None

    def read(self, number: int) -> Found:
        """Return an Escape per ticket the pull request closes per thread the Verifier upholds."""
        github = self.github
        pull = github.pull_request(number)
        if not pull.merge_commit:
            return Found(said=(f"#{number} has not merged; its threads are read once it merges",))
        closed_at = review_closed_at(github.comments(number))
        if closed_at is None:
            return Found(said=(f"#{number} has no Ticket review, so no thread escaped one",))
        threads = after_review(github.review_threads(number), closed_at, pull.merged_at)
        verifier = checking_model(self.home, VERIFIER_KEY)
        if not threads or verifier is None:
            held = "is left to the human Verifier" if threads else "was opened after the review"
            return Found(said=(f"#{number}: {len(threads)} Copilot threads; none {held}",))
        verifying = self.verifying(pull, verifier)
        judged = [verifying.judged(thread) for thread in threads]
        inputs = verifying.inputs
        offered = Offered(known_rows(inputs), frozenset(inputs.rows(ReviewClass.COMPLIANCE)))
        return verified(judged, offered, self.tickets(pull))

    def tickets(self, pull: PullRequest) -> tuple[Merged, ...]:
        """Return each ticket the pull request closes, as merged."""
        issues = [self.github.read_issue(ticket) for ticket in pull.tickets]
        return merged_of(self.home, self.github, issues)

    def verifying(self, pull: PullRequest, verifier: str) -> Verifying:
        """Return the pull request's threads at `verifier`, over the inputs of its merged diff."""
        home = self.home
        text = "\n\n".join(issue.body for issue in map(self.github.read_issue, pull.tickets))
        diff = Diff(home, git.first_parent(home, pull.merge_commit), pull.merge_commit)
        inputs = read_inputs(diff, Given(text or f"#{pull.number}"), scripts=())
        return Verifying(home, pull, inputs, verifier, self.headless or ToollessClaudeCli(home))


@dataclass(frozen=True)
class Offered:
    """The rows a proved thread may name, and those of them the compliance class carries."""

    rows: frozenset[str]
    compliance: frozenset[str]


def verified(judged: Sequence[Judged], offered: Offered, tickets: Sequence[Merged]) -> Found:
    """Return the Escapes of each thread the Verifier proved, and what it said of the rest.

    A proved thread is an Escape of each ticket when its row is offered; its
    carrier is the compliance class when that class carries its row.
    """
    found: list[Attributed] = []
    said: list[str] = []
    for each in judged:
        thread, verdict = each.thread, each.verdict
        where = f"{thread.path}:{thread.line or '-'}"
        if verdict.verdict is not Verdict.PROVED:
            said.append(f"thread on {where} {verdict.verdict.value}: {verdict.proof}")
        elif verdict.row not in offered.rows:
            said.append(f"thread on {where} proved on {verdict.row}, a row no rule holds: left")
        else:
            carrier = carrier_of(verdict.row, offered.compliance)
            found += [Attributed(_escape(each, carrier, t.ticket), t) for t in tickets]
    return Found(tuple(found), tuple(said))


def _escape(judged: Judged, carrier: str, ticket: int) -> Escape:
    thread = judged.thread
    return Escape(
        ticket=ticket,
        source=Source.COPILOT_THREAD,
        row=judged.verdict.row,
        carrier=carrier,
        file=thread.path,
        line=thread.line,
        attributor=BY_VERIFIER,
        found_at=judged.found_at,
    )
