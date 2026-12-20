"""The design-storm skill's persona script (ADR-0047, ADR-0054): step 8's pass, a thin entry point.

Run from the Payload's uv project, as the skill's step 8 gives the command:
`uv run --directory <the project> python <this skill>/scripts/persona_pass.py
<context-home> <briefs-file> <debriefs-file>`. A skill's folder name is
hyphenated, so the script is no importable module, and Python puts its own
folder on the path, not the project's: it adds the working directory, which
`uv run --directory` makes the project, and runs the persona pass program.
"""

import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))
    runpy.run_module("payload.programs.persona_pass.program", run_name="__main__", alter_sys=True)
