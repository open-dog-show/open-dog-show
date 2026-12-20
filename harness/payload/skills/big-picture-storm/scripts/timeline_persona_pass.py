"""The big-picture-storm skill's persona script (ADR-0052, ADR-0054): step 3's pass, a thin entry.

Run from the Payload's uv project, as the skill's step 3 gives the command:
`uv run --directory <the project> python <this skill>/scripts/timeline_persona_pass.py
<target-root> <briefs-file> <debriefs-file> --board <board-file>`. A skill's
folder name is hyphenated, so the script is no importable module, and Python
puts its own folder on the path, not the project's: it adds the working
directory, which `uv run --directory` makes the project, and runs the persona
pass program, which reads the board's walked timeline.
"""

import runpy
import sys
from pathlib import Path

if __name__ == "__main__":
    sys.path.insert(0, str(Path.cwd()))
    runpy.run_module("payload.programs.persona_pass.program", run_name="__main__", alter_sys=True)
