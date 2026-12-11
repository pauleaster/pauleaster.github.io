from pathlib import Path

import pytest
from pytest_django.fixtures import Settings


@pytest.fixture(autouse=True)
def temporary_static_root(tmp_path: Path, settings: Settings) -> None:
    settings.STATIC_ROOT = tmp_path
