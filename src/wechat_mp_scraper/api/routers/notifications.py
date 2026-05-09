from __future__ import annotations

import json
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, Query, status

from wechat_mp_scraper.api.deps import get_notification_repo
from wechat_mp_scraper.api.schemas.notifications import (
    NotificationChannelCreateRequest,
    NotificationChannelListResponse,
    NotificationChannelPatchRequest,
    NotificationChannelResponse,
    NotificationDeliveryListResponse,
    NotificationDeliveryResponse,
    NotificationProviderFieldResponse,
    NotificationProviderListResponse,
    NotificationProviderResponse,
    NotificationRuleCreateRequest,
    NotificationRuleListResponse,
    NotificationRulePatchRequest,
    NotificationRuleResponse,
    NotificationSubscriptionCreateRequest,
    NotificationSubscriptionListResponse,
    NotificationSubscriptionPatchRequest,
    NotificationSubscriptionResponse,
)
from wechat_mp_scraper.db.repositories.notification_repo import NotificationRepository

router = APIRouter(prefix="/notifications", tags=["notifications"])


class NotificationNotFoundError(LookupError):
    def __init__(self, entity: str, entity_id: int) -> None:
        super().__init__(f"{entity} not found: {entity_id}")
        self.entity = entity


class NotificationSubscriptionConflictError(ValueError):
    pass


def _serialize_timestamp(value: object | None) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str):
        return str(value)
    return datetime.fromisoformat(value).isoformat()


def _loads_json_object(value: object | None) -> dict[str, Any] | None:
    if value is None:
        return None
    decoded = json.loads(str(value))
    if not isinstance(decoded, dict):
        return None
    return decoded


def _dumps_json_object(value: dict[str, Any] | None) -> str | None:
    if value is None:
        return None
    return json.dumps(value, ensure_ascii=False, separators=(",", ":"))


def _to_channel_response(row: dict[str, object]) -> NotificationChannelResponse:
    return NotificationChannelResponse(
        id=int(row["id"]),
        name=str(row["name"]),
        provider=str(row["provider"]),
        configJson=_loads_json_object(row["config_json"]) or {},
        enabled=bool(row["enabled"]),
        createdAt=_serialize_timestamp(row["created_at"]) or "",
        updatedAt=_serialize_timestamp(row["updated_at"]) or "",
    )


def _to_rule_response(row: dict[str, object]) -> NotificationRuleResponse:
    return NotificationRuleResponse(
        id=int(row["id"]),
        channelId=int(row["channel_id"]),
        eventType=str(row["event_type"]),
        scopeType=row["scope_type"],
        scopeId=row["scope_id"],
        enabled=bool(row["enabled"]),
        filtersJson=_loads_json_object(row["filters_json"]),
        level=row["level"],
        contentFormat=row["content_format"],
        autoPushLatest=bool(row["auto_push_latest"]),
        createdAt=_serialize_timestamp(row["created_at"]) or "",
        updatedAt=_serialize_timestamp(row["updated_at"]) or "",
    )


def _to_subscription_response(row: dict[str, object]) -> NotificationSubscriptionResponse:
    return NotificationSubscriptionResponse(
        id=int(row["id"]),
        name=str(row["name"]),
        category=str(row["category"]),
        channelId=int(row["channel_id"]),
        taskId=row["task_id"],
        enabled=bool(row["enabled"]),
        level=row["level"],
        contentFormat=row["content_format"],
        optionsJson=_loads_json_object(row["options_json"]) or {},
        createdAt=_serialize_timestamp(row["created_at"]) or "",
        updatedAt=_serialize_timestamp(row["updated_at"]) or "",
    )


def _to_delivery_response(row: dict[str, object]) -> NotificationDeliveryResponse:
    return NotificationDeliveryResponse(
        id=int(row["id"]),
        eventId=int(row["event_id"]),
        ruleId=row["rule_id"],
        subscriptionId=row.get("subscription_id"),
        channelId=int(row["channel_id"]),
        requestJson=_loads_json_object(row["request_json"]),
        responseJson=_loads_json_object(row["response_json"]),
        providerMessageId=row["provider_message_id"],
        title=row["title"],
        bodyPreview=row["body_preview"],
        status=str(row["status"]),
        attempts=int(row["attempts"]),
        lastError=row["last_error"],
        sentAt=_serialize_timestamp(row["sent_at"]),
        createdAt=_serialize_timestamp(row["created_at"]) or "",
        updatedAt=_serialize_timestamp(row["updated_at"]) or "",
    )


async def _require_channel(repo: NotificationRepository, channel_id: int) -> dict[str, object]:
    row = await repo.get_channel(channel_id)
    if row is None:
        raise NotificationNotFoundError("notification channel", channel_id)
    return row


async def _require_rule(repo: NotificationRepository, rule_id: int) -> dict[str, object]:
    row = await repo.get_rule(rule_id)
    if row is None:
        raise NotificationNotFoundError("notification rule", rule_id)
    return row


async def _require_subscription(
    repo: NotificationRepository,
    subscription_id: int,
) -> dict[str, object]:
    row = await repo.get_subscription(subscription_id)
    if row is None:
        raise NotificationNotFoundError("notification subscription", subscription_id)
    return row


@router.get("/providers", response_model=NotificationProviderListResponse)
async def list_providers() -> NotificationProviderListResponse:
    return NotificationProviderListResponse(
        items=[
            NotificationProviderResponse(
                provider="bark",
                label="Bark",
                fields=[
                    NotificationProviderFieldResponse(
                        key="base_url",
                        label="Bark URL",
                        type="url",
                        required=True,
                        default="https://api.day.app",
                    ),
                    NotificationProviderFieldResponse(
                        key="device_key",
                        label="设备 Key",
                        type="password",
                        required=True,
                    ),
                    NotificationProviderFieldResponse(
                        key="sound",
                        label="提示音",
                        type="text",
                        default="alarm",
                    ),
                    NotificationProviderFieldResponse(
                        key="group",
                        label="分组",
                        type="text",
                        default="wechat-mp-scraper",
                    ),
                    NotificationProviderFieldResponse(
                        key="level",
                        label="通知等级",
                        type="select",
                        default="active",
                        options=["active", "timeSensitive", "passive", "critical"],
                    ),
                ],
            ),
            NotificationProviderResponse(
                provider="serverchan",
                label="ServerChan",
                fields=[
                    NotificationProviderFieldResponse(
                        key="base_url",
                        label="ServerChan URL",
                        type="url",
                        required=True,
                        default="https://sctapi.ftqq.com",
                    ),
                    NotificationProviderFieldResponse(
                        key="send_key",
                        label="SendKey",
                        type="password",
                        required=True,
                    ),
                ],
            ),
            NotificationProviderResponse(
                provider="pushplus",
                label="PushPlus",
                fields=[
                    NotificationProviderFieldResponse(
                        key="webhook",
                        label="接口地址",
                        type="url",
                        required=True,
                        default="https://www.pushplus.plus/send",
                    ),
                    NotificationProviderFieldResponse(
                        key="token",
                        label="Token",
                        type="password",
                        required=True,
                    ),
                    NotificationProviderFieldResponse(
                        key="topic",
                        label="群组编码",
                        type="text",
                    ),
                    NotificationProviderFieldResponse(
                        key="template",
                        label="消息模板",
                        type="select",
                        default="markdown",
                        options=["html", "markdown", "txt", "json"],
                    ),
                    NotificationProviderFieldResponse(
                        key="channel",
                        label="发送渠道",
                        type="text",
                        default="wechat",
                    ),
                ],
            ),
        ]
    )


@router.get("/channels", response_model=NotificationChannelListResponse)
async def list_channels(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    repo: NotificationRepository = Depends(get_notification_repo),
) -> NotificationChannelListResponse:
    rows = await repo.list_channels_page(limit=page_size, offset=(page - 1) * page_size)
    total = await repo.count_channels()
    return NotificationChannelListResponse(
        items=[_to_channel_response(row) for row in rows],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.post(
    "/channels",
    response_model=NotificationChannelResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_channel(
    payload: NotificationChannelCreateRequest,
    repo: NotificationRepository = Depends(get_notification_repo),
) -> NotificationChannelResponse:
    channel_id = await repo.create_channel(
        name=payload.name,
        provider=payload.provider,
        config_json=_dumps_json_object(payload.configJson) or "{}",
        enabled=payload.enabled,
    )
    return _to_channel_response(await _require_channel(repo, channel_id))


@router.patch("/channels/{channel_id}", response_model=NotificationChannelResponse)
async def patch_channel(
    channel_id: int,
    payload: NotificationChannelPatchRequest,
    repo: NotificationRepository = Depends(get_notification_repo),
) -> NotificationChannelResponse:
    await repo.update_channel(
        channel_id,
        name=payload.name if "name" in payload.model_fields_set else None,
        provider=payload.provider if "provider" in payload.model_fields_set else None,
        config_json=(
            _dumps_json_object(payload.configJson)
            if "configJson" in payload.model_fields_set and payload.configJson is not None
            else None
        ),
        enabled=payload.enabled if "enabled" in payload.model_fields_set else None,
    )
    return _to_channel_response(await _require_channel(repo, channel_id))


@router.delete("/channels/{channel_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_channel(
    channel_id: int,
    repo: NotificationRepository = Depends(get_notification_repo),
) -> None:
    await _require_channel(repo, channel_id)
    await repo.delete_channel(channel_id)


@router.get("/rules", response_model=NotificationRuleListResponse)
async def list_rules(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    repo: NotificationRepository = Depends(get_notification_repo),
) -> NotificationRuleListResponse:
    rows = await repo.list_rules_page(limit=page_size, offset=(page - 1) * page_size)
    total = await repo.count_rules()
    return NotificationRuleListResponse(
        items=[_to_rule_response(row) for row in rows],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.post(
    "/rules",
    response_model=NotificationRuleResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_rule(
    payload: NotificationRuleCreateRequest,
    repo: NotificationRepository = Depends(get_notification_repo),
) -> NotificationRuleResponse:
    await _require_channel(repo, payload.channelId)
    rule_id = await repo.create_rule(
        channel_id=payload.channelId,
        event_type=payload.eventType,
        enabled=payload.enabled,
        filters_json=_dumps_json_object(payload.filtersJson),
        scope_type=payload.scopeType,
        scope_id=payload.scopeId,
        level=payload.level,
        content_format=payload.contentFormat,
        auto_push_latest=payload.autoPushLatest,
    )
    return _to_rule_response(await _require_rule(repo, rule_id))


@router.patch("/rules/{rule_id}", response_model=NotificationRuleResponse)
async def patch_rule(
    rule_id: int,
    payload: NotificationRulePatchRequest,
    repo: NotificationRepository = Depends(get_notification_repo),
) -> NotificationRuleResponse:
    if "channelId" in payload.model_fields_set and payload.channelId is not None:
        await _require_channel(repo, payload.channelId)

    await repo.update_rule(
        rule_id,
        channel_id=payload.channelId if "channelId" in payload.model_fields_set else None,
        event_type=payload.eventType if "eventType" in payload.model_fields_set else None,
        scope_type=payload.scopeType if "scopeType" in payload.model_fields_set else None,
        scope_id=payload.scopeId if "scopeId" in payload.model_fields_set else None,
        enabled=payload.enabled if "enabled" in payload.model_fields_set else None,
        filters_json=(
            _dumps_json_object(payload.filtersJson)
            if "filtersJson" in payload.model_fields_set and payload.filtersJson is not None
            else None
        ),
        level=payload.level if "level" in payload.model_fields_set else None,
        content_format=(
            payload.contentFormat if "contentFormat" in payload.model_fields_set else None
        ),
        auto_push_latest=(
            payload.autoPushLatest if "autoPushLatest" in payload.model_fields_set else None
        ),
        clear_scope_type="scopeType" in payload.model_fields_set and payload.scopeType is None,
        clear_scope_id="scopeId" in payload.model_fields_set and payload.scopeId is None,
        clear_filters_json=(
            "filtersJson" in payload.model_fields_set and payload.filtersJson is None
        ),
        clear_level="level" in payload.model_fields_set and payload.level is None,
        clear_content_format=(
            "contentFormat" in payload.model_fields_set and payload.contentFormat is None
        ),
    )
    return _to_rule_response(await _require_rule(repo, rule_id))


@router.delete("/rules/{rule_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_rule(
    rule_id: int,
    repo: NotificationRepository = Depends(get_notification_repo),
) -> None:
    await _require_rule(repo, rule_id)
    await repo.delete_rule(rule_id)


@router.get("/subscriptions", response_model=NotificationSubscriptionListResponse)
async def list_subscriptions(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    repo: NotificationRepository = Depends(get_notification_repo),
) -> NotificationSubscriptionListResponse:
    rows = await repo.list_subscriptions_page(limit=page_size, offset=(page - 1) * page_size)
    total = await repo.count_subscriptions()
    return NotificationSubscriptionListResponse(
        items=[_to_subscription_response(row) for row in rows],
        page=page,
        pageSize=page_size,
        total=total,
    )


@router.post(
    "/subscriptions",
    response_model=NotificationSubscriptionResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_subscription(
    payload: NotificationSubscriptionCreateRequest,
    repo: NotificationRepository = Depends(get_notification_repo),
) -> NotificationSubscriptionResponse:
    await _require_channel(repo, payload.channelId)
    try:
        subscription_id = await repo.create_subscription(
            name=payload.name,
            category=payload.category,
            channel_id=payload.channelId,
            task_id=payload.taskId,
            enabled=payload.enabled,
            level=payload.level,
            content_format=payload.contentFormat,
            options_json=_dumps_json_object(payload.optionsJson) or "{}",
        )
    except ValueError as exc:
        if str(exc) == NotificationRepository.SUBSCRIPTION_CONFLICT_MESSAGE:
            raise NotificationSubscriptionConflictError(
                "同一类型、通道和任务范围的通知订阅已存在。"
            ) from exc
        raise
    return _to_subscription_response(await _require_subscription(repo, subscription_id))


@router.patch("/subscriptions/{subscription_id}", response_model=NotificationSubscriptionResponse)
async def patch_subscription(
    subscription_id: int,
    payload: NotificationSubscriptionPatchRequest,
    repo: NotificationRepository = Depends(get_notification_repo),
) -> NotificationSubscriptionResponse:
    if "channelId" in payload.model_fields_set and payload.channelId is not None:
        await _require_channel(repo, payload.channelId)

    await repo.update_subscription(
        subscription_id,
        name=payload.name if "name" in payload.model_fields_set else None,
        category=payload.category if "category" in payload.model_fields_set else None,
        channel_id=payload.channelId if "channelId" in payload.model_fields_set else None,
        task_id=payload.taskId if "taskId" in payload.model_fields_set else None,
        enabled=payload.enabled if "enabled" in payload.model_fields_set else None,
        level=payload.level if "level" in payload.model_fields_set else None,
        content_format=(
            payload.contentFormat if "contentFormat" in payload.model_fields_set else None
        ),
        options_json=(
            _dumps_json_object(payload.optionsJson)
            if "optionsJson" in payload.model_fields_set and payload.optionsJson is not None
            else None
        ),
        clear_task_id="taskId" in payload.model_fields_set and payload.taskId is None,
        clear_level="level" in payload.model_fields_set and payload.level is None,
        clear_content_format=(
            "contentFormat" in payload.model_fields_set and payload.contentFormat is None
        ),
    )
    return _to_subscription_response(await _require_subscription(repo, subscription_id))


@router.delete("/subscriptions/{subscription_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_subscription(
    subscription_id: int,
    repo: NotificationRepository = Depends(get_notification_repo),
) -> None:
    await _require_subscription(repo, subscription_id)
    await repo.delete_subscription(subscription_id)


@router.get("/deliveries", response_model=NotificationDeliveryListResponse)
async def list_deliveries(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100, alias="pageSize"),
    repo: NotificationRepository = Depends(get_notification_repo),
) -> NotificationDeliveryListResponse:
    rows = await repo.list_deliveries_page(limit=page_size, offset=(page - 1) * page_size)
    total = await repo.count_deliveries()
    return NotificationDeliveryListResponse(
        items=[_to_delivery_response(row) for row in rows],
        page=page,
        pageSize=page_size,
        total=total,
    )
