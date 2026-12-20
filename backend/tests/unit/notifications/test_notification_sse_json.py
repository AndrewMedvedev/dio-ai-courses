import asyncio
import json
from types import SimpleNamespace
from unittest.mock import AsyncMock
from uuid import uuid4

import pytest
from ddf.application.dtos import Page
from ddf.domain.vo import Email
from sse_starlette.event import ServerSentEvent

from src.iam.application.dtos import Identity, IdentityType
from src.notifications.api.v1 import notifications
from src.notifications.domain.entities import Notification
from src.notifications.domain.vo import NotificationType


@pytest.mark.asyncio
async def test_notification_sse_data_is_json_for_initial_and_queued_events(monkeypatch):
    user_id = uuid4()
    identity = Identity(
        id=user_id,
        type=IdentityType.USER,
        organization_id=uuid4(),
        permissions=frozenset(),
        roles=frozenset(),
    )
    initial = Notification(
        email=Email("learner@example.com"),
        user_id=user_id,
        title="Initial",
        message="Initial message",
        type=NotificationType.COURSE_INVITED,
    )
    queued = Notification(
        email=Email("learner@example.com"),
        user_id=user_id,
        title="Queued",
        message="Queued message",
        type=NotificationType.COURSE_INVITED,
    )
    queue = asyncio.Queue()
    repository = AsyncMock()
    repository.get_by_user.return_value = SimpleNamespace(items=[initial])
    manager = SimpleNamespace(connect=AsyncMock(), disconnect=AsyncMock())
    monkeypatch.setattr(notifications, "sse_manager", manager)
    request = SimpleNamespace(is_disconnected=AsyncMock(side_effect=[False, True]))
    stream_response = await notifications.notification_stream(
        request=request,
        identity=identity,
        repository=repository,
        pagination=notifications.NotificationStreamPagination(),
    )
    generator = stream_response.body_iterator
    initial_event = await anext(generator)
    connected_queue = manager.connect.await_args.args[1]
    await connected_queue.put(queued)
    queued_event = await anext(generator)
    await generator.aclose()

    for event, title in ((initial_event, "Initial"), (queued_event, "Queued")):
        assert isinstance(event, ServerSentEvent)
        encoded = event.encode().decode()
        event_data = encoded.split("data: ", maxsplit=1)[1].split("\r\n", maxsplit=1)[0]
        payload = json.loads(event_data)
        assert payload["type_"] == "notification"
        assert payload["notification"]["title"] == title

    repository.get_by_user.assert_awaited_once_with(
        user_id=user_id,
        pagination=notifications.NotificationStreamPagination(),
        unread_only=True,
    )
    manager.disconnect.assert_awaited_once_with(user_id, connected_queue)
