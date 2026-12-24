"""Friction events sent by the widget stay readable in the event list."""

import asyncio

from backend.models.database import FrictionEvent, uid
from backend.models.engine import AsyncSessionLocal


def _events(client, auth, project):
    response = client.get(f"/live-assist/project/{project['id']}/events", headers=auth)
    assert response.status_code == 200, response.text
    return response.json()


def test_an_event_needs_its_metadata_as_a_json_object(client, auth, project):
    for bad in ("not json", "[1, 2]", "null"):
        response = client.post("/live-assist/events", json={
            "project_id": project["id"], "event_type": "rage_click", "metadata_json": bad,
        })
        assert response.status_code == 422, bad

    response = client.post("/live-assist/events", json={
        "project_id": project["id"], "event_type": "rage_click", "metadata_json": '{"clicks": 4}',
    })
    assert response.status_code == 200, response.text
    assert [e["metadata"] for e in _events(client, auth, project)] == [{"clicks": 4}]


def test_an_event_stored_with_unreadable_metadata_still_lists(client, auth, project):
    async def _insert():
        async with AsyncSessionLocal() as db:
            db.add(FrictionEvent(id=uid(), project_id=project["id"], event_type="js_error",
                                 metadata_json="not json"))
            await db.commit()
    asyncio.run(_insert())

    assert [e["metadata"] for e in _events(client, auth, project)] == [{}]
