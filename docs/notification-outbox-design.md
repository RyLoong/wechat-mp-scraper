# Notification Outbox Design

## Overview

Notifications use an outbox model:

```text
business flow -> notification_events -> NotificationDispatcher -> provider -> delivery record
```

Business services do not call Bark, ServerChan, or future platforms directly. They create
`notification_events`. The scheduler process periodically dispatches pending events by matching
enabled `notification_rules` to enabled `notification_channels`.

## Tables

- `notification_channels`: delivery platform and platform config.
- `notification_rules`: event routing rules for `system` or `task` scope.
- `notification_events`: durable outbox events produced by business flows.
- `notification_deliveries`: one delivery attempt/result per event, rule, and channel.

`notification_channels.config_json` stores provider-specific config. This keeps the schema stable
when adding platforms.

## Current Events

- `new_articles`: task scope, emitted when a task inserts new articles.
- `session_expired`: task/system scope, emitted when the WeChat session is missing or expired.
- `task_failed`: task scope, emitted when a task fails with a non-session error.

## API Surface

Notification management is exposed under `/api/v1/notifications`:

- `GET /channels`: paginated channel list.
- `POST /channels`: create a channel.
- `PATCH /channels/{id}`: patch channel fields.
- `GET /rules`: paginated rule list.
- `POST /rules`: create a rule.
- `PATCH /rules/{id}`: patch rule fields.
- `GET /deliveries`: paginated delivery history.

List endpoints use `page` and `pageSize`; `pageSize` is capped at 100.

Channel configs are accepted as JSON objects and stored as compact JSON strings in SQLite. Secrets
are currently stored in the local SQLite database because this project is single-node and in active
development. If the project grows into a multi-user service, encrypt sensitive provider config at
rest and redact it in API responses.

## Retry Behavior

When a provider send fails, the dispatcher marks the delivery as failed and requeues the event while
the event attempt count is below `max_attempts`. After the final attempt, the event is marked failed.
The scheduler owns periodic dispatch, so task execution remains decoupled from provider latency.

## Current Providers

- `bark`
- `serverchan`

Providers live behind `NotificationProviderRegistry`. To add a platform:

1. Add a provider class in `src/wechat_mp_scraper/services/notification_providers.py` or a focused
   provider module.
2. Validate/read its `channel_config`.
3. Register it in `create_default_provider_registry`.
4. Add provider tests and dispatcher tests.
5. Add UI/config support for creating `notification_channels`.

## Compatibility Bootstrap

The scheduler bootstraps one default channel and default rules from existing `config.yaml`
`notifications` settings. This keeps existing Bark/ServerChan config useful while moving task
notification delivery to the outbox.
