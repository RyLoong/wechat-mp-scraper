# shadcn-vue Migration Design

**Date:** 2026-04-10

**Goal**

Migrate the existing `web/` frontend from hand-rolled UI primitives to the official `shadcn-vue` component system while keeping the current page structure, routes, and backend API contract unchanged.

**Scope**

- Keep the current top-level navigation as-is:
  - `Dashboard`
  - `Tasks`
- Keep `Task Detail` and `Article Detail` as routed detail pages, not top-level menu entries.
- Do not add new business features or new backend APIs in this migration.
- Do not expand the information architecture beyond the existing four views.

**Design Decisions**

1. Initialize `shadcn-vue` in `web/` using the official Vite flow and generate a real `components.json`.
2. Replace the current custom UI primitives under `web/src/components/ui/*` with CLI-generated `shadcn-vue` components.
3. Rebuild the existing four views on top of generated components:
   - `DashboardView`
   - `TasksView`
   - `TaskDetailView`
   - `ArticleDetailView`
4. Preserve existing data-fetching and routing code unless the component migration requires a local refactor.

**Component Set**

The migration should use official generated components for the current UI surface, at minimum:

- `button`
- `card`
- `dialog`
- `input`
- `label`
- `table`
- `tabs`
- `badge`
- `separator`

If navigation layout ergonomics require it, `sheet` may be added, but no new page-level features should be introduced.

**Constraints**

- Follow the official `shadcn-vue` Vite installation guidance from `https://www.shadcn-vue.com/docs/installation/vite`.
- The end state must be verifiable by `npm test` and `npm run build` inside `web/`.
- Existing frontend tests may be updated as needed, but they must continue to validate the current user-visible workflows.

**Success Criteria**

- `web/components.json` exists and is valid for `shadcn-vue`.
- The current hand-rolled UI primitives are no longer the active base layer for the migrated pages.
- The four current views render and behave correctly using generated `shadcn-vue` components.
- Frontend test suite passes.
- Production build passes.
