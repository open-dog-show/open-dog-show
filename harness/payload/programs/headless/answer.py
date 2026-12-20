"""A headless step's answer read as the one JSON object its prompt asked for (ADR-0047).

A prompt that asks for a JSON answer gets it alone or in one fenced block,
and a model sometimes reasons in prose before that block: a recorded review
Verifier did, its verdict right. So the answer is the whole text, or the
whole text fenced, or else the one fenced block it holds; it is held to one
definition of the step's schema and returned as the object. Two fenced
blocks are no answer, since nothing says which one is meant. Anything else
is invalid, and the error names the answer's source, such as a Hole or a
Review class, so the step can say whose answer failed.
"""

import json
import re
from typing import TYPE_CHECKING, Any, cast

from payload.programs.schemas import ModelInvalidError, validate

if TYPE_CHECKING:
    from payload.programs.schemas import Definition

FENCED = re.compile(r"```[a-z]*\n(?P<content>.*)\n```", re.DOTALL)
BLOCK = re.compile(r"```[a-z]*\n(?P<content>.*?)\n```", re.DOTALL)


class AnswerInvalidError(Exception):
    """A model's answer is no JSON object of its schema; the message names whose answer it is."""


def json_answer(text: str, definition: Definition, source: str) -> dict[str, Any]:
    """Return the one JSON object `text` holds, fenced or not, once it fits `definition`.

    Raises:
        AnswerInvalidError: no JSON, or JSON that misfits `definition`; the message names `source`.
    """
    content = _content(text.strip())
    try:
        document = json.loads(content)
        validate(document, definition, source)
    except json.JSONDecodeError as broken:
        msg = f"{source}: not one JSON object: {broken}"
        raise AnswerInvalidError(msg) from broken
    except ModelInvalidError as invalid:
        raise AnswerInvalidError(str(invalid)) from invalid
    return cast("dict[str, Any]", document)


def _content(stripped: str) -> str:
    """Return what to read as the answer: the text, the text unfenced, or its one fenced block."""
    fenced = FENCED.fullmatch(stripped)
    if fenced:
        return fenced.group("content")
    if stripped.startswith(("{", "[")):
        return stripped
    blocks = BLOCK.findall(stripped)
    return blocks[0] if len(blocks) == 1 else stripped
