"""Solid Edge MCP server: drives a running Siemens Solid Edge 2026 session through COM."""

import os

os.environ.setdefault("OPENBLAS_NUM_THREADS", "4")           # numpy's many small matrices take three times as long on all cores

__version__ = "1.0.5"
