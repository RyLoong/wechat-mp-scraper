from typing import Any, Annotated

from pydantic import BaseModel, StringConstraints


JsonObject = dict[str, Any]


class NotificationChannelCreateRequest(BaseModel):
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    ]
    provider: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    ]
    configJson: JsonObject
    enabled: bool = True


class NotificationChannelPatchRequest(BaseModel):
    name: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    ] = None
    provider: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    ] = None
    configJson: JsonObject | None = None
    enabled: bool | None = None


class NotificationChannelResponse(BaseModel):
    id: int
    name: str
    provider: str
    configJson: JsonObject
    enabled: bool
    createdAt: str
    updatedAt: str


class NotificationChannelListResponse(BaseModel):
    items: list[NotificationChannelResponse]
    page: int
    pageSize: int
    total: int


class NotificationProviderFieldResponse(BaseModel):
    key: str
    label: str
    type: str
    required: bool = False
    default: str | None = None
    options: list[str] | None = None


class NotificationProviderResponse(BaseModel):
    provider: str
    label: str
    fields: list[NotificationProviderFieldResponse]


class NotificationProviderListResponse(BaseModel):
    items: list[NotificationProviderResponse]


class NotificationRuleCreateRequest(BaseModel):
    channelId: int
    eventType: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    ]
    scopeType: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    ] = None
    scopeId: int | None = None
    enabled: bool = True
    filtersJson: JsonObject | None = None
    level: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=32),
    ] = None
    contentFormat: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=32),
    ] = None
    autoPushLatest: bool = False


class NotificationRulePatchRequest(BaseModel):
    channelId: int | None = None
    eventType: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    ] = None
    scopeType: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=64),
    ] = None
    scopeId: int | None = None
    enabled: bool | None = None
    filtersJson: JsonObject | None = None
    level: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=32),
    ] = None
    contentFormat: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=32),
    ] = None
    autoPushLatest: bool | None = None


class NotificationRuleResponse(BaseModel):
    id: int
    channelId: int
    eventType: str
    scopeType: str | None = None
    scopeId: int | None = None
    enabled: bool
    filtersJson: JsonObject | None = None
    level: str | None = None
    contentFormat: str | None = None
    autoPushLatest: bool
    createdAt: str
    updatedAt: str


class NotificationRuleListResponse(BaseModel):
    items: list[NotificationRuleResponse]
    page: int
    pageSize: int
    total: int


class NotificationSubscriptionCreateRequest(BaseModel):
    name: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    ]
    category: Annotated[
        str,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=32),
    ]
    channelId: int
    taskId: int | None = None
    enabled: bool = True
    level: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=32),
    ] = None
    contentFormat: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=32),
    ] = None
    optionsJson: JsonObject = {}


class NotificationSubscriptionPatchRequest(BaseModel):
    name: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=128),
    ] = None
    category: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=32),
    ] = None
    channelId: int | None = None
    taskId: int | None = None
    enabled: bool | None = None
    level: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=32),
    ] = None
    contentFormat: Annotated[
        str | None,
        StringConstraints(strip_whitespace=True, min_length=1, max_length=32),
    ] = None
    optionsJson: JsonObject | None = None


class NotificationSubscriptionResponse(BaseModel):
    id: int
    name: str
    category: str
    channelId: int
    taskId: int | None = None
    enabled: bool
    level: str | None = None
    contentFormat: str | None = None
    optionsJson: JsonObject
    createdAt: str
    updatedAt: str


class NotificationSubscriptionListResponse(BaseModel):
    items: list[NotificationSubscriptionResponse]
    page: int
    pageSize: int
    total: int


class NotificationDeliveryResponse(BaseModel):
    id: int
    eventId: int
    ruleId: int | None = None
    subscriptionId: int | None = None
    channelId: int
    requestJson: JsonObject | None = None
    responseJson: JsonObject | None = None
    providerMessageId: str | None = None
    title: str | None = None
    bodyPreview: str | None = None
    status: str
    attempts: int
    lastError: str | None = None
    sentAt: str | None = None
    createdAt: str
    updatedAt: str


class NotificationDeliveryListResponse(BaseModel):
    items: list[NotificationDeliveryResponse]
    page: int
    pageSize: int
    total: int
