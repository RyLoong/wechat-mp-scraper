import pytest
import respx
from httpx import Response


@pytest.mark.asyncio
@respx.mock
async def test_bark_notifier_builds_request_from_message() -> None:
    from wechat_mp_scraper.notifier.bark import BarkNotifier
    from wechat_mp_scraper.notifier.models import NotificationLevel, NotificationMessage

    route = respx.post("https://api.day.app/push").mock(
        return_value=Response(200, json={"code": 200, "message": "success"})
    )

    notifier = BarkNotifier(device_key="test-key")
    try:
        await notifier.send(
            NotificationMessage(
                title="Build Complete",
                subtitle="Scraper Status",
                body="Fetch finished",
                url="https://example.com/run/1",
                group="scraper",
                icon="https://example.com/icon.png",
                sound="alarm",
                call=True,
                level=NotificationLevel.TIME_SENSITIVE,
            )
        )
    finally:
        await notifier.close()

    assert route.called
    request = route.calls[0].request
    assert request.headers["content-type"].startswith("application/json")
    assert request.content
    assert b'"device_key":"test-key"' in request.content
    assert b'"title":"Build Complete"' in request.content
    assert b'"subtitle":"Scraper Status"' in request.content
    assert b'"body":"Fetch finished"' in request.content
    assert b'"url":"https://example.com/run/1"' in request.content
    assert b'"group":"scraper"' in request.content
    assert b'"icon":"https://example.com/icon.png"' in request.content
    assert b'"sound":"alarm"' in request.content
    assert b'"call":"1"' in request.content
    assert b'"level":"timeSensitive"' in request.content


@pytest.mark.asyncio
@respx.mock
async def test_bark_notifier_raises_on_http_error() -> None:
    from wechat_mp_scraper.notifier.bark import BarkNotificationError, BarkNotifier
    from wechat_mp_scraper.notifier.models import NotificationMessage

    respx.post("https://api.day.app/push").mock(
        return_value=Response(500, text="server error")
    )

    notifier = BarkNotifier(device_key="test-key")
    try:
        with pytest.raises(
            BarkNotificationError,
            match="bark request failed with status 500: server error",
        ):
            await notifier.send(NotificationMessage(body="hello"))
    finally:
        await notifier.close()


@pytest.mark.asyncio
@respx.mock
async def test_bark_notifier_raises_on_non_success_response_code() -> None:
    from wechat_mp_scraper.notifier.bark import BarkNotificationError, BarkNotifier
    from wechat_mp_scraper.notifier.models import NotificationMessage

    respx.post("https://api.day.app/push").mock(
        return_value=Response(200, json={"code": 500, "message": "failed"})
    )

    notifier = BarkNotifier(device_key="test-key")
    try:
        with pytest.raises(BarkNotificationError, match="failed"):
            await notifier.send(NotificationMessage(body="hello"))
    finally:
        await notifier.close()


@pytest.mark.asyncio
@respx.mock
async def test_bark_notifier_adds_markdown_flag_when_requested() -> None:
    from wechat_mp_scraper.notifier.bark import BarkNotifier
    from wechat_mp_scraper.notifier.models import NotificationMessage

    route = respx.post("https://api.day.app/push").mock(
        return_value=Response(200, json={"code": 200, "message": "success"})
    )

    notifier = BarkNotifier(device_key="test-key")
    try:
        await notifier.send(
            NotificationMessage(
                title="Markdown",
                body="# Hello",
                markdown=True,
            )
        )
    finally:
        await notifier.close()

    assert route.called
    request = route.calls[0].request
    assert b'"markdown":"# Hello"' in request.content
    assert b'"body"' not in request.content
