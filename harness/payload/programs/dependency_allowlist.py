"""HAR-GATE-DEP's third-party allowlist, Payload config: the packages an inner layer may import.

The domain and the application import no framework or database driver, so a
Fill cannot pull one in (ADR-0046); a package the allowlist names under a
layer is one that layer may import, with any subpath of it. The file is
`dependency-allowlist.yml` in the Payload, validated against its schema.
"""

from dataclasses import dataclass
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import PAYLOAD, read_yaml
from payload.programs.schemas import Definition, validate
from payload.programs.typescript.places import Layer

if TYPE_CHECKING:
    from pathlib import Path

ALLOWLIST = PAYLOAD / "dependency-allowlist.yml"


@dataclass(frozen=True)
class DependencyAllowlist:
    """The third-party packages the domain may import, and those the application may."""

    domain: frozenset[str] = frozenset()
    application: frozenset[str] = frozenset()

    def allows(self, layer: Layer, package: str) -> bool:
        """Whether `layer` may import `package`; an adapter layer may import any."""
        if layer is Layer.DOMAIN:
            return package in self.domain
        if layer is Layer.APPLICATION:
            return package in self.application
        return True


def load_dependency_allowlist(path: Path = ALLOWLIST) -> DependencyAllowlist:
    """Read and validate the allowlist at `path`, the Payload's by default."""
    document = read_yaml(path)
    validate(document, Definition("dependency-allowlist.schema.json", "allowlist"), path.name)
    allowlist = cast("dict[str, Any]", document)
    return DependencyAllowlist(frozenset(allowlist["domain"]), frozenset(allowlist["application"]))
