"""The TypeScript Stack profile's commands: the pinned tools, run as commands and read.

Every subprocess the TypeScript stack needs sits here (ADR-0048, ADR-0054): the
install of the pins in `pins/`, the formatter the Emitter finishes with and
its check, which the pre-push hook runs over the files a push changed, the
coverage run the Generator core reads its served lists from, the type
check and test run of the Scenario ring, which is the unit suite, its
per-file results, shuffled by a Claim's seed, which HAR-GATE-SCEN and
HAR-GATE-TESTCOUNT read, the branches of the Fill files the Scenario tests
alone leave unrun, which HAR-GATE-COVER reads, the run
of every Contract test, both halves, which HAR-GATE-CONTRACT reads, the
compiler options the type checker resolves, which HAR-GATE-TSCONFIG reads,
the type check of a probed tree, whose unassignable lines HAR-GATE-EXHAUST
reads, every error a type check reports, each by file, line and code,
the type-aware lint under the safeties config, whose report
HAR-GATE-SAFETIES reads, the lines the generated tests run and the
mutants StrykerJS plants in the Fill files, which the Mutation signal
reads, and the build of the instance's entry point and the run of one
Journey test against it, which HAR-GATE-JOURNEY reads. The tools
are the Payload's own, installed from the pins into the Payload's project,
`harness/` on a target, and run from there against the home each command is
given, never from a target's toolchain (ADR-0086). The home's code resolves
its own dependencies; a test's import of Vitest resolves to the Vitest that
runs it, and a tree the Payload lays out itself borrows the Payload's installed
packages (`lend_tools`).
"""

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from payload.programs.gates.hunk import Span
from payload.programs.mutation_tool import Mutant, MutantStatus, MutationScope
from payload.programs.suite_report import (
    FileResult,
    LineCoverage,
    Outcome,
    Status,
    UncoveredBranch,
)
from payload.programs.typescript.layout import (
    CONTRACT_MARK,
    INTEGRATION_SUFFIX,
    JOURNEY_SUFFIX,
    SCENARIO_SUFFIX,
)

if TYPE_CHECKING:
    from collections.abc import Callable, Iterator, Mapping, Sequence

PINS = Path(__file__).parent / "pins"
# The Payload's own project, `harness/` here and on a target: its pinned tools are installed there.
PAYLOAD_PROJECT = Path(__file__).resolve().parents[3]
# The mark an install leaves: the digest of the lockfile it installed, so a second one is skipped.
INSTALLED_PINS = "node_modules/.harness-pins"
# A real adapter's tests, its Contract test half among them, are the integration suite's alone.
INTEGRATION_TESTS = f"**/*{INTEGRATION_SUFFIX}"
# A Journey test runs against a started instance alone (`run_journey_test`).
JOURNEY_TESTS = f"**/*{JOURNEY_SUFFIX}"
# Neither suite of the integration workflow is the unit suite's.
NOT_UNIT = ("--exclude", INTEGRATION_TESTS, "--exclude", JOURNEY_TESTS)
# A runner filter: every file holding a Contract test, both halves, names the mark.
CONTRACT_TESTS = CONTRACT_MARK
STATUSES: Mapping[str, Status] = MappingProxyType(
    {"passed": Status.PASSED, "failed": Status.FAILED}
)
# tsc's plain diagnostics: `src/a.ts(12,5): error TS2322: ...`, or `error TS5083: ...` at no file.
DIAGNOSTIC = re.compile(r"^(?P<path>.+?)\((?P<line>\d+),(?P<column>\d+)\): error TS(?P<code>\d+):")
UNLOCATED = re.compile(r"^error TS\d+:")
UNASSIGNABLE = 2322
CONFIGURATION_ERRORS = 5
NO_INPUTS = 18003
ESLINT = "node_modules/eslint/bin/eslint.js"
# The safeties config is Payload config, JSON a target cannot loosen; ESLint loads a config only
# as a module, so each run writes it as one. The parser and the plugin are named on the command
# line, since a module's objects are not JSON.
SAFETIES_CONFIG = PINS / "safeties.eslint.json"
ESLINT_CONFIG = "eslint.config.mjs"
# The characters of file paths one ESLint run is given, well inside Windows' 32,767 a command.
PATH_BUDGET = 24_000
# ESLint's severities, as its JSON report writes them.
WARNING, ERROR = 1, 2
PRETTIER = "node_modules/prettier/bin/prettier.cjs"
TSC = "node_modules/typescript/bin/tsc"
VITEST = "node_modules/vitest/vitest.mjs"
STRYKER = "node_modules/@stryker-mutator/core/bin/stryker.js"
STRYKER_CONFIG = "stryker.config.json"
KILLING_CONFIG = "killing.config.mjs"
MUTATION_REPORT = "mutation.json"
# A timed-out run is a kill, so the bound is wide: a mutant that loops still ends, and a
# run slowed by a busy runner is not taken for one.
MUTANT_TIMEOUT_MS = 60_000
MUTANT_STATUSES: Mapping[str, MutantStatus] = MappingProxyType(
    {
        "Killed": MutantStatus.KILLED,
        "Timeout": MutantStatus.TIMED_OUT,
        "Survived": MutantStatus.SURVIVED,
        "CompileError": MutantStatus.INVALID,
        "RuntimeError": MutantStatus.INVALID,
        "NoCoverage": MutantStatus.NOT_RUN,
        "Ignored": MutantStatus.NOT_RUN,
    }
)


class ToolError(Exception):
    """A tool could not run or did not report; the message names the tool and its output."""


@dataclass(frozen=True)
class ToolRun:
    """One tool's verdict: whether it passed, and what it printed."""

    passed: bool
    output: str


@dataclass(frozen=True)
class LintMessage:
    """One report of ESLint's on a file: its rule, what it says, and the lines it spans.

    `rule` is None for a report of ESLint's own, a parse failure or a comment
    the config makes ineffective; `line` is None for one on the whole file.
    `severity` is ESLint's, `ERROR` or `WARNING`, as the config rates the rule.
    """

    rule: str | None
    message: str
    line: int | None
    end_line: int | None
    fatal: bool
    severity: int = 2


@dataclass(frozen=True)
class LintedFile:
    """A file ESLint reported on, from the root, and every report it made there."""

    path: str
    messages: tuple[LintMessage, ...]


@dataclass(frozen=True)
class Diagnostic:
    """One error tsc reports: its file, from the root, its line and its code, 2322 for TS2322."""

    path: str
    line: int
    code: int


@dataclass(frozen=True)
class RingCounts:
    """A Scenario ring's counts, read from the test runner's report.

    A test file that fails to load counts in `failed_files`, not in `failed`.
    """

    passed: int
    failed: int
    skipped: int
    failed_files: int
    output: str


def install(project: Path = PAYLOAD_PROJECT) -> ToolRun:
    """Install the pinned tools into `project/node_modules` from the pins' lockfile.

    `project` is the Payload's own, the one every command runs its tools from;
    a test may name another. The pins' manifest and lockfile are copied there
    first, so the install never reads a target's own. A project the same pins
    were installed in already is left as it is (`pins_installed`), so every
    program that needs the tools may install them first.
    """
    lock = (PINS / "package-lock.json").read_bytes()
    if pins_installed(project, lock):
        return ToolRun(passed=True, output="the pinned tools are installed already\n")
    for name in ("package.json", "package-lock.json"):
        shutil.copyfile(PINS / name, project / name)
    npm = shutil.which("npm")
    if npm is None:
        msg = "npm is not on PATH; the TypeScript Stack profile needs Node 22.13 or later"
        raise ToolError(msg)
    run = _run([npm, "ci", "--ignore-scripts", "--no-audit", "--no-fund"], project)
    if run.passed:
        (project / INSTALLED_PINS).write_text(_digest(lock), encoding="utf-8")
    return run


def pins_installed(project: Path, lock: bytes) -> bool:
    """Whether `project`'s `node_modules` was installed from the lockfile `lock`, by its mark."""
    mark = project / INSTALLED_PINS
    return mark.is_file() and mark.read_text(encoding="utf-8") == _digest(lock)


def _digest(content: bytes) -> str:
    return hashlib.sha256(content).hexdigest()


def lend_tools(tree: Path, project: Path = PAYLOAD_PROJECT) -> None:
    """Let a tree the Payload lays out itself resolve its packages from `project`'s installed ones.

    A tree with no dependencies of its own, the reference model's among them,
    gets a link `node_modules` to the project's, so tsc finds the pinned
    types and ESLint's type-aware rules see them, and a `package.json` that
    makes its sources ES modules, unless it has one. Removing the tree removes
    the link alone, never what it points to.
    """
    manifest = tree / "package.json"
    if not manifest.exists():
        manifest.write_text('{"private": true, "type": "module"}\n', encoding="utf-8", newline="\n")
    link = tree / "node_modules"
    if not (link.exists() or link.is_symlink() or link.is_junction()):
        _link_folder(link, project / "node_modules")


def _link_folder(link: Path, target: Path) -> None:
    """Link the folder `link` to `target`: a junction on Windows, which needs no privilege."""
    if sys.platform == "win32":
        import _winapi  # noqa: PLC0415 - Windows alone has it

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


@dataclass(frozen=True)
class PrettierFormatter:
    """The Emitter's formatter: the pinned Prettier, in the Payload's project, and its config."""

    def format(self, files: Mapping[str, str]) -> dict[str, str]:
        """Return every file formatted by Prettier, keyed by the same paths.

        Raises:
            ToolError: Prettier failed, typically on a file it cannot parse.
        """
        with tempfile.TemporaryDirectory() as scratch:
            root = Path(scratch)
            for path, text in files.items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(text.encode("utf-8"))
            config = str(PINS / "prettier.config.json")
            arguments = ["--config", config, "--no-editorconfig", "--log-level", "warn", "--write"]
            run = _node([PRETTIER, *arguments, "."], cwd=root)
            if not run.passed:
                msg = f"prettier failed:\n{run.output}"
                raise ToolError(msg)
            return {path: (root / path).read_bytes().decode("utf-8") for path in files}


def run_by_title(home: str, project: str) -> str:
    """Return how the implement run runs the generated tests whose full name holds a title.

    The run works at the repository's root: `home` is the context's home from
    there, `.` at the root, and `project` the Payload's project, so it runs the
    Payload's pinned Vitest over the home.
    """
    return f"npx --prefix {project} vitest run --root {home} -t"


def run_by_title_rule(project: str) -> str:
    """Return the permission rule that lets a headless run use `run_by_title`."""
    return f"Bash(npx --prefix {project} vitest:*)"


def format_checked(path: str) -> bool:
    """Whether the format check covers `path`: a TypeScript source, as the Emitter formats each."""
    return path.endswith(".ts")


def format_check(project: Path, files: Sequence[str]) -> ToolRun:
    """Check that the pinned Prettier, on the Emitter's config, would leave `files` unchanged.

    Files are checked in batches that fit on one command line; the run passes
    when every batch does, and passes when `files` is empty.
    """
    config = str(PINS / "prettier.config.json")
    arguments = ["--config", config, "--no-editorconfig", "--log-level", "warn", "--check"]
    runs = [
        _node([PRETTIER, *arguments, *batch], cwd=project) for batch in batches(files, PATH_BUDGET)
    ]
    return ToolRun(all(run.passed for run in runs), "".join(run.output for run in runs))


@dataclass(frozen=True)
class TypeScriptProfile:
    """The Stack profile's commands the Generator core calls, run over trees laid in `project`."""

    project: Path

    def executed_files(
        self, tree: Mapping[str, bytes], tests: Sequence[str]
    ) -> dict[str, frozenset[str]]:
        """Run each test file of `tree` alone under V8 coverage; return the files each ran code of.

        The tree is laid in a scratch folder inside `project`, so its imports
        resolve against the packages the project's tree resolves. A test that fails still
        reports what it executed, which is all the core reads.

        Raises:
            ToolError: the test runner wrote no coverage report for a test file, or one
                not in Istanbul's shape over the scratch folder.
        """
        with self._laid(tree) as root, tempfile.TemporaryDirectory() as reports:
            return {
                test: self._executed_by(root, test, Path(reports) / str(number))
                for number, test in enumerate(tests)
            }

    def type_checks(self, tree: Mapping[str, bytes]) -> bool:
        """Type-check `tree` whole under the project's `tsconfig.json`; whether tsc passes."""
        with self._laid(tree) as root:
            shutil.copyfile(self.project / "tsconfig.json", root / "tsconfig.json")
            return typecheck_at(root).passed

    def unassignable_lines(self, tree: Mapping[str, bytes]) -> frozenset[tuple[str, int]]:
        """Type-check `tree` whole; return each file and line where a value is not assignable.

        The tree is checked under the project's `tsconfig.json`, and a line is
        one tsc reports TS2322 at, its file from the root.

        Raises:
            ToolError: tsc could not read the configuration or found no input.
        """
        with self._laid(tree) as root:
            shutil.copyfile(self.project / "tsconfig.json", root / "tsconfig.json")
            run = _node([TSC, "--noEmit", "--pretty", "false", "-p", "."], cwd=root)
            return read_unassignable(run, root)

    def failing_tests(self, tree: Mapping[str, bytes], tests: Sequence[str]) -> frozenset[str]:
        """Run the test files `tests` of `tree` once; return each one that failed, from the root.

        Raises:
            ToolError: the test runner wrote no report.
        """
        with self._laid(tree) as root, tempfile.TemporaryDirectory() as scratch:
            report = Path(scratch) / "report.json"
            arguments = [VITEST, "run", *tests, "--reporter=json", f"--outputFile.json={report}"]
            run = _node(arguments, cwd=root)
            if not report.exists():
                msg = f"vitest wrote no report:\n{run.output}"
                raise ToolError(msg)
            return read_failing(json.loads(report.read_text(encoding="utf-8")), root)

    @contextmanager
    def _laid(self, tree: Mapping[str, bytes]) -> Iterator[Path]:
        """Lay `tree` in a scratch folder inside the project, so its imports resolve there."""
        with tempfile.TemporaryDirectory(dir=self.project, prefix=".harness-run-") as scratch:
            root = Path(scratch)
            for path, content in tree.items():
                (root / path).parent.mkdir(parents=True, exist_ok=True)
                (root / path).write_bytes(content)
            yield root

    def _executed_by(self, root: Path, test: str, reports: Path) -> frozenset[str]:
        coverage = [
            "--coverage.enabled",
            "--coverage.provider=v8",
            "--coverage.reporter=json",
            "--coverage.reportOnFailure",
            f"--coverage.reportsDirectory={reports}",
        ]
        run = _node([VITEST, "run", test, *coverage], cwd=root)
        report = reports / "coverage-final.json"
        if not report.exists():
            msg = f"vitest wrote no coverage report for {test}:\n{run.output}"
            raise ToolError(msg)
        try:
            return read_executed(json.loads(report.read_text(encoding="utf-8")), root)
        except (KeyError, ValueError) as unreadable:
            msg = f"vitest's coverage report for {test} is unreadable: {unreadable!r}"
            raise ToolError(msg) from unreadable


def read_executed(coverage: Mapping[str, Any], root: Path) -> frozenset[str]:
    """Return each file of an Istanbul coverage report one of whose functions ran, from `root`.

    A statement count is not enough: importing a module runs its top-level
    statements, and a Fill file only counts as executed once its code is called.
    """
    return frozenset(
        from_root(path, root)
        for path, counts in coverage.items()
        if any(hits > 0 for hits in counts["f"].values())
    )


def lint(project: Path, files: Sequence[str]) -> tuple[LintedFile, ...]:
    """Lint `files` of `project` under the safeties config, type-aware against its tsconfig.

    The pinned ESLint runs at `project` on the config it is given, written as
    a module in a scratch folder (`safeties_module`), and looks up no other, so
    the target's ESLint config does not loosen it; the config's `noInlineConfig`
    makes an inline comment ineffective and reports it. Files are linted in
    batches that fit on one command line. Returns each file ESLint reported on.

    Raises:
        ToolError: ESLint wrote no report, or one not in its JSON shape.
    """
    with tempfile.TemporaryDirectory() as scratch:
        safeties = SAFETIES_CONFIG.read_text(encoding="utf-8")
        config = Path(scratch) / ESLINT_CONFIG
        module = safeties_module(safeties, PAYLOAD_PROJECT)
        config.write_text(module, encoding="utf-8", newline="\n")
        return _batched(project, files, ["-c", str(config)])


def safeties_module(safeties: str, tools: Path) -> str:
    """Return the safeties config as an ESLint config module, its parser loaded from `tools`.

    The TypeScript parser and its rules come from the pinned typescript-eslint
    installed in the project `tools`, by its absolute path, so a home whose
    package manager does not hoist them, or that has none, lints the same.
    """
    manifest = (tools / "package.json").as_posix()
    typed = (
        '{ files: ["**/*.ts"], languageOptions: { parser: tseslint.parser },'
        ' plugins: { "@typescript-eslint": tseslint.plugin } }'
    )
    return (
        'import { createRequire } from "node:module";\n'
        'import { pathToFileURL } from "node:url";\n'
        f"const required = createRequire({json.dumps(manifest)});\n"
        'const entry = pathToFileURL(required.resolve("typescript-eslint")).href;\n'
        "const { default: tseslint } = await import(entry);\n"
        f"const typed = {typed};\n"
        f"export default [typed, ...{safeties.strip()}];\n"
    )


def lint_own(project: Path, files: Sequence[str]) -> tuple[LintedFile, ...]:
    """Lint `files` of `project` on the target's own ESLint config, as its developers do.

    The pinned ESLint runs at `project` and finds the config there itself,
    so what it reports, and how severe, is the target's to set. Returns each
    file ESLint reported on.

    Raises:
        ToolError: ESLint wrote no report, or one not in its JSON shape.
    """
    return _batched(project, files, ())


def _batched(project: Path, files: Sequence[str], options: Sequence[str]) -> tuple[LintedFile, ...]:
    """Lint `files` in batches that fit on one command line, each with `options`."""
    return tuple(
        linted
        for batch in batches(files, PATH_BUDGET)
        for linted in _linted(project, batch, options)
    )


def _linted(project: Path, files: Sequence[str], options: Sequence[str]) -> list[LintedFile]:
    """Lint one batch with `options`, its report written to a scratch folder of its own."""
    with tempfile.TemporaryDirectory() as scratch:
        return _report(project, Path(scratch) / "report.json", [*options, "--", *files])


def _report(project: Path, report: Path, arguments: Sequence[str]) -> list[LintedFile]:
    """Run ESLint with `arguments`, its JSON report written to `report`; return what it says."""
    arguments = ["--format", "json", "-o", str(report), *arguments]
    run = _node([ESLINT, *arguments], cwd=project)
    if not report.exists():
        msg = f"eslint wrote no report:\n{run.output}"
        raise ToolError(msg)
    try:
        return read_lint_report(json.loads(report.read_text(encoding="utf-8")), project)
    except (KeyError, TypeError, ValueError) as unreadable:
        msg = f"eslint's report is unreadable: {unreadable!r}\n{run.output}"
        raise ToolError(msg) from unreadable


def batches(paths: Sequence[str], budget: int) -> list[list[str]]:
    """Return `paths` in order, in batches whose paths take at most `budget` characters.

    A path is counted with the space that separates it; one longer than the
    budget is a batch of its own.
    """
    found: list[list[str]] = []
    used = budget
    for path in paths:
        if used + len(path) + 1 > budget:
            found.append([])
            used = 0
        found[-1].append(path)
        used += len(path) + 1
    return found


def read_lint_report(report: Sequence[Mapping[str, Any]], root: Path) -> list[LintedFile]:
    """Return each file of an ESLint JSON report, from `root`, with every report it made."""
    return [
        LintedFile(
            from_root(file["filePath"], root),
            tuple(
                LintMessage(
                    message.get("ruleId"),
                    message["message"],
                    message.get("line"),
                    message.get("endLine"),
                    fatal=bool(message.get("fatal", False)),
                    severity=int(message.get("severity", ERROR)),
                )
                for message in file["messages"]
            ),
        )
        for file in report
    ]


def typecheck(project: Path) -> ToolRun:
    """Type-check `project` with its `tsconfig.json`, emitting nothing."""
    return typecheck_at(project)


def typecheck_at(root: Path) -> ToolRun:
    """Type-check the tree at `root` with its `tsconfig.json`, on the pinned tsc."""
    return _node([TSC, "--noEmit", "-p", "."], cwd=root)


def read_unassignable(run: ToolRun, root: Path) -> frozenset[tuple[str, int]]:
    """Return each file, from `root`, and line at which tsc's plain output reports TS2322.

    Raises:
        ToolError: as `read_diagnostics` does.
    """
    return frozenset(
        (found.path, found.line)
        for found in read_diagnostics(run, root)
        if found.code == UNASSIGNABLE
    )


def read_diagnostics(run: ToolRun, root: Path) -> frozenset[Diagnostic]:
    """Return each error tsc's plain output reports at a file, its file read from `root`.

    Raises:
        ToolError: an error at no file, or a configuration error, TS5xxx or
            TS18003 (no input), which would leave every file unread; or a
            failed run that reports no diagnostic, so tsc never ran.
    """
    output = run.output
    found: set[Diagnostic] = set()
    for line in output.splitlines():
        located = DIAGNOSTIC.match(line)
        code = int(located["code"]) if located else None
        if UNLOCATED.match(line) or (code is not None and _unread(code)):
            msg = f"tsc could not type-check the tree:\n{output}"
            raise ToolError(msg)
        if located and code is not None:
            found.add(Diagnostic(_reported(located["path"], root), int(located["line"]), code))
    if not run.passed and not found:
        msg = f"tsc failed and reported no diagnostic:\n{output}"
        raise ToolError(msg)
    return frozenset(found)


def _unread(code: int) -> bool:
    """Whether a diagnostic code says tsc read no file: a configuration error or no input."""
    return code // 1000 == CONFIGURATION_ERRORS or code == NO_INPUTS


def _reported(path: str, root: Path) -> str:
    """Return a path tsc reported, relative to its working folder or absolute, from `root`.

    A file outside the tree, a library's, keeps its own path, which names no source.
    """
    reported = Path(path)
    if not reported.is_absolute() or not reported.resolve().is_relative_to(root.resolve()):
        return reported.as_posix()
    return reported.resolve().relative_to(root.resolve()).as_posix()


def show_config(project: Path) -> dict[str, Any]:
    """Return the compiler options `project`'s `tsconfig.json` resolves to, as tsc shows them.

    tsc resolves `extends` and names every option `strict` turns on.

    Raises:
        ToolError: tsc could not show the configuration.
    """
    shown = _node([TSC, "--showConfig", "-p", "."], cwd=project)
    if not shown.passed:
        msg = f"tsc --showConfig failed at {project.as_posix()}:\n{shown.output}"
        raise ToolError(msg)
    return read_compiler_options(shown.output)


def read_compiler_options(shown: str) -> dict[str, Any]:
    """Return the compiler options of the configuration `tsc --showConfig` printed.

    Raises:
        ToolError: what it printed is not a configuration.
    """
    try:
        document = json.loads(shown)
    except json.JSONDecodeError as error:
        msg = f"tsc --showConfig printed no configuration: {error}\n{shown}"
        raise ToolError(msg) from error
    options = document.get("compilerOptions", {}) if isinstance(document, dict) else None
    if not isinstance(options, dict):
        msg = f"tsc --showConfig printed no compiler options:\n{shown}"
        raise ToolError(msg)
    return options


def run_tests(project: Path) -> RingCounts:
    """Run every test of `project`'s unit suite once and return the runner's counts.

    The unit suite is every test but an integration test, which runs against a
    real adapter and is left to the integration suite (ADR-0021), and a Journey
    test, which runs against a started instance (ADR-0022).

    Raises:
        ToolError: the runner wrote no report.
    """
    unit = [*NOT_UNIT, "--reporter=default"]
    report, output = _vitest_report(project, unit)
    return read_counts(report, output)


def run_test_files(project: Path, files: Sequence[str]) -> RingCounts:
    """Run the test files `files` of `project` alone, once, integration tests among them.

    Raises:
        ToolError: the runner wrote no report.
    """
    report, output = _vitest_report(project, [*files, "--reporter=default"])
    return read_counts(report, output)


def run_unit_tests(project: Path, seed: int | None = None) -> tuple[FileResult, ...]:
    """Run every test of `project`'s unit suite once; return each file's results.

    With a `seed`, files and tests run shuffled by it (`shuffled`). The unit
    suite leaves the integration and Journey tests out, as `run_tests` does.

    Raises:
        ToolError: the runner wrote no report.
    """
    arguments = [*NOT_UNIT, *shuffled(seed)]
    report, _output = _vitest_report(project, arguments)
    return read_results(report, project)


def is_scenario_test(path: str) -> bool:
    """Whether `path` is a Scenario test file, of any Slice kind, as the layout names one."""
    return path.endswith(SCENARIO_SUFFIX)


def is_unit_test(path: str) -> bool:
    """Whether `path` is a unit suite's test file: any but an integration or a Journey test."""
    return path.endswith(".test.ts") and not path.endswith((INTEGRATION_SUFFIX, JOURNEY_SUFFIX))


def is_journey_test(path: str) -> bool:
    """Whether `path` is a Journey test file, as the profile names one."""
    return path.endswith(JOURNEY_SUFFIX)


def journey_stem(path: str) -> str:
    """Return the stem a Journey test file shares with its journey's file in `journeys/`."""
    return Path(path).name.removesuffix(JOURNEY_SUFFIX)


def instance_config(project: Path, entry: str, out: Path) -> dict[str, Any]:
    """Return the tsconfig that builds the entry point's imports alone into `out`.

    It extends the project's own, so the build compiles as the type check
    does, and emits no test: a test file built into the project would be
    found by the unit suite. Its paths are absolute, so it may sit anywhere
    under the project, where tsc resolves the types the project's tree resolves.
    """
    return {
        "extends": (project / "tsconfig.json").as_posix(),
        "compilerOptions": {
            "noEmit": False,
            "outDir": out.as_posix(),
            "rootDir": project.as_posix(),
        },
        "files": [(project / entry).as_posix()],
        "include": [],
    }


def emitted_entry(entry: str, out: Path) -> Path:
    """Return the JavaScript file the build emits for the entry point's source in `out`."""
    return out / Path(entry).with_suffix(".js")


def build_instance(project: Path, entry: str, out: Path) -> list[str]:
    """Build the entry point into `out`, emptied first; return the command that starts it.

    `out` sits under `project`, so the built files find the project's package
    type and installed packages as the sources do; it ignores itself, so git
    never sees the build.

    Raises:
        ToolError: node is missing, or tsc failed to build the entry point.
    """
    shutil.rmtree(out, ignore_errors=True)
    out.mkdir(parents=True)
    (out / ".gitignore").write_text("*\n", encoding="utf-8", newline="\n")
    config = out / "tsconfig.json"
    config.write_text(json.dumps(instance_config(project, entry, out)), encoding="utf-8")
    run = _node([TSC, "--pretty", "false", "-p", str(config)], cwd=project)
    if not run.passed:
        msg = f"tsc failed to build the instance's entry point {entry}:\n{run.output}"
        raise ToolError(msg)
    return [_node_path(), str(emitted_entry(entry, out))]


def run_journey_test(project: Path, test: str, environment: Mapping[str, str]) -> FileResult:
    """Run the one Journey test file `test` of `project`, its environment added; return its result.

    `environment` names the instance the test is to reach.

    Raises:
        ToolError: the runner wrote no report.
    """
    report, _output = _vitest_report(project, [test, "--passWithNoTests"], environment)
    return journey_result(report, project, test)


def journey_result(report: Mapping[str, Any], root: Path, test: str) -> FileResult:
    """Return the Journey test's result in a Vitest JSON report; one that did not run if absent."""
    found = [result for result in read_results(report, root) if result.path == test]
    return found[0] if found else FileResult(test, ran=False, outcomes=())


def uncovered_branches(
    project: Path, tests: Sequence[str], sources: Sequence[str]
) -> tuple[UncoveredBranch, ...]:
    """Run the test files `tests` alone, once; return each branch arm of `sources` left unrun.

    The coverage is v8's, remapped to the source's syntax, so its branches are
    the source's own: an `if`, a conditional, a logical operand. A source no
    test loads is reported with every branch unrun.

    Raises:
        ToolError: no test was named, or the runner wrote no coverage report, or
            one not in Istanbul's shape.
    """
    coverage, output = _coverage_report(project, tests, sources)
    try:
        return read_uncovered(coverage, project)
    except (KeyError, TypeError, ValueError) as unreadable:
        msg = f"vitest's coverage report is unreadable: {unreadable!r}\n{output}"
        raise ToolError(msg) from unreadable


def covered_lines(
    project: Path, tests: Sequence[str], sources: Sequence[str]
) -> dict[str, frozenset[int]]:
    """Run the test files `tests` alone, once; return each line of `sources` they ran, by file.

    A line is covered when a statement that ran spans it, outside every
    function that never ran (`read_covered`), on v8's coverage remapped to
    the source's syntax.

    Raises:
        ToolError: as `uncovered_branches` does.
    """
    coverage, output = _coverage_report(project, tests, sources)
    try:
        return read_covered(coverage, project)
    except (KeyError, TypeError, ValueError) as unreadable:
        msg = f"vitest's coverage report is unreadable: {unreadable!r}\n{output}"
        raise ToolError(msg) from unreadable


def line_coverage(project: Path, sources: Sequence[str]) -> dict[str, LineCoverage]:
    """Run every test of `project` but its Journey tests once; return each source's lines.

    The unit and the integration suites run together, so a line only an
    integration test reaches counts as run. Each of `sources` is reported with
    its executable lines and those that ran (`read_line_coverage`), one no
    test loads with none run.

    Raises:
        ToolError: `project` has no test to run, or the runner wrote no
            coverage report, or one not in Istanbul's shape.
    """
    tests = _files_named(project, lambda name: is_test(name) and not is_journey_test(name))
    coverage, output = _coverage_report(project, tests, sources)
    try:
        return read_line_coverage(coverage, project)
    except (KeyError, TypeError, ValueError) as unreadable:
        msg = f"vitest's coverage report is unreadable: {unreadable!r}\n{output}"
        raise ToolError(msg) from unreadable


def read_line_coverage(coverage: Mapping[str, Any], root: Path) -> dict[str, LineCoverage]:
    """Return each file of an Istanbul coverage report, from `root`, with its executable lines.

    A line is executable when a statement spans it. It ran when the innermost
    statement spanning it ran, so a `return` in a case no test reaches did not
    run though the `switch` around it did, and no function that never ran
    spans it.
    """
    return {
        from_root(path, root): LineCoverage(*_innermost_lines(counts))
        for path, counts in coverage.items()
    }


def _innermost_lines(counts: Mapping[str, Any]) -> tuple[frozenset[int], frozenset[int]]:
    """Return one file's executable lines, and those whose innermost statement ran."""
    spans = sorted(
        (
            (location["end"]["line"] - location["start"]["line"], location, counts["s"][key])
            for key, location in counts["statementMap"].items()
        ),
        key=lambda found: found[0],
        reverse=True,
    )
    innermost: dict[int, int] = {}
    for _size, location, runs in spans:
        for line in range(location["start"]["line"], location["end"]["line"] + 1):
            innermost[line] = runs
    never_called = _spanned(
        {key: function["loc"] for key, function in counts["fnMap"].items()}, counts["f"], ran=False
    )
    ran = frozenset(line for line, runs in innermost.items() if runs > 0) - never_called
    return frozenset(innermost), ran


def is_test(path: str) -> bool:
    """Whether `path` is a test file of any suite, as the runner finds one."""
    return path.endswith(".test.ts")


def _coverage_report(
    project: Path, tests: Sequence[str], sources: Sequence[str]
) -> tuple[dict[str, Any], str]:
    """Run the test files `tests` alone with coverage of `sources`; return its report and output.

    Raises:
        ToolError: no test was named, or the runner wrote no coverage report, or no JSON.
    """
    if not tests:
        msg = f"no test file named to cover {', '.join(sources)}"
        raise ToolError(msg)
    with tempfile.TemporaryDirectory() as reports:
        coverage = [
            "--coverage.enabled",
            "--coverage.provider=v8",
            "--coverage.reporter=json",
            "--coverage.reportOnFailure",
            f"--coverage.reportsDirectory={reports}",
            *(f"--coverage.include={source}" for source in sources),
        ]
        run = _node([VITEST, "run", *tests, *coverage], cwd=project)
        report = Path(reports) / "coverage-final.json"
        if not report.exists():
            msg = f"vitest wrote no coverage report:\n{run.output}"
            raise ToolError(msg)
        try:
            read: dict[str, Any] = json.loads(report.read_text(encoding="utf-8"))
        except ValueError as unreadable:
            msg = f"vitest's coverage report is unreadable: {unreadable!r}\n{run.output}"
            raise ToolError(msg) from unreadable
        return read, run.output


def read_covered(coverage: Mapping[str, Any], root: Path) -> dict[str, frozenset[int]]:
    """Return each file of an Istanbul coverage report, from `root`, with the lines that ran.

    A line ran when a statement that counts a run spans it, a statement's
    every line, so a multi-line statement's continuation runs with it, and no
    function that never ran spans it: a function's body never called is not
    run because the statement declaring it ran when its module loaded.
    """
    return {from_root(path, root): _ran_lines(counts) for path, counts in coverage.items()}


def _ran_lines(counts: Mapping[str, Any]) -> frozenset[int]:
    ran = _spanned(counts["statementMap"], counts["s"], ran=True)
    never_called = _spanned(
        {key: function["loc"] for key, function in counts["fnMap"].items()}, counts["f"], ran=False
    )
    return frozenset(ran - never_called)


def _spanned(locations: Mapping[str, Any], runs: Mapping[str, int], *, ran: bool) -> set[int]:
    """Return every line a location spans whose run count is above zero, or zero if not `ran`."""
    return {
        line
        for key, count in runs.items()
        if (count > 0) is ran
        for line in range(locations[key]["start"]["line"], locations[key]["end"]["line"] + 1)
    }


def read_uncovered(coverage: Mapping[str, Any], root: Path) -> tuple[UncoveredBranch, ...]:
    """Return each branch arm an Istanbul coverage report counts no run of, by file from `root`."""
    found = (
        UncoveredBranch(from_root(path, root), branch["type"], arm, _arm_span(branch, arm))
        for path, counts in coverage.items()
        for key, branch in counts["branchMap"].items()
        for arm, runs in enumerate(counts["b"][key])
        if runs == 0
    )
    return tuple(sorted(found, key=lambda b: (b.path, b.span.first, b.span.last, b.arm)))


def _arm_span(branch: Mapping[str, Any], arm: int) -> Span:
    """Return an arm's lines, or the branch's where the arm has no location, an implicit else."""
    start = branch["locations"][arm]["start"]
    end = branch["locations"][arm]["end"]
    if "line" not in start:
        start, end = branch["loc"]["start"], branch["loc"]["end"]
    return Span(start["line"], end["line"])


def run_contract_tests(
    project: Path, seed: int | None = None, *, real: bool = False
) -> tuple[FileResult, ...]:
    """Run one half of every Contract test of `project` once: the fakes', or with `real` the reals'.

    The fakes' halves are the unit suite's Contract test files, and the real
    adapters' the integration tests among them. With a `seed`, files and tests
    run shuffled by it (`shuffled`). Returns each file's results, by its path
    from the root; none when the half has no Contract test.

    Raises:
        ToolError: the runner wrote no report.
    """
    if not real:
        files: list[str] = [CONTRACT_TESTS, *NOT_UNIT]
    else:
        files = real_halves(project)
        if not files:
            return ()
    report, _output = _vitest_report(project, [*files, "--passWithNoTests", *shuffled(seed)])
    return read_results(report, project)


def real_halves(project: Path) -> list[str]:
    """Return every real adapter's Contract test file of `project`, from its root, sorted."""
    return _files_named(
        project, lambda name: is_contract_test(name) and name.endswith(INTEGRATION_SUFFIX)
    )


def integration_tests(project: Path) -> list[str]:
    """Return every integration test file of `project`, the integration suite, from its root."""
    return _files_named(project, lambda name: name.endswith(INTEGRATION_SUFFIX))


def journey_tests(project: Path) -> list[str]:
    """Return every Journey test file of `project`, from its root, sorted."""
    return _files_named(project, is_journey_test)


def _files_named(project: Path, named: Callable[[str], bool]) -> list[str]:
    """Return each file of `project` whose name `named` takes, from its root, sorted.

    The installed packages and the folders a dot hides, the runner's among them, are not read.
    """
    found: list[str] = []
    for folder, children, names in os.walk(project):
        children[:] = sorted(c for c in children if c != "node_modules" and not c.startswith("."))
        found += [
            Path(folder, name).relative_to(project).as_posix() for name in names if named(name)
        ]
    return sorted(found)


def shuffled(seed: int | None) -> tuple[str, ...]:
    """Return Vitest's arguments to run files and tests shuffled by `seed`; none without one."""
    if seed is None:
        return ()
    return ("--sequence.shuffle", f"--sequence.seed={seed}")


def is_contract_test(path: str) -> bool:
    """Whether `path` is a Contract test file, either half, as the runner's filter finds it."""
    return CONTRACT_TESTS in path and path.endswith(".test.ts")


def _vitest_report(
    project: Path, arguments: Sequence[str], environment: Mapping[str, str] | None = None
) -> tuple[dict[str, Any], str]:
    """Run Vitest once at `project` with a JSON report; return the report and what it printed.

    `environment` is added to the runner's own, if given.

    Raises:
        ToolError: the runner wrote no report.
    """
    with tempfile.TemporaryDirectory() as scratch:
        report = Path(scratch) / "report.json"
        json_report = ["--reporter=json", f"--outputFile.json={report}"]
        command = [VITEST, "run", *arguments, *json_report]
        run = _node_at(project, command, environment)
        if not report.exists():
            msg = f"vitest wrote no report:\n{run.output}"
            raise ToolError(msg)
        read: dict[str, Any] = json.loads(report.read_text(encoding="utf-8"))
        return read, run.output


def read_results(report: Mapping[str, Any], root: Path) -> tuple[FileResult, ...]:
    """Return each test file of a Vitest JSON report, from `root`, with its tests' outcomes.

    A pending, todo or skipped test is skipped; a file that failed with no
    failing test of its own did not run.
    """
    return tuple(
        FileResult(
            from_root(file["name"], root),
            ran=not _failed_to_run(file),
            outcomes=tuple(
                Outcome(
                    test["title"],
                    STATUSES.get(test["status"], Status.SKIPPED),
                    tuple(test.get("ancestorTitles", ())),
                )
                for test in file["assertionResults"]
            ),
        )
        for file in report["testResults"]
    )


def from_root(path: str, root: Path) -> str:
    """Return a path a tool reported, absolute or relative to the working folder, from `root`."""
    return Path(path).resolve().relative_to(root.resolve()).as_posix()


def read_counts(report: Mapping[str, Any], output: str) -> RingCounts:
    """Return the counts of a Vitest JSON report; a skipped or todo test counts as skipped.

    A test file that failed to load fails with no test results. The report's
    failed-suite count also counts each failing `describe` block, so the files
    are counted from the per-file results instead.
    """
    return RingCounts(
        passed=report["numPassedTests"],
        failed=report["numFailedTests"],
        skipped=report["numPendingTests"] + report["numTodoTests"],
        failed_files=sum(1 for file in report["testResults"] if _failed_to_run(file)),
        output=output,
    )


def read_failing(report: Mapping[str, Any], root: Path) -> frozenset[str]:
    """Return each test file of a Vitest JSON report that failed, from `root`."""
    return frozenset(
        from_root(file["name"], root)
        for file in report["testResults"]
        if file["status"] == "failed"
    )


def _failed_to_run(file: Mapping[str, Any]) -> bool:
    """Whether a test file failed with no failing test of its own: it did not load or run."""
    tests = file["assertionResults"]
    return file["status"] == "failed" and not any(t["status"] == "failed" for t in tests)


def mutants(project: Path, scope: MutationScope) -> tuple[Mutant, ...]:
    """Run the pinned StrykerJS over `scope`'s lines; return every mutant and how its run ended.

    Each mutant runs against `scope`'s tests alone, through Stryker's command
    runner, which turns the mutant on in a fresh Vitest run of exactly those
    files (`killing_command`): Stryker's own Vitest runner selects no test
    under the pinned Vitest, so every mutant would survive. Stryker's sandbox,
    its config and its report sit in a scratch folder, so the project's work
    tree is left as it was.

    Raises:
        ToolError: node is not on PATH, or Stryker wrote no report, as when a
            test fails before any mutant runs, or one not in its shape.
    """
    node = shutil.which("node")
    if node is None:
        msg = "node is not on PATH; the TypeScript Stack profile needs Node 22.13 or later"
        raise ToolError(msg)
    with tempfile.TemporaryDirectory() as scratch:
        root = Path(scratch)
        killing = root / KILLING_CONFIG
        killing.write_text(killing_config(scope.tests), encoding="utf-8", newline="\n")
        command = killing_command(Path(node).as_posix(), killing)
        config = root / STRYKER_CONFIG
        stryker = stryker_config(scope, command, root)
        config.write_text(json.dumps(stryker, indent=2), encoding="utf-8", newline="\n")
        run = _node([STRYKER, "run", str(config)], cwd=project)
        report = root / MUTATION_REPORT
        if not report.exists():
            msg = f"stryker wrote no mutation report:\n{run.output}"
            raise ToolError(msg)
        try:
            return read_mutants(json.loads(report.read_text(encoding="utf-8")), project)
        except (KeyError, TypeError, ValueError) as unreadable:
            msg = f"stryker's mutation report is unreadable: {unreadable!r}\n{run.output}"
            raise ToolError(msg) from unreadable


def killing_config(tests: Sequence[str]) -> str:
    """Return the Vitest config module that runs exactly `tests`, as JSON written as a module.

    Vitest loads a config only as a module; its include list names each file
    whole, so no other test file, an Inner test among them, is run.
    """
    return f"export default {json.dumps({'test': {'include': list(tests)}})};\n"


def killing_command(node: str, config: Path) -> str:
    """Return the command a mutant's run is: the Payload's pinned Vitest on `config`, one worker.

    It runs in Stryker's sandbox, the project's copy, so the root is the
    working folder; one worker per run, since Stryker runs a run per core.
    """
    vitest = (PAYLOAD_PROJECT / VITEST).as_posix()
    return f'"{node}" "{vitest}" run --config "{config.as_posix()}" --root . --maxWorkers=1'


def stryker_config(scope: MutationScope, command: str, scratch: Path) -> dict[str, Any]:
    """Return Stryker's config for `scope`: its line runs, the default operators less the excluded.

    Each mutant runs `command`; no plugin, checker or incremental state is
    loaded, so the config is the pinned tool's defaults, the same on every
    machine. A run that times out is a kill, so a busy machine could still
    end one differently; `MUTANT_TIMEOUT_MS` keeps that bound wide. Its
    report and its sandbox go into `scratch`. The type-check directive Stryker
    puts atop every source file is turned off: Vitest checks no type, and a
    scaffold that no longer hashes as one would run its Slice's Scenario tests
    in the first run, not skip them (#376).
    """
    return {
        "mutate": [f"{path}:{span.first}-{span.last}" for path, span in scope.lines],
        "mutator": {"excludedMutations": list(scope.excluded)},
        "disableTypeChecks": False,
        "testRunner": "command",
        "commandRunner": {"command": command},
        "coverageAnalysis": "off",
        "plugins": [],
        "checkers": [],
        "reporters": ["json"],
        "jsonReporter": {"fileName": (scratch / MUTATION_REPORT).as_posix()},
        "tempDirName": (scratch / "sandbox").as_posix(),
        "cleanTempDir": "always",
        "incremental": False,
        "timeoutMS": MUTANT_TIMEOUT_MS,
        "logLevel": "warn",
    }


def read_mutants(report: Mapping[str, Any], root: Path) -> tuple[Mutant, ...]:
    """Return every mutant of a StrykerJS JSON report, by file from `root`, line and column.

    The text a mutant replaced is read from the source the report holds.

    Raises:
        ToolError: a mutant's status is one the profile does not know.
    """
    found = (
        _mutant(from_root(str(root / path), root), file["source"], mutant)
        for path, file in report["files"].items()
        for mutant in file["mutants"]
    )
    return tuple(
        sorted(found, key=lambda m: (m.path, m.span.first, m.column, m.operator, m.replacement))
    )


def _mutant(path: str, source: str, mutant: Mapping[str, Any]) -> Mutant:
    start, end = mutant["location"]["start"], mutant["location"]["end"]
    status = MUTANT_STATUSES.get(mutant["status"])
    if status is None:
        msg = f"stryker reports a mutant of {path} as {mutant['status']!r}, a status not known"
        raise ToolError(msg)
    lines = source.split("\n")
    first = _offset(lines, start["line"], start["column"])
    last = _offset(lines, end["line"], end["column"])
    return Mutant(
        path,
        Span(start["line"], end["line"]),
        start["column"],
        mutant["mutatorName"],
        source[first:last],
        mutant["replacement"],
        status,
    )


def _offset(lines: Sequence[str], line: int, column: int) -> int:
    """Return the offset in the source of a line and a column, both counted from 1."""
    return sum(len(text) + 1 for text in lines[: line - 1]) + column - 1


def _node_path() -> str:
    node = shutil.which("node")
    if node is None:
        msg = "node is not on PATH; the TypeScript Stack profile needs Node 22.13 or later"
        raise ToolError(msg)
    return node


def _node(arguments: Sequence[str], *, cwd: Path) -> ToolRun:
    """Run a pinned tool, installed in the Payload's project, in `cwd`."""
    script, *rest = arguments
    return _run([_node_path(), str(PAYLOAD_PROJECT / script), *rest], cwd)


def _node_at(
    project: Path, arguments: Sequence[str], environment: Mapping[str, str] | None
) -> ToolRun:
    """Run a pinned tool at `project` itself, its environment added if given."""
    script, *rest = arguments
    return _run([_node_path(), str(PAYLOAD_PROJECT / script), *rest], project, environment)


def _run(
    command: Sequence[str], cwd: Path, environment: Mapping[str, str] | None = None
) -> ToolRun:
    added = None if environment is None else {**os.environ, **environment}
    completed = subprocess.run(  # noqa: S603 - a pinned tool, arguments built here
        command,
        cwd=cwd,
        env=added,
        capture_output=True,
        text=True,
        encoding="utf-8",
        check=False,
    )
    return ToolRun(completed.returncode == 0, completed.stdout + completed.stderr)
