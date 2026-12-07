"""Bootstrap must be safe to run without settings or a prior environment file."""

import os
import subprocess
import sys
from pathlib import Path

from dotenv import dotenv_values


def test_init_creates_distinct_secrets_and_never_overwrites(tmp_path):
    environment = {**os.environ, "PYTHONPATH": str(Path(__file__).resolve().parents[1])}
    command = [sys.executable, "-m", "ipgs.cli", "init"]
    first = subprocess.run(command, cwd=tmp_path, env=environment, capture_output=True, text=True)
    assert first.returncode == 0
    original = (tmp_path / ".env").read_bytes()
    values = dotenv_values(tmp_path / ".env")
    assert len(values["MERCHANT_API_KEY"]) > 32
    assert values["MERCHANT_API_KEY"] != values["ADMIN_API_KEY"]
    again = subprocess.run(command, cwd=tmp_path, env=environment, capture_output=True, text=True)
    assert again.returncode == 1
    assert (tmp_path / ".env").read_bytes() == original
    assert values["MERCHANT_API_KEY"] not in first.stdout
