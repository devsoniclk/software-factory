"""Test fixtures.

The backend writes a SQLite database and an API key file under the user's home
directory, so the tests point STUDIO_HOME at a throwaway directory before the
settings module is imported. Every test then talks to the real app through the
real lifespan (schema creation, template seeding, plugin seeding).
"""

import os
import shutil
import tempfile

_TMP_HOME = tempfile.mkdtemp(prefix="studio-tests-")
os.environ["STUDIO_HOME"] = _TMP_HOME

import pytest  # noqa: E402
from fastapi.testclient import TestClient  # noqa: E402

from backend.api.app import app  # noqa: E402
from backend.config.settings import settings  # noqa: E402


@pytest.fixture(scope="session")
def client():
    # The API only answers to loopback host names, so talk to it as localhost.
    with TestClient(app, base_url="http://localhost") as test_client:
        yield test_client


@pytest.fixture(scope="session")
def auth():
    return {"X-API-Key": settings.api_key}


@pytest.fixture()
def project(client, auth):
    response = client.post(
        "/projects",
        json={"name": "Test project", "description": "created by a test"},
        headers=auth,
    )
    assert response.status_code == 200, response.text
    return response.json()


@pytest.fixture(scope="session", autouse=True)
def _cleanup_tmp_home():
    yield
    shutil.rmtree(_TMP_HOME, ignore_errors=True)
