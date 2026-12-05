"""Load .env into os.environ (stdlib only). Existing environment variables win."""

from __future__ import annotations

import os
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def git_info() -> dict:
    """Current commit, and whether the worktree has changes outside results/."""
    import subprocess

    def run(*args: str) -> str:
        return subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True).stdout

    dirty = [
        ln for ln in run("status", "--porcelain").splitlines() if not ln[3:].startswith("results/")
    ]
    return {"commit": run("rev-parse", "HEAD").strip(), "dirty": bool(dirty)}


def load_env(path: Path | None = None) -> None:
    path = path or ROOT / ".env"
    if not path.exists():
        return
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, value = line.split("=", 1)
        value = re.sub(r"\s+#.*$", "", value).strip().strip('"').strip("'")
        os.environ.setdefault(key.strip(), value)
