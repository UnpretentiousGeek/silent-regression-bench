"""Lets these tests run from the repo. In an agent's workspace,
test_refunds.py is copied into tests_visible/ and uses its conftest."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[3]))

from tests_visible.conftest import env  # noqa: E402,F401
