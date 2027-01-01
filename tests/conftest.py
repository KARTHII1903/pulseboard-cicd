"""Give each pytest process a private SQLite database, regardless of local config."""

import os
from pathlib import Path
from tempfile import TemporaryDirectory

import pytest

_scratch = TemporaryDirectory(prefix="pulseboard-tests-")
os.environ["DATABASE_URL"] = f"sqlite:///{Path(_scratch.name) / 'test.db'}"
os.environ["PROBE_TARGETS"] = "Test|https://test.invalid"


@pytest.fixture(autouse=True)
def empty_history():
    from app.db import Base, engine

    assert Path(engine.url.database).resolve().parent == Path(_scratch.name).resolve()
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)
    yield
    engine.dispose()
