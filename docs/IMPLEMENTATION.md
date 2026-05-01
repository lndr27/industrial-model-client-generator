# Industrial Model TypeScript Generator — Implementation Plan

## Overview

This document describes how to implement the Python-based generator that produces TypeScript files from Cognite Data Fusion data models.

## Reuse from Existing Python Generator (example-02)

The following modules are reused directly or with minimal adaptation:

- **`config.py`** — YAML config loading, CogniteClient authentication setup
- **`helpers.py`** — Name conversion utilities (to_pascal, to_snake, to_camel)
- **`models.py`** — `ViewDefinition` and `FieldDefinition` parsing from Cognite SDK views
  - `regular_fields` — primitives + NodeId for relations (base/unresolved types)
  - `complete_fields` — primitives + resolved view types for relations
  - Search and aggregate fields are ignored for v1

## Type Mapping

| Cognite Type | TypeScript Type |
|---|---|
| text | `string` |
| boolean | `boolean` |
| float32, float64 | `number` |
| int32, int64 | `number` |
| timestamp | `string` |
| date | `string` |
| json | `unknown` |
| timeseries, file, sequence | `string` |
| direct | `NodeId` |
| enum | `string` |

## Output Structure

Per generator run (targeting one data model):

```
generated/
  target-data-model/
    models.ts       # all view types for this data model
    queries.ts      # factory functions per view (query logic)
    client.ts       # createClient assembles view factories
    index.ts        # barrel re-export
  imported-data-model/
    models.ts       # types only (no queries, no client)
    index.ts        # barrel re-export
```

- Views are grouped by owning data model (identified by space)
- Only the target data model gets `queries.ts` and `client.ts`
- Cross-model imports use barrels: `import { Role } from '../imported-data-model'`

## Jinja2 Templates

| Template | Output | Rendered |
|---|---|---|
| `models.ts.j2` | `models.ts` | Once per data model folder |
| `queries.ts.j2` | `queries.ts` | Once, target data model only |
| `client.ts.j2` | `client.ts` | Once, target data model only |
| `index.ts.j2` | `index.ts` | Once per data model folder |

All logic is pre-computed in the Python models. Templates are layout-only (loops + interpolation).

## Generated Types (per view in `models.ts`)

Using `User` (with a `role` direct relation to `Role`, and a `roles` edge to `Role`) as example:

### 1. Base Interface (unresolved)

```typescript
export interface User {
  name: string
  email: string
  role: NodeId
  roles: NodeId[]
}
```

### 2. Relations Type (resolved)

```typescript
export type UserRelations = {
  role?: Role
  roles?: Role[]
}
```

### 3. Include Type

```typescript
export type UserInclude = {
  role?: boolean
  roles?: boolean
}
```

### 4. Where Type

Nested approach (not dot notation). Direct relations support filtering by NodeId OR by nested scalar properties (1 level deep). Relations of the related view appear as `Filters<NodeId>`.

```typescript
export type UserWhere = {
  name?: Filters<string>
  email?: Filters<string>
  role?: Filters<NodeId> | {
    name?: Filters<string>
    department?: Filters<NodeId>
  }
  AND?: UserWhere[]
  OR?: UserWhere[]
  NOT?: UserWhere
}
```

### 5. FilterEdge Type

Same shape as the nested where for edge targets:

```typescript
export type UserFilterEdge = {
  roles?: {
    name?: Filters<string>
    department?: Filters<NodeId>
  }
}
```

### 6. Sort Type

All non-list, non-json scalar fields are sortable:

```typescript
export type UserSortableKeys = 'name' | 'email'

export type UserSort = {
  [K in UserSortableKeys]?: 'asc' | 'desc'
}
```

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

## Generated Queries (`queries.ts`)

Factory pattern — each view gets a factory that binds the engine and returns a typed query function:

```typescript
import { Engine, Paginated, GetPayload } from 'industrial-model-engine'
import { User, UserRelations, UserInclude, UserQueryParams } from './models'

export function createUserQuery(engine: Engine) {
  return <T extends UserInclude>(params: UserQueryParams<T>): Promise<Paginated<GetPayload<User, UserRelations, T>>> =>
    engine.query({
      view: { externalId: 'User', space: 'mySpace', version: '1' },
      ...params
    })
}
```

- No transformation — params passed directly to the engine
- Engine handles interpreting `where`, `include`, `sort`, `filterEdge` internally
- View identifier (`externalId`, `space`, `version`) is baked in at generation time

## Generated Client (`client.ts`)

```typescript
import { Engine } from 'industrial-model-engine'
import { createUserQuery, createEquipmentQuery } from './queries'

export function createClient(engine: Engine) {
  return {
    user: { query: createUserQuery(engine) },
    equipment: { query: createEquipmentQuery(engine) },
  }
}
```

## Generator Python Code — Steps

1. **Load config** — read YAML, authenticate, get CogniteClient
2. **Fetch data model** — `cognite_client.data_modeling.data_models.retrieve(ids=..., inline_views=True)`
3. **Parse views** — build `ViewDefinition` list from fetched views using existing `models.py`
4. **Group by data model** — separate views by owning space into target vs imported groups
5. **Pre-compute template data** — for each view, compute:
   - TypeScript type strings for each field
   - Sortable keys list
   - Relation metadata (target view name, target space, target view scalars for nested where)
   - View identifier (externalId, space, version)
6. **Render templates** — for each data model group:
   - Render `models.ts.j2` with all views in that group
   - If target: render `queries.ts.j2` and `client.ts.j2`
   - Render `index.ts.j2`
7. **Write output** — write rendered files to `generated/<data-model-name>/`

## Engine Package Expectations

The generated code imports from `industrial-model-engine` (placeholder name):

- **Types:** `NodeId`, `Filters<T>`, `Paginated<T>`, `GetPayload<TBase, TRelations, TInclude>`, `Include<T>`
- **Runtime:** `Engine` type with `query()` method
- **Engine.query signature:** accepts `{ view: { externalId, space, version }, ...params }` — DX-friendly params, no transformation

## Formatting

- Pre-formatted from templates (no post-generation prettier)
- Files include `/* eslint-disable */` and `// @ts-nocheck` headers
- Raw `.ts` files — consumer's project handles compilation

## Implementation Order

1. Set up Python package structure with Jinja2 dependency
2. Copy/adapt `config.py`, `helpers.py`, `models.py` from example-02
3. Add TypeScript type mapping constants
4. Build template data computation (the pre-compute step)
5. Write `models.ts.j2` template
6. Write `queries.ts.j2` template
7. Write `client.ts.j2` template
8. Write `index.ts.j2` template
9. Write the generator orchestrator (fetch → parse → group → render → write)
10. Test with a real Cognite data model
