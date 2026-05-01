# Industrial Model TypeScript Generator — Design Decisions Context

This document captures the full set of design decisions made during the planning phase.

## 1. Schema Source

**Decision:** Fetch data model schema directly from Cognite API at generation time (same as the Python generator). No local schema file.

**CLI invocation:**
```bash
generator --project=xxx --data-model=xxx --version=latest --target=typescript
```

## 2. Authentication

**Decision:** Three methods, kept simple for v1:

1. Prompt user for a bearer token OR client_id + client_secret
2. Read from a config file (YAML)
3. No device code/OAuth flow for now — too much complexity without knowing if the Cognite tenant supports it

The `az login`-style interactive flow was discussed but deferred in favor of simplicity.

## 3. No Classes

**Decision:** No TypeScript classes in generated output. Classes bloat bundled JS. Use interfaces, type aliases, and plain functions only. Zero runtime footprint for types.

## 4. Engine as Separate Package

**Decision:** A separate `industrial-model-engine` package provides all shared runtime:

- Core types: `NodeId`, `Filters<T>`, `FilterNode`, `Paginated<T>`, `QueryParams`
- Runtime: `query()` function, `Engine` type
- The generated code imports from this package

This keeps the generated code thin and focused on model-specific types.

## 5. Filter Combinators (AND/OR/NOT)

**Decision:** The engine's filter contract must support AND/OR/NOT. The original `FilterProperties[]` (implicit AND only) is insufficient.

New engine contract:
```typescript
type FilterNode = {
  AND?: FilterNode[]
  OR?: FilterNode[]
  NOT?: FilterNode
  property?: string
  filter?: { equals?, in?, notIn?, lt?, lte?, gt?, gte?, containsAny?, containsAll?, search? }
}
```

The engine is being co-developed, so we can change its contract as needed.

## 6. Dot Notation for Relation Filters

**Decision:** Support filtering by direct relation properties using dot notation:

```typescript
where: { "role.name": { equals: "Admin" } }
```

- Max depth: 1 level only (e.g., `"role.name"` but not `"role.department.name"`)
- TypeScript template literal types provide autocomplete
- Only for direct relations (single node references), not edges

Prisma doesn't support this (uses nested objects instead). We chose dot notation for better DX.

## 7. Select Behavior

**Decision:**
- All scalar properties returned by default when `select` is omitted
- `select` is opt-in to reduce payload
- Direct relations and edges are NOT included unless `include` is specified
- `select` does NOT narrow the TypeScript return type in v1 (server-side filtering only)

## 8. Include Behavior

**Decision:**
- `true` = return full resolved view (all properties of the related node)
- `false` / omitted = return `NodeId` (for direct relations) or `NodeId[]` (for edges)
- No intermediate "ref" option — kept simple for v1
- Three-tier include (`true` / `"ref"` / object with select) was discussed and deferred

TypeScript conditional types narrow the return type based on `include` values at compile time.

## 9. FilterEdge

**Decision:** `filterEdge` filters the RESULT SET of edges, not the root query. It does not reduce which parent nodes are returned — only which related items appear in the resolved edges.

Example: filtering which roles come back for each user, not filtering which users are returned.

## 10. Multi-Data-Model Output Structure

**Decision:** Each generator run targets one data model. Output is organized by owning data model:

```
generated/
  target-data-model/    # full output: types + client
  imported-data-model/  # types only
```

Cognite data models re-declare views from imported models, so the generator has full type info in a single fetch. Views are placed in folders based on their owning data model (identified by space).

Cross-references use relative imports (`../imported-data-model/Role`).

When the same data model is generated as both an import (types-only) and a target (full), the full generation overwrites — it's a superset.

## 11. Client Shape

**Decision:** Factory function pattern:

```typescript
export function createClient(engine: Engine) {
  return {
    user: { query: (params) => ... },
    equipment: { query: (params) => ... },
  }
}
```

- No classes
- Function name is always `createClient` (consumer uses import aliases for multiple data models)
- Views are flat properties on the client (no data model namespace prefix)
- Each view has methods; v1 only has `query`
- The method name is `query` (not `list` or `findMany`)

## 12. Transformation Layer

**Decision:** The generated functions receive the DX-friendly params and pass them to the engine. Ideally the DX params shape is close enough to the engine contract that minimal transformation is needed. Edge cases will be handled when they arise — no premature abstraction.

## 13. Generator Language

**Decision:** Python + Jinja2. Same toolchain as the existing Python generator. The generator is a dev tool, so the implementation language doesn't matter to consumers.

The existing Python package may change shape in the future, but we're locking in Python + Jinja2 as the approach for TypeScript generation as well.

## 14. Templates

**Decision:** One Jinja2 template per output file:

- `view.ts.j2` — all types for a single view
- `client.ts.j2` — createClient factory
- `index.ts.j2` — barrel export per folder

Minimal split — types for a view are tightly coupled, no benefit to separating them.

## 15. Output Formatting

**Decision:**
- Pre-formatted from templates (no post-generation prettier/formatter)
- Include comments to tell linters/formatters to ignore: `/* eslint-disable */` etc.
- Raw `.ts` files, not an npm package
- Consumer's project handles compilation

## 16. Sorting

**Decision:** Typed sort keys constrained to sortable properties only. Not all Cognite property types are sortable.

Open item: need a mapping of Cognite property types to sortable/not-sortable. May live in the engine or be encoded during generation.

## 17. Pagination

**Decision:** Return `Paginated<T>` with `items` and `cursor`. Manual cursor-based pagination. No auto-pagination helper in v1.

## 18. Error Handling

**Decision:** Errors from the engine bubble up as-is. No typed error wrapping in v1.

## 19. Scope

**v1:** Query only (`client.view.query()`)

**Deferred:**
- Aggregate, upsert, delete operations
- `select` return type narrowing
- Auto-pagination
- Deep nesting (>1 level)
- Edge-specific query methods
- OAuth device code flow for auth

## 20. Edges vs Direct Relations — Terminology

- **Direct relations** = a property pointing to another node (e.g., `User.role -> Role`). Always returns at least `NodeId`.
- **Edges** = many-to-many connections (e.g., `User -> roles[] -> Role[]`). Returns nothing unless included.

Both are controlled via `include`. `filterEdge` only applies to edges.

## 21. Reference Materials

- `example-01/` — Prisma-generated code showing type patterns (GetPayload, conditional types, filter types)
- `example-01/main.ts` — Engine contract draft (QueryParams, FilterProperties, etc.)
- `example-02/` — Existing Python generator with Jinja2 templates, Cognite SDK connection, view parsing
