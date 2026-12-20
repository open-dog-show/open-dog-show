"""The target's harness config: the stack key, the header every written file carries, the overrides.

One stack key picks both the Emitter and the Stack profile (ADR-0048). A
target may override any Model assignment under `models`, one of its own lines
(ADR-0047), which HAR-GATE-MODELS holds with the Payload's defaults. It names
the source file of its runnable entry point under `instance`, which the
integration workflow builds and starts for each Journey test (ADR-0022), and
the command that installs its own dependencies under `install`, which the
workflows and the Install check run before the Payload's pinned tools check
its code (ADR-0086). The config is `harness.yml` at the target's root.
"""

from dataclasses import dataclass, field
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING, Any, cast

from payload.programs.files import read_yaml
from payload.programs.schemas import Definition, validate

if TYPE_CHECKING:
    from collections.abc import Mapping
    from pathlib import Path

CONFIG_FILE = "harness.yml"


class Stack(StrEnum):
    """The stacks the Payload ships an Emitter and a Stack profile for."""

    TYPESCRIPT = "typescript"


@dataclass(frozen=True)
class TargetConfig:
    """The target's stack, the header lines the finishing step writes first, its model overrides.

    `models` maps a Model assignment's key to the model the target runs it on;
    `instance` is the entry point's source file from the root, None when it names none;
    `install` the command that installs the target's dependencies, None when it names none.
    """

    stack: Stack
    header: tuple[str, ...]
    models: Mapping[str, str] = field(default_factory=lambda: MappingProxyType({}))
    instance: str | None = None
    install: str | None = None


def load_target_config(root: Path) -> TargetConfig:
    """Read and validate `harness.yml` at the target's root."""
    document = read_yaml(root / CONFIG_FILE)
    validate(document, Definition("target-config.schema.json", "config"), CONFIG_FILE)
    config = cast("dict[str, Any]", document)
    return TargetConfig(
        Stack(config["stack"]),
        tuple(config.get("header", ())),
        MappingProxyType(dict(config.get("models", {}))),
        config.get("instance"),
        config.get("install"),
    )
