"""Every ambient global a TypeScript file touches, found in its syntax tree (HAR-GATE-FILLGLOBALS).

The clock, randomness, I/O, timers and the process are globals in TypeScript:
they need no import and no port, so the compiler does not keep them out of a
domain Fill. So the finder allows, and fails closed on everything else: a
name the file binds in an enclosing scope or imports is its own (`scopes.py`),
so a domain `location` is no hit; of the globals, only ECMAScript's built-ins
that compute from their arguments alone are allowed (`BUILT_INS`), and
`Date`, `Math` and `Temporal` only in what they compute that way: `new
Date(x)` with an argument and no spread, `Date.UTC` and `Date.parse`, any of
`Math` but `random`, and any of `Temporal` but `Now`. Any other global is a
finding: of its kind when it is named below, and the host's otherwise, so a
host global nobody listed is still found. `WeakRef` and
`FinalizationRegistry` hang on the garbage collector and `Intl` on the host's
time zone, so none is a built-in a Fill may use. Nor is `Proxy`, which can
pose as plain data and answer any property read, fooling the generated
test's structural compare, or `Promise`: every Fill's signature is
synchronous, so a Promise only defers work out of the decision.
`structuredClone`, a host function, is allowed as the deterministic deep copy
it is. A dynamic `import()` loads a
module at run time, so it is I/O. The global object under any of its names,
`eval`, `Function` and `import.meta` each reach the host beyond any port, so
they are the process's.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType
from typing import TYPE_CHECKING

from payload.programs.typescript.scopes import is_bound
from payload.programs.typescript.syntax import brief, finding, parse, text, walk

if TYPE_CHECKING:
    from collections.abc import Mapping

    from tree_sitter import Node

    from payload.programs.typescript.syntax import Finding


class Ambient(StrEnum):
    """The kinds of ambient global a domain Fill file cannot touch."""

    TIME = "time"
    RANDOMNESS = "randomness"
    IO = "I/O"
    TIMER = "timer"
    PROCESS = "process"
    HOST = "host"


@dataclass(frozen=True)
class _Global:
    """An ambient global, and what of it a Fill may read: members allowed, or all but some.

    `constructed` allows `new` with at least one argument.
    """

    kind: Ambient
    allowed: frozenset[str] = frozenset()
    all_but: frozenset[str] | None = None
    constructed: bool = False

    def __post_init__(self) -> None:
        """Refuse a global that both lists the members allowed and allows all but some."""
        if self.allowed and self.all_but is not None:
            msg = "a global allows listed members or all but some, not both"
            raise ValueError(msg)

    def allows(self, member: str) -> bool:
        """Whether a Fill may read the member."""
        if self.all_but is not None:
            return member not in self.all_but
        return member in self.allowed


def _kind(kind: Ambient, *names: str) -> dict[str, _Global]:
    return dict.fromkeys(names, _Global(kind))


GLOBALS: Mapping[str, _Global] = MappingProxyType(
    {
        "Date": _Global(Ambient.TIME, allowed=frozenset({"UTC", "parse"}), constructed=True),
        "Temporal": _Global(Ambient.TIME, all_but=frozenset({"Now"})),
        "Math": _Global(Ambient.RANDOMNESS, all_but=frozenset({"random"})),
        **_kind(Ambient.TIME, "Intl", "performance"),
        **_kind(Ambient.RANDOMNESS, "crypto"),
        **_kind(
            Ambient.IO,
            *("BroadcastChannel", "Bun", "Deno", "EventSource", "MessageChannel"),
            *("SharedWorker", "WebAssembly", "WebSocket", "Worker", "XMLHttpRequest"),
            *("addEventListener", "caches", "console", "dispatchEvent", "document", "fetch"),
            *("indexedDB", "localStorage", "location", "navigator", "postMessage"),
            *("removeEventListener", "require", "sessionStorage"),
        ),
        **_kind(
            Ambient.TIMER,
            *("AbortSignal", "cancelAnimationFrame", "clearImmediate", "clearInterval"),
            *("clearTimeout",),
            *("queueMicrotask", "requestAnimationFrame", "requestIdleCallback", "setImmediate"),
            *("setInterval", "setTimeout"),
        ),
        **_kind(Ambient.PROCESS, "Function", "eval", "global", "globalThis", "process"),
        **_kind(Ambient.PROCESS, "self", "window"),
    }
)
# ECMAScript's built-ins a Fill may use whole: each computes from its arguments alone.
BUILT_INS = frozenset(
    {
        *("AggregateError", "Array", "ArrayBuffer", "BigInt", "BigInt64Array", "BigUint64Array"),
        *("Boolean", "DataView", "Error", "EvalError", "Float32Array", "Float64Array"),
        *("Infinity", "Int16Array", "Int32Array", "Int8Array", "JSON", "Map", "NaN", "Number"),
        *("Object", "RangeError", "ReferenceError", "Reflect", "RegExp"),
        *("Set", "String", "Symbol", "SyntaxError", "TypeError", "URIError", "Uint16Array"),
        *("Uint32Array", "Uint8Array", "Uint8ClampedArray", "WeakMap", "WeakSet", "arguments"),
        *("decodeURI", "decodeURIComponent", "encodeURI", "encodeURIComponent", "isFinite"),
        *("isNaN", "parseFloat", "parseInt", "structuredClone", "undefined"),
    }
)
HOST_GLOBAL = _Global(Ambient.HOST)
REFERENCE_NODES = frozenset({"identifier", "shorthand_property_identifier"})
SPECIFIERS = frozenset({"export_specifier", "import_specifier"})
PARAMETERS = frozenset({"optional_parameter", "required_parameter"})
IMPORT_META = "import.meta"


def find_ambient(source: bytes) -> list[Finding[Ambient]]:
    """Return every reference in `source` to an ambient global it may not touch, in order."""
    found: list[Finding[Ambient]] = []
    for node in walk(parse(source)):
        if _global(node):
            found.extend(_reference(node, GLOBALS.get(text(node), HOST_GLOBAL)))
        elif node.type == "call_expression" and _function_type(node) == "import":
            found.append(finding(Ambient.IO, node, brief(node)))
        elif node.type == "meta_property" and text(node) == IMPORT_META:
            found.append(finding(Ambient.PROCESS, node, IMPORT_META))
    return found


def _global(node: Node) -> bool:
    """Whether `node` reads a global a Fill may not use whole: unbound and no built-in."""
    if node.type not in REFERENCE_NODES or text(node) in BUILT_INS:
        return False
    parent = node.parent
    if parent is not None and _declares(parent, node):
        return False
    return not is_bound(node)


def _declares(parent: Node, name: Node) -> bool:
    """Whether `name` names something rather than reads it: a module's name, or a parameter.

    An import or export specifier names another module's binding or its own,
    and a parameter's name, a function type's or a signature's among them,
    declares it.
    """
    if parent.type in SPECIFIERS:
        return True
    return parent.type in PARAMETERS and _is(parent, "pattern", name)


def _reference(name: Node, ambient: _Global) -> list[Finding[Ambient]]:
    """Return a finding on a reference to an ambient global, unless it reads what a Fill may."""
    parent = name.parent
    if parent is not None and parent.type == "member_expression" and _is(parent, "object", name):
        member = text(parent.child_by_field_name("property"))
        return [] if ambient.allows(member) else [finding(ambient.kind, parent, brief(parent))]
    if parent is not None and parent.type == "new_expression" and _is(parent, "constructor", name):
        if ambient.constructed and _has_arguments(parent):
            return []
        return [finding(ambient.kind, parent, brief(parent))]
    return [finding(ambient.kind, name, text(name))]


def _is(parent: Node, field_name: str, child: Node) -> bool:
    return parent.child_by_field_name(field_name) == child


def _has_arguments(construction: Node) -> bool:
    """Whether a `new` passes at least one argument and spreads none, which could be empty."""
    arguments = construction.child_by_field_name("arguments")
    if arguments is None or not arguments.named_children:
        return False
    return all(argument.type != "spread_element" for argument in arguments.named_children)


def _function_type(call: Node) -> str | None:
    function = call.child_by_field_name("function")
    return None if function is None else function.type
