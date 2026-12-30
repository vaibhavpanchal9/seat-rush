"""The service answers."""

import os
import subprocess
import sys

import pytest
from fastapi.testclient import TestClient

from app.main import app


def test_health_answers():
    response = TestClient(app).get("/health")

    assert response.status_code == 200
    assert response.json() == {"status": "up", "commit": "unknown"}


@pytest.mark.parametrize(
    ("sent", "shown"), [("7ac2c8a51843dc41c462eb6d7567a404e4792ae9", "7ac2c8a"), ("", "unknown")]
)
def test_health_names_the_commit(sent, shown):
    code = "from app.main import COMMIT; print(COMMIT)"
    found = subprocess.run(
        [sys.executable, "-c", code],
        env=os.environ | {"RENDER_GIT_COMMIT": sent},
        capture_output=True,
        text=True,
        check=True,
    )
    assert found.stdout.strip() == shown
