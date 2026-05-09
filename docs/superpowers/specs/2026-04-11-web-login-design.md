# Web Login Design

## Goal

Add a frontend-driven WeChat MP login flow that reuses the existing QR-code login implementation and persists the resulting global operator session into the same `data/session.json` file used by the CLI.

This design keeps the current system as a single-operator tool. It does not introduce browser-side authentication, user accounts, or per-user login state.

## Scope

In scope:

- Start login from the frontend.
- Display a QR code in the frontend.
- Poll login progress from the frontend.
- Persist the confirmed login into the existing global session file.
- Surface session availability clearly in the frontend.
- Reuse current `WechatMpLoginClient` and `SessionStore`.

Out of scope:

- Multi-user authentication.
- Storing WeChat cookies in the browser.
- OAuth abstractions or generic auth frameworks.
- Replacing the CLI login flow.

## User Experience

The frontend gets a dedicated `/login` route.

Page behavior:

1. On load, fetch the current global session status.
2. Also fetch the current in-flight login attempt, if one exists.
3. If a session is already available, show a success-state card and allow return to the dashboard.
4. If no session is available, offer a `Start Login` action.
5. Once started, show:
   - QR code image
   - QR URL fallback text
   - current login state
   - `Refresh QR` / `Cancel` actions
6. Poll until the flow reaches `success`, `expired`, `cancelled`, or `failed`.
7. On success, refresh session status and redirect back to `/`.

Dashboard and task-related entry points should show a clear CTA to `/login` whenever the session is missing or expired.

## Backend Architecture

### Existing Components Reused

- `wechat_mp_scraper.auth.login.WechatMpLoginClient`
- `wechat_mp_scraper.auth.session.SessionStore`
- `wechat_mp_scraper.api.routers.session`

### New Component

Add a small in-memory login coordinator under the frontend-facing API layer.

Suggested file:

- `src/wechat_mp_scraper/api/services/web_login_manager.py`

Responsibility:

- Own the lifecycle of one active QR login attempt.
- Prevent concurrent duplicate login attempts.
- Hold short-lived QR and status data for frontend polling.
- Save the confirmed session using `SessionStore`.

This manager is not a general service layer abstraction. It is a process-local coordinator for one operational feature.

## Data Model

Define a `WebLoginState` model with these fields:

- `loginId: str`
- `status: str`
- `qrcodeUrl: str | None`
- `qrcodeImageBase64: str | None`
- `createdAt: datetime`
- `expiresAt: datetime | None`
- `errorMessage: str | None`
- `sessionSaved: bool`

Backend-only fields may include:

- `context: LoginSessionContext`
- `task_handle` / background task metadata
- `last_polled_status`

## State Machine

Use a stable state set:

- `idle`
- `pending`
- `scanned`
- `confirmed`
- `success`
- `expired`
- `cancelled`
- `failed`

Rules:

- `pending`: QR prepared, waiting for scan.
- `scanned`: scanned in WeChat, waiting for user confirmation.
- `confirmed`: backend has observed confirmation and is finishing login persistence.
- `success`: session persisted successfully.
- `expired`: QR expired before confirmation.
- `cancelled`: user explicitly cancelled this login attempt.
- `failed`: unexpected backend error.

Only one active attempt may exist at any given time.

If an active attempt already exists in `pending`, `scanned`, or `confirmed`, creating a new attempt returns the existing one instead of starting a second flow.

## API Design

### Existing Endpoint

- `GET /api/v1/session/status`

No behavior change beyond making it part of the frontend login flow.

### New Endpoints

- `POST /api/v1/session/login`
  - Start or reuse the current login attempt.
- `GET /api/v1/session/login/current`
  - Return the current attempt if one exists.
- `GET /api/v1/session/login/{login_id}`
  - Return state for a specific attempt.
- `DELETE /api/v1/session/login/{login_id}`
  - Cancel an active attempt.

### Response Rules

Follow current API rules:

- Stable machine-readable `code`
- Human-readable `message`
- Proper HTTP status
- No cookie leakage

Error codes:

- `session_missing`
- `session_expired`
- `login_not_found`
- `login_in_progress`
- `login_expired`
- `login_cancelled`
- `login_failed`

## Background Execution Model

`POST /session/login` should:

1. Create `WechatMpLoginClient`
2. Prepare QR login
3. Fetch QR image bytes
4. Store QR metadata in the active state
5. Launch a background coroutine that:
   - polls scan state
   - transitions `pending -> scanned -> confirmed/success`
   - saves `SessionStore` on success
   - marks `expired/cancelled/failed` on terminal outcomes

The route itself must return quickly. The long-running polling loop must not block the request handler.

The manager should keep terminal states available for a short retention window so the frontend can still read the final outcome after refresh.

## Concurrency and Safety

- Protect the active login state with an async lock.
- Do not allow two concurrent starts to race.
- Ignore duplicate cancellation of already terminal states.
- Never log cookies, token values, or raw session payloads.
- If the process restarts, all in-flight login attempts are dropped; only `session.json` persists.

## Frontend Architecture

### New Route

- `frontend/src/views/LoginView.vue`
- route path: `/login`

### Frontend API additions

Extend `frontend/src/lib/api.ts` with:

- `getSessionStatus()`
- `startLogin()`
- `getCurrentLogin()`
- `getLogin(loginId)`
- `cancelLogin(loginId)`

### Frontend State Flow

On page mount:

1. Fetch session status.
2. Fetch current login.
3. If current login exists and is not terminal, start polling.

Polling behavior:

- Poll every 1-2 seconds.
- Stop on terminal state.
- On success, refetch session status, show success feedback, then redirect to `/`.

### UI Layout

Keep the current operational shadcn-vue style.

Suggested sections:

- status badge
- page title and short help text
- QR card
- progress/status card
- action row

The QR area must be constrained and readable on both desktop and mobile.

## Integration Points

### Dashboard

If session is unavailable:

- show `Login Required`
- provide direct link to `/login`

### Tasks / New Task

Before any action that needs live WeChat access:

- if session is missing, show a concise error state
- provide a direct path to `/login`

Do not silently retry login from those pages.

## Testing Strategy

### Backend

- manager creates a login attempt and returns QR metadata
- repeated `POST /session/login` reuses the active attempt
- successful completion writes `session.json`
- expired attempt transitions to `expired`
- cancelled attempt transitions to `cancelled`
- `GET current` returns null/empty when no active attempt exists

### Frontend

- `/login` renders initial session state
- clicking start shows QR and polling state
- state transitions update the page correctly
- success redirects to dashboard
- existing active attempt resumes after reload

## Rollout Notes

- Keep CLI login untouched.
- The frontend login is an additional operator path, not a replacement.
- This feature depends on the backend process staying alive during polling.
- Since the login coordinator is in-memory, this is acceptable for the current single-instance deployment model.
