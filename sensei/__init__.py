"""Loads the Sprite's private settings file before any module reads the environment.

~/.sensei.env (or SENSEI_ENV_FILE) holds KEY=value lines such as ANTHROPIC_TOKEN and SUPABASE_CONN.
It lives only on the Sprite with mode 600, so secrets stay out of git, process arguments and the
service definition. Variables already set in the environment win.
"""
import os
from pathlib import Path


def _load_env_file(path):
    try:
        lines = Path(path).read_text().splitlines()
    except (FileNotFoundError, PermissionError):
        return
    for line in lines:
        line = line.strip()
        if line and not line.startswith("#") and "=" in line:
            key, value = line.split("=", 1)
            os.environ.setdefault(key.strip(), value.strip().strip('"').strip("'"))


_load_env_file(os.environ.get("SENSEI_ENV_FILE", Path.home() / ".sensei.env"))
