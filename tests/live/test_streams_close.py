"""Every SSE stream lets go of its hub follower however it ends (S1: leaked followers froze tables)."""

import asyncio
import uuid
from collections.abc import AsyncIterator
from functools import partial
from typing import Any

import pytest
from starlette.requests import ClientDisconnect

from app.live.hub import LiveHub, LiveMessage, hub
from app.live.sse import EventStreamResponse, game_stream, live_stream, user_stream
from app.live.table_stream import table_stream

STATE = LiveMessage(kind="state", rev=3, data='{"table": {"seats": []}}')


async def _quiet() -> None:
    return None


async def _no_rev() -> None:
    return None


@pytest.fixture
async def live(monkeypatch: pytest.MonkeyPatch) -> AsyncIterator[LiveHub]:
    monkeypatch.setattr(hub, "_ensure_listening", _quiet)
    yield hub
    await asyncio.gather(*list(hub._tasks), return_exceptions=True)
    await hub.close()


def _scope() -> dict[str, Any]:
    return {"type": "http", "asgi": {"spec_version": "2.4"}}


async def _receive() -> dict[str, Any]:
    await asyncio.Event().wait()
    return {}


def _send_failing_at(n: int) -> Any:
    """An ASGI send whose `n`th message (0 = the response start) finds the client gone."""
    sent = 0

    async def send(_: Any) -> None:
        nonlocal sent
        if sent == n:
            raise OSError("client gone")
        sent += 1

    return send


async def test_a_table_stream_closed_right_after_its_first_frame_leaves_no_follower(
    live: LiveHub,
) -> None:
    game_id = uuid.uuid4()
    queue = await live.subscribe_game("spades", game_id, viewer="u1")
    stream = table_stream(game_id, queue, STATE, send_first=True, on_ping=_no_rev)

    assert (await anext(stream)).startswith("event: state")
    await stream.aclose()

    assert game_id not in live._games
    assert live.seats_present(game_id) == frozenset()


@pytest.mark.parametrize("fails_at", [0, 1], ids=["before-the-body", "on-the-first-frame"])
async def test_a_response_the_client_leaves_early_leaves_no_follower(
    live: LiveHub, fails_at: int
) -> None:
    game_id = uuid.uuid4()
    queue = await live.subscribe_game("spades", game_id, viewer="u1")
    response = EventStreamResponse(
        table_stream(game_id, queue, STATE, send_first=True, on_ping=_no_rev),
        on_close=partial(live.unsubscribe_game, game_id, queue),
    )

    with pytest.raises(ClientDisconnect):
        await response(_scope(), _receive, _send_failing_at(fails_at))

    assert game_id not in live._games


async def test_the_other_streams_leave_no_follower_either(live: LiveHub) -> None:
    game_id, user_id = uuid.uuid4(), uuid.uuid4()
    game_queue = await live.subscribe_game("ishaara", game_id)
    link_queue = await live.subscribe(game_id, "token")
    user_queue = await live.subscribe_user(user_id)
    responses = [
        EventStreamResponse(
            game_stream(game_id, game_queue, STATE),
            on_close=partial(live.unsubscribe_game, game_id, game_queue),
        ),
        EventStreamResponse(
            live_stream(game_id, link_queue, STATE),
            on_close=partial(live.unsubscribe, game_id, link_queue),
        ),
        EventStreamResponse(
            user_stream(user_id, user_queue, "{}", _quiet),
            on_close=partial(live.unsubscribe_user, user_id, user_queue),
        ),
    ]

    for response in responses:
        with pytest.raises(ClientDisconnect):
            await response(_scope(), _receive, _send_failing_at(1))

    assert live.viewer_count() == 0
