"""The Region manifest (ADR-0033) as typed values: the machine list of the generated/manual split.

The generator writes it (`generator/core.py`) and validates it against its
schema first; the Gates, the ledger program and seam A read it through here.
`parse_region_manifest` decides from a parsed document, so a manifest read from
a git revision parses the same way.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import read_yaml
from payload.programs.generator.core import MANIFEST, MANIFEST_SCHEMA
from payload.programs.judgement_set.model import ContextKind
from payload.programs.schemas import findings

if TYPE_CHECKING:
    from pathlib import Path


class RegionHome(StrEnum):
    """The kind of code a Filled region holds, as the manifest's `home` names it."""

    DECIDE = "decide"
    PROJECT = "project"
    VALIDATE = "validate"
    SERVICE = "service"


@dataclass(frozen=True)
class ManifestRegion:
    """One Filled region: its name, its Fill file, the Slices it serves and its scaffold's hash.

    Two entries are the same region whatever their hash, which follows the
    Emitter's templates rather than the model. `home` is the kind of code the
    region holds and `element` the model element it is the home of, which its
    name already implies; a region built by hand rather than read may omit both.
    """

    name: str
    fill: str
    serves: tuple[str, ...]
    scaffold_hash: str = field(compare=False)
    home: RegionHome | None = field(default=None, compare=False)
    element: str | None = field(default=None, compare=False)


@dataclass(frozen=True)
class RegionManifest:
    """Every generated file of one context, and every region with its Fill file."""

    context: str
    generated: tuple[str, ...]
    regions: tuple[ManifestRegion, ...]

    def regions_serving(self, slice_: str) -> tuple[ManifestRegion, ...]:
        """Return the regions whose manifest entry lists the Slice among those it serves."""
        return tuple(region for region in self.regions if slice_ in region.serves)


class ManifestError(Exception):
    """A Region manifest misfits its schema; the message names the first failing path."""


def parse_region_manifest(document: object) -> RegionManifest:
    """Return the typed manifest of a parsed `region-manifest.yml` document.

    Raises:
        ManifestError: the document misfits the Region manifest's schema.
    """
    misfits = findings(document, MANIFEST_SCHEMA, MANIFEST)
    if misfits:
        raise ManifestError(misfits[0])
    return _manifest(cast("dict[str, Any]", document))


def _manifest(manifest: dict[str, Any]) -> RegionManifest:
    return RegionManifest(
        context=manifest["context"],
        generated=tuple(manifest["generated"]),
        regions=tuple(
            ManifestRegion(
                r["name"],
                r["fill"],
                tuple(r["serves"]),
                r["scaffold_hash"],
                home=RegionHome(r["home"]),
                element=r["element"],
            )
            for r in manifest["regions"]
        ),
    )


def load_region_manifest(home: Path) -> RegionManifest:
    """Read and parse the Region manifest at the context's home."""
    return parse_region_manifest(read_yaml(home / MANIFEST))


def generated_files(home: Path) -> frozenset[str]:
    """Return the generated files the home's Region manifest lists; none in a Legacy context.

    A home with no manifest is a Legacy context, which no generator writes.
    """
    if not (home / MANIFEST).is_file():
        return frozenset()
    return frozenset(load_region_manifest(home).generated)


def context_kind(home: Path) -> ContextKind:
    """Return the context kind of the home: stormed with a Region manifest, Legacy without.

    A partly stormed context has a manifest, so its home is stormed; a Legacy
    file in it is held per file (ADR-0039).
    """
    return ContextKind.STORMED if (home / MANIFEST).is_file() else ContextKind.LEGACY
