"""The headless runner program (ADR-0047): one Model assignment's step, run headless on its model.

Run as `python -m payload.programs.headless.program <target-root> <key> <prompt-file>`.
The key's model is the effective one, the Payload's default or the target's
override in `harness.yml`. The prompt goes to that model through `claude -p`
at the target's root, and the answer is printed when that model gave it. A
refusal, or another model answering, halts the step: the program prints
`model unavailable` with the key, the model asked and the one that answered,
and exits 1. Turning that halt into the model-unavailable Stop is the
implement action's own program (`implement/program.py`), and naming both
models on a step's pull request or ticket is each calling program's. A key
off the list, a key assigned to `human`, and any other failure exit 2.
"""

import argparse
import sys
from pathlib import Path
from typing import TYPE_CHECKING

from payload.programs.headless.claude import ClaudeCli, HeadlessError
from payload.programs.headless.step import ModelUnavailableError, StepFailedError, ask
from payload.programs.model_assignment import AssignmentError, assigned_model

if TYPE_CHECKING:
    from collections.abc import Sequence

    from payload.programs.headless.claude import Headless

ANSWERED, HALTED, STEP_FAILED = 0, 1, 2


def main(argv: Sequence[str] | None = None, headless: Headless | None = None) -> int:
    """Run one step on its Model assignment; print its answer, or why it halted or failed."""
    parser = argparse.ArgumentParser(prog="headless", description=__doc__)
    parser.add_argument("root", type=Path, help="the target's root, where harness.yml is")
    parser.add_argument("key", help="the Model assignment key of the step, such as implement")
    parser.add_argument("prompt", type=Path, help="the file holding the step's prompt")
    arguments = parser.parse_args(argv)
    try:
        model = assigned_model(arguments.root, arguments.key)
        prompt = arguments.prompt.read_text(encoding="utf-8")
        answer = ask(headless or ClaudeCli(arguments.root), model, prompt)
    except ModelUnavailableError as halted:
        print(f"model unavailable: `{arguments.key}` {halted}", file=sys.stderr)  # noqa: T201 - the halt
        return HALTED
    except (AssignmentError, StepFailedError, HeadlessError, OSError) as failed:
        print(f"headless step `{arguments.key}` failed: {failed}", file=sys.stderr)  # noqa: T201 - why
        return STEP_FAILED
    print(answer.text)  # noqa: T201 - the answer
    return ANSWERED


if __name__ == "__main__":
    sys.exit(main())
