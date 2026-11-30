"""Per-user runtime data (logs, our own hole settings): never inside the code folder.

Default %LOCALAPPDATA%\\SolidEdgeMCP; env SE_MCP_DATA overrides. Scratch documents stay in the scratch folder
(safety.DEFAULT_SCRATCH)."""
from __future__ import annotations

import os
from pathlib import Path

DATA_DIR = Path(os.environ.get("SE_MCP_DATA") or Path(os.environ.get("LOCALAPPDATA", Path.home())) / "SolidEdgeMCP")
LOG_DIR = DATA_DIR / "logs"
