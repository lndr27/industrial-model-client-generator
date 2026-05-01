# Industrial Model TypeScript Generator — Plan

## Overview

A Python CLI tool that generates TypeScript source files from Cognite Data Fusion data models. The generated code provides a Prisma-like developer experience for querying Cognite data, producing typed interfaces and a client factory that delegates to a separate engine package.

## CLI

```bash
generator --project=xxx --data-model=xxx --version=latest --target=typescript
```

### Authentication

Three methods, checked in order:

1. **Prompt** — CLI prompts for bearer token or client_id + client_secret + cluster
2. **Config file** — YAML with credentials (for CI/dev convenience)
3. Env vars can override config file values

## Architecture

```
[Cognite API] → [Python Generator (Jinja2)] → [Generated .ts files]
                                                       ↓
                                              [Consumer project imports]
                                                       ↓
                                              [industrial-model-engine]
```

### Generator (Python)

- Built in Python using Jinja2 templates
- Connects to Cognite, fetches data model views
- Identifies native vs imported views (by owning data model)
- Renders TypeScript files organized by data model

### Engine (separate package: `industrial-model-engine`)

Exports shared types and runtime:

- `NodeId` — `{ externalId: string; space: string }`
- `Filters<T>` — generic filter operators
- `FilterNode` — filter tree with AND/OR/NOT
- `Paginated<T>` — `{ items: T[]; cursor?: string }`
- `QueryParams` — engine-level query contract
- `Engine` — engine instance type
- `query()` — executes queries against Cognite

### Generated Code

- Raw `.ts` files (not an npm package)
- Pre-formatted with `/* eslint-disable */` and formatter-ignore comments
- No classes — only interfaces, type aliases, and functions
- Imports core types from `industrial-model-engine`

## Output Structure

Per generator run (one data model):

```
generated/
  target-data-model/
    index.ts              # barrel export
    User.ts               # types + query params for User view
    Equipment.ts          # types + query params for Equipment view
    client.ts             # createClient(engine) factory
  imported-data-model/    # types only, no client
    index.ts
    Role.ts
```

- Only the target data model gets a `client.ts`
- Imported data model folders contain only type files for cross-references
- If the imported data model is later generated as a target, it overwrites the types-only folder (superset)

## Jinja2 Templates

| Template | Output | Description |
|---|---|---|
| `view.ts.j2` | `<ViewName>.ts` | All types for a single view |
| `client.ts.j2` | `client.ts` | `createClient` factory with all view methods |
| `index.ts.j2` | `index.ts` | Barrel export per data model folder |

## Generated Types (per view)

Each view file (`User.ts`) generates:

### 1. Base Interface

```typescript
export interface User {
  name: string
  email: string
  role: NodeId        // direct relation, unresolved
  roles: NodeId[]     // edge, unresolved
}
```

### 2. Include Type

```typescript
export type UserInclude = {
  role?: boolean
  roles?: boolean
}
```

- `true` = return full resolved view
- `false` / omitted = return `NodeId` (direct) or `NodeId[]` (edge)

### 3. Resolved Return Type

Conditional on `include` — uses `GetPayload`-style inference:

```typescript
// include: { role: true } → role is Role
// include: {} → role is NodeId
```

TypeScript conditional types handle this at compile time, zero runtime cost.

### 4. Where Type (filters)

```typescript
type UserWhere = {
  name?: Filters<string>
  email?: Filters<string>
  "role.name"?: Filters<string>    // dot notation, 1 level max
  AND?: UserWhere[]
  OR?: UserWhere[]
  NOT?: UserWhere
}
```

- Supports AND/OR/NOT logical combinators
- Dot notation for direct relation properties (1 level only)
- Template literal types provide autocomplete for dot-notation keys

### 5. FilterEdge Type

Filters applied to edge results (does NOT filter the root query):

```typescript
type UserFilterEdge = {
  roles?: {
    another?: Filters<string>
  }
}
```

### 6. Sort Type

```typescript
type UserSort = {
  [K in UserSortableKeys]?: "asc" | "desc"
}
```

- Typed, constrained to sortable properties only
- NOTE: needs a mapping of Cognite property types to sortable/not-sortable (TBD — may live in engine or be encoded during generation)

### 7. Query Params

```typescript
export type UserQueryParams<T extends UserInclude = {}> = {
  select?: Partial<Record<keyof UserScalars, boolean>>
  include?: T
  where?: UserWhere
  filterEdge?: UserFilterEdge
  sort?: UserSort
  limit?: number
  cursor?: string
}
```

## Generated Client

```typescript
// generated/target-data-model/client.ts
import { Engine } from 'industrial-model-engine'

export function createClient(engine: Engine) {
  return {
    user: {
      query: <T extends UserInclude>(params: UserQueryParams<T>) =>
        // transform DX params → engine QueryParams, call engine.query()
    },
    equipment: {
      query: <T extends EquipmentInclude>(params: EquipmentQueryParams<T>) =>
        // ...
    },
  }
}
```

### Behavior

- `query()` returns `Promise<Paginated<ResolvedType>>`
- `select` filters properties server-side but does NOT narrow the return type (v1)
- `include` conditionally narrows the return type via TypeScript generics
- Errors from the engine bubble up as-is
- Pagination is manual (consumer uses `cursor`)

## Scope

### v1 (this effort)

- Query operation only (`client.view.query()`)
- `where` with AND/OR/NOT + dot-notation (1 level)
- `include` with boolean (true = full, false = NodeId)
- `filterEdge` for edge result filtering
- `select` for property picking (no type narrowing)
- `sort` with typed sortable keys
- `limit` + `cursor` pagination

### Future

- Aggregate, upsert, delete operations
- `select` type narrowing on return type
- Auto-pagination helper
- Deep nesting (>1 level dot notation)
- Edge-specific query methods

## Open Items

- Cognite property type → sortable mapping: engine or generation-time?
- Exact engine `FilterNode` contract shape for AND/OR/NOT
- CLI framework choice (for Python CLI)
- Config file format and location
