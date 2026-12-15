import pytest
import importlib

from fastapi.testclient import TestClient


@pytest.fixture
def test_client(tmp_path, monkeypatch):
    test_db = tmp_path / "test_assignments.db"

    monkeypatch.setenv("ORDER_ROUTING_DB", str(test_db))

    import app.database as database
    import app.main as main

    importlib.reload(database)
    importlib.reload(main)

    with TestClient(main.app) as client:
        yield client