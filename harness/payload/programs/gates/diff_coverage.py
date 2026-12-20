"""The diff-coverage Gate, HAR-GATE-DIFFCOV (ADR-0046): every changed Legacy line runs under a test.

A Legacy context has no Scenario ring, and changing untested code is how
behaviour breaks unnoticed. So every executable line the Diff adds or edits
in a Legacy source file must run under some test after the Diff. The Gate
runs the unit and the integration suites together with coverage of the
source files the Diff changed, so an adapter's line only an integration test
reaches counts as run, which is why the integration workflow runs it on a
Slice pull request (ADR-0032). A line no statement spans, a blank line, a
comment or a type, is not executable and never a hit. It is scoped to the
Diff by its nature, so it needs no baseline. It sees lines, not behaviour: a
changed behaviour that only older tests cover still passes.

It reads the lines the work tree changes since the Diff's base, which in a
Claim's committed tree are the Diff's own; each hit names the source file
and carries its line as the hunk. A Gate of the TypeScript Stack profile.
"""

from typing import TYPE_CHECKING

from payload.programs import git
from payload.programs.files import read_bytes
from payload.programs.gates.gate import Gate, Stage
from payload.programs.gates.hit import Rule
from payload.programs.gates.hunk import Span, read_hunk
from payload.programs.gates.source_files import decoded, is_source
from payload.programs.judgement_set.model import ContextKind
from payload.programs.typescript import profile

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence
    from pathlib import Path

    from payload.programs.gates.gate import Diff
    from payload.programs.gates.hit import Hit
    from payload.programs.suite_report import LineCoverage

ROW = "HAR-GATE-DIFFCOV"
LINE_UNRUN = Rule(ROW, "line-unrun", ROW)
RULES = (LINE_UNRUN,)
SOURCE_FOLDER = "src/"
SOURCE_SUFFIX = ".ts"
REASON = "a line this diff changes runs under no test; pin it with a characterization test"

type Runs = tuple[tuple[int, int], ...]
type Cover = Callable[[Path, Sequence[str]], Mapping[str, LineCoverage]]
"""What runs every test at a home with coverage of the given sources; each source's lines."""


def is_legacy_source(path: str) -> bool:
    """Whether a changed file is a source file the Gate judges: a TypeScript file in `src/`."""
    return path.startswith(SOURCE_FOLDER) and path.endswith(SOURCE_SUFFIX) and is_source(path)


def unrun_lines(changed: Runs, coverage: LineCoverage) -> list[int]:
    """Return each changed line a statement spans that no test ran, in order."""
    lines = (line for first, last in changed for line in range(first, last + 1))
    return [line for line in lines if line in coverage.executable and line not in coverage.ran]


def judge(
    changed: Mapping[str, Runs], coverage: Mapping[str, LineCoverage], texts: Mapping[str, str]
) -> list[Hit]:
    """Return a hit per changed executable line of each source that no test ran.

    `texts` holds each source's text, from which a hit reads its line as its hunk.
    """
    hits: list[Hit] = []
    for path in sorted(changed):
        covered = coverage.get(path)
        if covered is None:
            continue
        text = texts[path]
        hits += [
            LINE_UNRUN.hit(path, f"line {line}: {REASON}", read_hunk(text, Span(line, line)))
            for line in unrun_lines(changed[path], covered)
        ]
    return hits


def gate(*, cover: Cover = profile.line_coverage) -> Gate:
    """Return the Gate that runs every test with coverage of the sources the Diff changed.

    `cover` runs the tests at a home and returns each named source's lines. A
    Diff that changes no Legacy source has nothing to measure, and nothing is run.

    Raises:
        ToolError: from `cover`, a run that could not be measured.
        SourceFileError: a changed source is not UTF-8 text.
    """

    def run(diff: Diff) -> list[Hit]:
        changed = _changed_sources(diff)
        if not changed:
            return []
        texts = {path: _text(diff.home, path) for path in changed}
        return judge(changed, cover(diff.home, sorted(changed)), texts)

    return Gate(ROW, RULES, run, frozenset({Stage.INTEGRATION_SLICE}), context=ContextKind.LEGACY)


def _changed_sources(diff: Diff) -> dict[str, Runs]:
    """Return each Legacy source the work tree changes since the base, with its changed lines."""
    changed = git.changed_lines_since(diff.home, diff.base)
    return {path: runs for path, runs in changed.items() if is_legacy_source(path)}


def _text(home: Path, path: str) -> str:
    content = read_bytes(home / path)
    return "" if content is None else decoded(path, content)


GATE = gate()
