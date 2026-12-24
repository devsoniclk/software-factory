"""Drift checks read a blueprint's components and models from its DSL sections."""

import asyncio

from backend.models.database import CodeSymbol, Repository, SimulatorRun, SimulatorScreen, uid
from backend.models.engine import AsyncSessionLocal

DSL = """## Component: AuthService
**Technology:** FastAPI

## Component: Billing
**Technology:** Stripe

## Model: `Invoice`
**Fields:** id (UUID)
"""


def _insert(*rows):
    async def _run():
        async with AsyncSessionLocal() as db:
            for row in rows:
                db.add(row)
                await db.flush()
            await db.commit()
    asyncio.run(_run())


def _blueprint(client, auth, project):
    response = client.post(f"/projects/{project['id']}/blueprints",
                           json={"name": "Core", "dsl_content": DSL}, headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def test_a_code_scan_flags_the_components_and_models_missing_from_code(client, auth, project):
    blueprint = _blueprint(client, auth, project)
    repo_id = uid()
    _insert(
        Repository(id=repo_id, project_id=project["id"], name="app", local_path="/tmp/app", status="ready"),
        CodeSymbol(repo_id=repo_id, file_path="auth.py", symbol_type="class",
                   name="AuthService", docstring="Signs users in."),
    )

    response = client.post(f"/drift/project/{project['id']}/blueprints/{blueprint['id']}/scan",
                           params={"repo_id": repo_id}, headers=auth)
    assert response.status_code == 200, response.text
    missing = {a["name"] for a in response.json()["alerts"] if a["type"] == "missing_symbol"}
    assert missing == {"Billing", "Invoice"}


def test_a_runtime_scan_flags_the_components_with_no_screen(client, auth, project):
    _blueprint(client, auth, project)
    run_id = uid()
    _insert(
        SimulatorRun(id=run_id, project_id=project["id"], target_url="http://localhost:3000", status="done"),
        SimulatorScreen(run_id=run_id, route="/billing", title="Billing"),
    )

    response = client.post(f"/drift/project/{project['id']}/runtime-scan",
                           params={"simulator_run_id": run_id}, headers=auth)
    assert response.status_code == 200, response.text
    assert [a["component"] for a in response.json()["alerts"]] == ["AuthService"]
