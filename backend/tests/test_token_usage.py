"""Historical token usage endpoints aggregate the TokenUsageLog table."""

import asyncio

from backend.models.database import TokenUsageLog, now_iso
from backend.models.engine import AsyncSessionLocal


def _log_calls(timestamp, *calls):
    async def _insert():
        async with AsyncSessionLocal() as db:
            for prompt, completion, cache_hit in calls:
                db.add(TokenUsageLog(
                    session_id="history-test", provider="ollama", model="llama3",
                    agent_type="history_test", prompt_tokens=prompt,
                    completion_tokens=completion, total_tokens=prompt + completion,
                    cache_hit=cache_hit, timestamp=timestamp,
                ))
            await db.commit()
    asyncio.run(_insert())


def _day(client, auth, date):
    response = client.get("/token-usage/history", params={"days": 1}, headers=auth)
    assert response.status_code == 200, response.text
    rows = {row["date"]: row for row in response.json()["rows"]}
    return rows.get(date, {"calls": 0, "total_tokens": 0, "cache_hits": 0})


def test_history_groups_calls_by_day_and_counts_cache_hits(client, auth):
    timestamp = now_iso()
    date = timestamp[:10]
    before = _day(client, auth, date)

    _log_calls(timestamp, (10, 5, False), (20, 10, True), (1, 1, True))

    after = _day(client, auth, date)
    assert after["calls"] - before["calls"] == 3
    assert after["total_tokens"] - (before["total_tokens"] or 0) == 47
    assert after["cache_hits"] - (before["cache_hits"] or 0) == 2
