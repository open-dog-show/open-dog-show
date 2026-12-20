"""Every module a TypeScript file imports, found in its syntax tree, and where each resolves.

An import is any statement or call that loads another module: an `import`
declaration, a type-only one and a bare side-effect one among them, an
`import x = require(...)`, an `export ... from`, a dynamic `import(...)` and a
`require(...)` call. Each is read as its specifier and the lines its
statement spans. A dynamic import or `require` whose argument is not a string
literal names no module the syntax can see, so it is kept with no specifier,
for a Gate to fail closed on. An `import type` is an import like any other:
it is a source dependency, though compiling erases it.

A relative specifier resolves against the importer's folder to a path from
the home, which may climb past the home into another context's: `.js` read as
the `.ts` it is compiled from, as `NodeNext` spells an import, or a folder
read as its `index.ts`, whichever the home's sources hold. Any other
specifier names a package: a Node built-in, by its `node:` prefix or its
name, or a third-party package, by its name and its scope.
"""

import posixpath
from dataclasses import dataclass
from typing import TYPE_CHECKING

from payload.programs.typescript.syntax import parse, span_of, text, walk

if TYPE_CHECKING:
    from collections.abc import Collection

    from tree_sitter import Node

    from payload.programs.gates.hunk import Span

LOADERS = frozenset({"import_statement", "export_statement"})
STRINGS = frozenset({"string", "template_string"})
NODE_PREFIX = "node:"
# Node's public built-in modules, as `node:module`'s `builtinModules` lists them in Node 22,
# its `_`-prefixed internals left out.
NODE_BUILTINS = frozenset(
    {
        "assert",
        "async_hooks",
        "buffer",
        "child_process",
        "cluster",
        "console",
        "constants",
        "crypto",
        "dgram",
        "diagnostics_channel",
        "dns",
        "domain",
        "events",
        "fs",
        "http",
        "http2",
        "https",
        "inspector",
        "module",
        "net",
        "os",
        "path",
        "perf_hooks",
        "process",
        "punycode",
        "querystring",
        "readline",
        "repl",
        "stream",
        "string_decoder",
        "sys",
        "timers",
        "tls",
        "trace_events",
        "tty",
        "url",
        "util",
        "v8",
        "vm",
        "wasi",
        "worker_threads",
        "zlib",
    }
)


@dataclass(frozen=True)
class Import:
    """One import: the module it names, None when computed, and the lines its statement spans."""

    specifier: str | None
    span: Span

    @property
    def relative(self) -> bool:
        """Whether it names a module by a path relative to the importer."""
        return self.specifier is not None and self.specifier.startswith(("./", "../"))


def find_imports(source: bytes) -> list[Import]:
    """Return every import in `source`, in source order."""
    found = []
    for node in walk(parse(source)):
        if node.type in LOADERS:
            specifier = node.child_by_field_name("source") or _required(node)
            if specifier is not None:
                found.append(Import(_literal(specifier), span_of(node)))
        elif node.type == "call_expression" and _loads(node):
            found.append(Import(_argument(node), span_of(_statement(node))))
    return found


def resolve(importer: str, specifier: str, sources: Collection[str]) -> str:
    """Return the path from the home a relative specifier of `importer` names.

    The first of the path, its `.js` read as `.ts`, the path with `.ts`, and
    its folder's `index.ts` that `sources` holds. When it holds none, a path
    that may lie past the home, a `.js` is still read as the `.ts` it is
    compiled from.
    """
    path = posixpath.normpath(posixpath.join(posixpath.dirname(importer), specifier))
    compiled = f"{path.removesuffix('.js')}.ts" if path.endswith(".js") else path
    candidates = (path, compiled, f"{path}.ts", f"{path}/index.ts")
    return next((candidate for candidate in candidates if candidate in sources), compiled)


def is_builtin(specifier: str) -> bool:
    """Whether a package specifier names one of Node's built-in modules."""
    return specifier.startswith(NODE_PREFIX) or package_of(specifier) in NODE_BUILTINS


def package_of(specifier: str) -> str:
    """Return the package a package specifier names: `@scope/name`, or its first segment."""
    parts = specifier.split("/")
    return "/".join(parts[:2]) if specifier.startswith("@") else parts[0]


def _required(statement: Node) -> Node | None:
    """Return the module string of an `import x = require(...)`; None for any other statement."""
    clauses = [child for child in statement.named_children if child.type == "import_require_clause"]
    strings = [
        child for clause in clauses for child in clause.named_children if child.type in STRINGS
    ]
    return strings[0] if strings else None


def _loads(call: Node) -> bool:
    """Whether a call loads a module: a dynamic `import(...)` or a `require(...)`."""
    function = call.child_by_field_name("function")
    return function is not None and (function.type == "import" or text(function) == "require")


def _argument(call: Node) -> str | None:
    """Return the module a loading call names: its first argument's literal, or None."""
    arguments = call.child_by_field_name("arguments")
    first = arguments.named_children[0] if arguments and arguments.named_children else None
    if first is None or first.type not in STRINGS or _interpolated(first):
        return None
    return _literal(first)


def _interpolated(string: Node) -> bool:
    return any(child.type == "template_substitution" for child in string.named_children)


def _literal(string: Node) -> str:
    """Return a string literal's value: its source with the quotes or backticks dropped."""
    return text(string)[1:-1]


def _statement(node: Node) -> Node:
    """Return the statement a node stands in, so a hit carries the whole line it reads on."""
    while node.parent is not None and node.parent.type not in {"program", "statement_block"}:
        node = node.parent
    return node
