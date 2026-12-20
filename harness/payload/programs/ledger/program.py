"""The ledger program (ADR-0035): derive each Slice's trust ledger entry from the committed tree.

Run as `python -m payload.programs.ledger.program <context-home>`: it writes
`trust-ledger/<slice>.yml` there for every Slice. It reads the Context model's
Slices, the Code model and its file plan for each Slice's generated files, the
Region manifest for the regions that serve it, the syntax tree of the generated
Scenario tests for each test's name, and the syntax trees of the Slice's Fill
files, its actor check's file and the value-types file for where each Rule
holds, and nothing a run produces. Every derived entry is held to its JSON
Schema. The entry is finished like every file the Payload writes into a
target: the target's header, then its formatter, so any machine derives the
same bytes. A formatter can be given in the pinned one's place, so the
Self-test derives every entry without the formatter's tool.
"""

import math
import sys
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs.code_model import load_code_model
from payload.programs.context_model import load_context_model
from payload.programs.files import read_bytes, write_bytes, yaml_text
from payload.programs.generate import emitter_for
from payload.programs.generator.plan import SCENARIO_TEST_KINDS, FileKind, build_plan
from payload.programs.judgement_set.model import DATA as JUDGEMENT_SET
from payload.programs.judgement_set.model import load_judgement_set
from payload.programs.ledger.derive import SliceTree, derive
from payload.programs.ledger.entry import NamedTest, entry_document, entry_path
from payload.programs.ledger.homes import Reading, SliceFiles
from payload.programs.region_manifest import load_region_manifest
from payload.programs.schemas import Definition, validate
from payload.programs.target_config import Stack, load_target_config
from payload.programs.typescript import titles
from payload.programs.typescript.ledger_syntax import TypeScriptLedgerSyntax

if TYPE_CHECKING:
    from collections.abc import Iterator, Sequence

    from payload.programs.context_model import Slice
    from payload.programs.generator.core import Emitter, Formatter
    from payload.programs.generator.plan import FilePlan, PlannedFile
    from payload.programs.ledger.entry import Entry, Home
    from payload.programs.ledger.homes import LedgerSyntax
    from payload.programs.region_manifest import RegionManifest

TitleReader = Callable[[bytes], tuple[tuple[str, ...], ...]]
ENTRY_SCHEMA = Definition("trust-ledger-entry.schema.json", "entry")
CHECKERS = frozenset({FileKind.COMMAND_HANDLER, FileKind.READ_MODEL})
"""The kinds of a Slice's generated file that check its actors."""


class LedgerTreeError(Exception):
    """The committed tree lacks a file every entry reads; the message names the home."""


@dataclass(frozen=True)
class DerivedEntry:
    """One Slice's entry, typed, and its finished bytes at its path."""

    path: str
    entry: Entry
    content: bytes


def title_reader(stack: Stack) -> TitleReader:
    """Return the stack's reader of a test file's titles."""
    match stack:
        case Stack.TYPESCRIPT:
            return titles.declared_tests


def ledger_syntax(stack: Stack) -> LedgerSyntax:
    """Return the stack's reading of where a Rule holds in its files."""
    match stack:
        case Stack.TYPESCRIPT:
            return TypeScriptLedgerSyntax()


@dataclass(frozen=True)
class _CommittedTree:
    """The committed context home, read once, from which each Slice's tree is gathered."""

    home: Path
    plan: FilePlan
    manifest: RegionManifest
    emitter: Emitter
    read_titles: TitleReader
    value_types: str

    def slice_tree(self, slice_: Slice, reading: Reading) -> SliceTree:
        files = self.plan.files_of(slice_.name)
        tests = [self.emitter.path(f) for f in files if f.kind in SCENARIO_TEST_KINDS]
        return SliceTree(
            slice=slice_,
            tests=tuple(test for path in tests for test in self.tests_in(path)),
            generated=tuple(sorted(self.emitter.path(file) for file in files)),
            files=self.slice_files(slice_, files),
            reading=reading,
        )

    def slice_files(self, slice_: Slice, files: tuple[PlannedFile, ...]) -> SliceFiles:
        """Return the files the Slice's homes sit in, each one the tree holds read."""
        regions = self.manifest.regions_serving(slice_.name)
        checker = next((self.emitter.path(f) for f in files if f.kind in CHECKERS), None)
        paths = (*(region.fill for region in regions), checker, self.value_types)
        return SliceFiles(
            sources=dict(self.sources(paths)),
            regions=regions,
            checker=checker,
            value_types=self.value_types,
        )

    def sources(self, paths: Sequence[str | None]) -> Iterator[tuple[str, bytes]]:
        """Yield each of `paths` the tree holds, with its bytes."""
        for path in paths:
            if path is None:
                continue
            source = read_bytes(self.home / path)
            if source is not None:
                yield path, source

    def tests_in(self, path: str) -> tuple[NamedTest, ...]:
        source = read_bytes(self.home / path)
        if source is None:
            return ()
        return tuple(NamedTest(path, test) for test in self.read_titles(source))


def derive_entries(home: Path, formatter: Formatter | None = None) -> tuple[DerivedEntry, ...]:
    """Return every Slice's entry at the context's home, in Slice order, finished.

    `formatter` takes the target's pinned formatter's place, after its header.

    Raises:
        ModelInvalidError: a derived entry misfits the entry's schema.
        LedgerTreeError: the file plan holds no value-types file.
    """
    committed, entries = _derived(home, formatter)
    documents = {entry_path(entry.slice): entry_document(entry) for entry in entries}
    for path, document in documents.items():
        validate(document, ENTRY_SCHEMA, path)
    # One line per test name, so the next session greps the entry for a test's full name.
    texts = {path: yaml_text(document, width=math.inf) for path, document in documents.items()}
    finished = committed.emitter.finish(texts)
    return tuple(
        DerivedEntry(entry_path(entry.slice), entry, finished[entry_path(entry.slice)])
        for entry in entries
    )


def entries_at(home: Path) -> tuple[Entry, ...]:
    """Return every Slice's entry at the context's home, typed, in Slice order, none written.

    No formatter runs, so a job without the target's toolchain reads the ledger too.

    Raises:
        ModelInvalidError: a model at the home misfits its schema.
        LedgerTreeError: the file plan holds no value-types file.
    """
    return _derived(home, None)[1]


def home_lines(home: Path, entries: Sequence[Entry]) -> dict[Home, tuple[int, ...]]:
    """Return each home of the entries with the lines of its file at the home that hold it.

    A home whose file the tree does not hold has none.
    """
    syntax = ledger_syntax(load_target_config(home).stack)
    homes = dict.fromkeys(
        found for entry in entries for rule in entry.rules for found in rule.homes
    )
    lines: dict[Home, tuple[int, ...]] = {}
    for held in homes:
        source = read_bytes(home / held.at.file)
        lines[held] = () if source is None else syntax.lines(source, held)
    return lines


def _derived(home: Path, formatter: Formatter | None) -> tuple[_CommittedTree, tuple[Entry, ...]]:
    config = load_target_config(home)
    model = load_code_model(home)
    plan = build_plan(model)
    emitter = emitter_for(config, formatter)
    committed = _CommittedTree(
        home=home,
        plan=plan,
        manifest=load_region_manifest(home),
        emitter=emitter,
        read_titles=title_reader(config.stack),
        value_types=_value_types(plan, emitter, home),
    )
    checks = frozenset(row.id for row in load_judgement_set(JUDGEMENT_SET).rows)
    reading = Reading(model, ledger_syntax(config.stack), checks)
    slices = load_context_model(home).slices
    return committed, tuple(derive(committed.slice_tree(s, reading)) for s in slices)


def _value_types(plan: FilePlan, emitter: Emitter, home: Path) -> str:
    """Return the path of the context's value-types file, which every Slice's homes read."""
    planned = next((f for f in plan.files if f.kind is FileKind.VALUE_TYPES), None)
    if planned is None:
        msg = f"{home}: the file plan holds no value-types file for the ledger to read"
        raise LedgerTreeError(msg)
    return emitter.path(planned)


def write_entries(home: Path) -> tuple[DerivedEntry, ...]:
    """Derive and write every Slice's entry at the context's home; return what it wrote."""
    derived = derive_entries(home)
    for entry in derived:
        write_bytes(home / entry.path, entry.content)
    return derived


def main(argv: Sequence[str]) -> int:
    """Write the trust ledger at the context home `argv[0]` and report each entry."""
    for entry in write_entries(Path(argv[0])):
        print(f"ledger: wrote {entry.path}")  # noqa: T201 - the program's report
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
