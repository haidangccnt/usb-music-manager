import os
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "tests"))
os.environ["USBMM_DATA"] = tempfile.mkdtemp(prefix="usbmm_test_data_")

import pytest  # noqa: E402


@pytest.fixture
def db(tmp_path):
    from usbmm.db import Database
    d = Database(tmp_path / "lib.db")
    yield d
    d.close()
