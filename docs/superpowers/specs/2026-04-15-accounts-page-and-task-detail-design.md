# Accounts Page And Task Detail Design

## Goal

Adjust the frontend information architecture so account/login management has its own first-class page, while keeping the current backend login model unchanged.

This change also refines `Task Detail` so article output is easier to inspect before reading execution logs.

## Scope

In scope:

- Swap `Articles` and `Recent runs` in `Task Detail`.
- Change `Recent runs` pagination to 5 rows per page.
- Add a top-level `Accounts` page in the sidebar.
- Reuse the existing `/login` page as the entry point for restoring the shared WeChat MP session.
- Represent the current login state as a shared-session record in an accounts table.

Out of scope:

- Real multi-account backend support.
- Multiple persisted session files.
- Binding tasks to different login accounts.
- Changing `WebLoginManager`, `SessionStore`, or the backend session contract.

## Product Constraint

The backend still has exactly one shared operator session stored in `data/session.json`.

Even though the UI introduces an `Accounts` page and table structure, this page must clearly communicate that the current model is a shared session, not a true multi-account system.

The frontend must not imply that multiple independent login identities are already supported.

## User Experience

### Accounts Navigation

Add `Accounts` as a top-level sidebar item alongside:

- `Dashboard`
- `Tasks`
- `Accounts`

`/login` remains a dedicated workflow route, but it is not a top-level navigation item.

### Accounts Page

The new page acts as the operational home for login management.

Behavior:

1. Fetch the existing session status from `/api/v1/session/status`.
2. Render a table with one logical record representing the shared session.
3. Show a `Login` or `Re-login` action that routes to `/login`.
4. Keep page copy explicit that this is the shared operator session.

Suggested row shape:

- `Name`: `Shared Operator`
- `Type`: `Shared Session`
- `Status`: `available`, `missing`, or `invalid`
- `Token`: `present` or `missing`
- `Storage`: `data/session.json`
- `Action`: `Login` or `Re-login`

The page should not collapse into an empty state when no session exists. The table remains structurally stable with one shared-session row.

### Login Page

Keep the current `Operator Login` page and interaction model.

Changes:

- It is launched from `Accounts`.
- On successful login, redirect to `/accounts` instead of `/`.

This keeps the user in the same operational area where login state is being managed.

### Task Detail

Adjust the page order:

1. Task metadata cards
2. `Articles`
3. `Recent runs`

Reasoning:

- Article output is the main product result.
- Execution logs are still important, but secondary for routine usage.

`Recent runs` should show 5 rows per page instead of 10.

The article list pagination remains unchanged.

## Frontend Architecture

### New Route

Add a new routed page:

- `frontend/src/views/AccountsView.vue`
- path: `/accounts`

### Router Changes

Update router definitions so:

- `/accounts` uses the main shell layout
- `/login` still uses the plain layout

### Sidebar Changes

Update the sidebar navigation to include `Accounts`.

Route matching should treat `/accounts` as its own active section and keep `/login` outside the top-level nav.

### API Reuse

The new page should reuse the existing frontend API contract:

- `getSessionStatus()`

No new backend endpoints are required for this iteration.

The accounts table row is a frontend projection of the existing session status response.

## UI Layout

### Accounts Page Layout

Follow the existing shadcn-vue operational layout style.

Suggested sections:

- page badge and title
- short explanatory copy about the shared session model
- primary action button: `Login` or `Re-login`
- one main card containing the accounts table

The table should use existing `Table` primitives and keep actions compact.

### Status Presentation

Use `Badge` variants for the session state:

- `available`: positive / default-secondary tone
- `missing`: warning / outline tone
- `invalid`: warning or error-adjacent tone

Token presence should be shown separately from overall status so users can quickly see whether the session file exists but is incomplete.

## Copy Rules

The following language should be used consistently:

- `Shared session`
- `Shared operator`
- `Login`
- `Re-login`

Avoid copy such as:

- `Account switch`
- `Multi-account`
- `Choose active account`

Those phrases would misrepresent the current backend capability.

## Testing Strategy

Frontend tests should cover:

- `Task Detail` renders `Articles` before `Recent runs`
- `Recent runs` pagination uses 5 rows per page
- `Accounts` route renders
- `Accounts` page shows the shared-session row from session status
- `Accounts` page shows `Login` when session is missing
- `Accounts` page shows `Re-login` when session is available
- `/login` redirects to `/accounts` on success

## Risks And Guardrails

### Risk: misleading multi-account expectation

Mitigation:

- Explicit `shared session` labeling in title, description, row type, and storage column.

### Risk: frontend diverges from backend reality

Mitigation:

- Reuse only `/api/v1/session/status`
- Do not add fake backend identifiers or pretend there are multiple session records

### Risk: navigation drift from UI source of truth

Mitigation:

- Update `frontend/UI_GUIDELINES.md` to reflect the new top-level `Accounts` page before implementation

## Implementation Notes

This is a frontend-only information-architecture change.

The backend remains:

- one `SessionStore`
- one `data/session.json`
- one active web login flow

If true multi-account support is added later, this page can evolve from a projected single-row table into a real account list without having to redesign the navigation model again.
