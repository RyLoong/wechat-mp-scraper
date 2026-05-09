from __future__ import annotations

import hashlib
import json
from typing import Protocol

from wechat_mp_scraper.notifier.models import NotificationLevel, NotificationMessage


class NotificationDispatchError(RuntimeError):
    """Raised when notification dispatch cannot be completed."""


class NotificationProvider(Protocol):
    async def send(
        self,
        *,
        message: NotificationMessage,
        channel_config: dict[str, object],
    ) -> None: ...


class NotificationProviderRegistry:
    def __init__(self, providers: dict[str, NotificationProvider]) -> None:
        self._providers = dict(providers)

    def get(self, backend: str) -> NotificationProvider:
        provider = self._providers.get(backend)
        if provider is None:
            raise NotificationDispatchError(f"unsupported notification backend: {backend}")
        return provider


class NotificationDispatcher:
    def __init__(
        self,
        *,
        repo,
        provider_registry: NotificationProviderRegistry,
        max_attempts: int = 3,
    ) -> None:
        self._repo = repo
        self._provider_registry = provider_registry
        self._max_attempts = max_attempts

    async def dispatch_pending(self, *, limit: int = 20) -> dict[str, int]:
        processed = 0
        sent = 0
        failed = 0
        events = await self._repo.list_pending_events(limit=limit)
        for event in events:
            processed += 1
            event_id = int(event["id"])
            await self._repo.mark_event_processing(event_id)
            try:
                delivered = await self._dispatch_event(event)
                sent += delivered
                await self._repo.mark_event_done(event_id)
            except Exception as exc:
                failed += 1
                attempts = int(event.get("attempts") or 0) + 1
                await self._repo.mark_event_failed(
                    event_id,
                    error_msg=str(exc),
                    retry=attempts < self._max_attempts,
                )
        return {"processed": processed, "sent": sent, "failed": failed}

    async def _dispatch_event(self, event: dict[str, object]) -> int:
        event_type = str(event["event_type"])
        scope_type = str(event["scope_type"])
        scope_id = event.get("scope_id")
        normalized_scope_id = int(scope_id) if scope_id is not None else None
        payload = _loads_payload(str(event.get("payload_json") or "{}"))
        subscriptions = await self._repo.list_matching_subscriptions(
            event_type=event_type,
            scope_type=scope_type,
            scope_id=normalized_scope_id,
        )
        delivered = 0
        first_error: Exception | None = None
        dispatched_targets: set[str] = set()
        for subscription in _sort_subscriptions_by_specificity(subscriptions, normalized_scope_id):
            channel = await self._repo.get_channel(int(subscription["channel_id"]))
            if channel is None or not channel.get("enabled"):
                continue
            channel_config = _loads_payload(str(channel.get("config_json") or "{}"))
            target_key = _channel_target_key(str(channel["backend"]), channel_config)
            if target_key in dispatched_targets:
                continue
            dispatched_targets.add(target_key)

            message = _build_message(
                event_type=event_type,
                payload=payload,
                subscription=subscription,
            )
            delivery_id = await self._repo.create_delivery(
                event_id=int(event["id"]),
                subscription_id=int(subscription["id"]),
                channel_id=int(channel["id"]),
                title=message.title,
                body_preview=message.body[:200],
            )
            try:
                provider = self._provider_registry.get(str(channel["backend"]))
                await provider.send(
                    message=message,
                    channel_config=channel_config,
                )
            except Exception as exc:
                await self._repo.mark_delivery_failed(delivery_id, error_msg=str(exc))
                if first_error is None:
                    first_error = exc
                continue

            await self._repo.mark_delivery_success(delivery_id)
            delivered += 1

        if first_error is not None and delivered == 0:
            raise first_error
        return delivered


def _loads_payload(raw: str) -> dict[str, object]:
    payload = json.loads(raw)
    if not isinstance(payload, dict):
        raise NotificationDispatchError("notification payload must be an object")
    return payload


def _channel_target_key(backend: str, channel_config: dict[str, object]) -> str:
    canonical_config = json.dumps(channel_config, ensure_ascii=False, sort_keys=True, separators=(",", ":"))
    digest = hashlib.sha256(canonical_config.encode("utf-8")).hexdigest()
    return f"{backend}:{digest}"


def _sort_subscriptions_by_specificity(
    subscriptions: list[dict[str, object]],
    scope_id: int | None,
) -> list[dict[str, object]]:
    def sort_key(subscription: dict[str, object]) -> tuple[int, int]:
        task_id = subscription.get("task_id")
        is_specific = scope_id is not None and task_id == scope_id
        return (0 if is_specific else 1, int(subscription["id"]))

    return sorted(subscriptions, key=sort_key)


def _build_message(
    *,
    event_type: str,
    payload: dict[str, object],
    subscription: dict[str, object],
) -> NotificationMessage:
    level = NotificationLevel(str(subscription.get("level") or NotificationLevel.ACTIVE.value))
    if event_type == "new_articles":
        return _build_new_articles_message(
            payload=payload,
            subscription=subscription,
            level=level,
        )
    if event_type == "session_expired":
        return NotificationMessage(
            title="微信登录已失效",
            body=str(payload.get("message") or "微信登录 session 已失效，请重新登录。"),
            level=level,
            call=level in {NotificationLevel.TIME_SENSITIVE, NotificationLevel.CRITICAL},
        )
    if event_type == "task_failed":
        task_name = str(payload.get("task_name") or "任务")
        error_msg = str(payload.get("error_msg") or "unknown error")
        return NotificationMessage(
            title=f"{task_name} 执行失败",
            body=error_msg,
            level=level,
        )
    title = str(payload.get("title") or event_type)
    body = str(payload.get("body") or json.dumps(payload, ensure_ascii=False))
    return NotificationMessage(title=title, body=body, level=level)


def _build_new_articles_message(
    *,
    payload: dict[str, object],
    subscription: dict[str, object],
    level: NotificationLevel,
) -> NotificationMessage:
    latest_article = payload.get("latest_article")
    options = _loads_subscription_options(subscription)
    articles = payload.get("articles")
    if not isinstance(articles, list):
        articles = []
    count = int(payload.get("new_count") or len(articles))
    if options.get("auto_push_latest") and count == 1 and isinstance(latest_article, dict):
        return NotificationMessage(
            title=str(latest_article.get("title") or "新文章"),
            body=str(latest_article.get("body") or ""),
            url=latest_article.get("url"),
            markdown=bool(latest_article.get("markdown")),
            level=level,
        )

    task_name = str(payload.get("task_name") or "任务")
    lines: list[str] = []
    for item in articles[:3]:
        if not isinstance(item, dict):
            continue
        title = str(item.get("title") or "")
        url = str(item.get("url") or "")
        lines.append(f"{title} {url}".strip())
    return NotificationMessage(
        title=f"{task_name} 新增 {count} 篇文章",
        body="\n".join(lines) if lines else f"{task_name} 新增 {count} 篇文章",
        level=level,
    )


def _loads_subscription_options(subscription: dict[str, object]) -> dict[str, object]:
    options = subscription.get("options_json")
    if options is None:
        return {}
    decoded = json.loads(str(options))
    if not isinstance(decoded, dict):
        return {}
    return decoded
