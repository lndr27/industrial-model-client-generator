# Industrial Model Generator

A Python-based code generator that connects to [Cognite Data Fusion](https://www.cognite.com/) and produces strongly-typed client code from data model definitions. Supports **TypeScript** and **Python** output modes.

## What it does

Given a Cognite data model, the generator outputs:

```
generated/
  target-data-model/
    models.ts       # TypeScript interfaces, filter types, sort types, query params
    queries.ts      # Factory functions per view (typed query wrappers)
    client.ts       # createClient() assembling all view factories
    index.ts        # Barrel re-export
  imported-data-model/
    models.ts       # Types only (no queries, no client)
    index.ts        # Barrel re-export
```

The generated code imports from `industrial-model` (a separate runtime package) for shared types (`NodeId`, `Paginated<T>`, `GetPayload`, filter types) and the `Engine` query interface.

## Generated type examples

For a `User` view with a `role` direct relation to `Role`:

```typescript
export interface User {
  name: string
  email: string
  age?: number
  role?: NodeId
}

export type UserRelations = {
  role?: Role
}

export type UserInclude = {
  role?: boolean
}

export type UserWhere = {
  name?: StringFilters
  email?: StringFilters
  age?: NumberFilters
  role?: NodeIdFilters | {
    name?: StringFilters
  }
  AND?: UserWhere[]
  OR?: UserWhere[]
  NOT?: UserWhere
}

export type UserQueryParams<T extends UserInclude = {}> = {
  select?: Partial<Record<keyof User, boolean>>
  include?: T
  where?: UserWhere
  sort?: UserSort
  limit?: number
  cursor?: string
}
```

## Setup

Requires Python 3.11+.

```bash
uv sync
```

## Usage

### CLI

The CLI supports three modes: fully flag-driven, config-file-driven, or fully interactive. Values are resolved with precedence: **CLI flags > config file > interactive prompt**.

```bash
# Fully interactive (prompts for everything)
industrial-model

# Fully flag-driven
industrial-model --mode ts --token $TOKEN --project my-proj \
  --base-url https://az-eastus-1.cognitedata.com \
  --data-model-space my-space --data-model-id MyModel \
  --data-model-version 1 --output-path ./generated

# Config-file-driven
industrial-model --mode ts --config generator-config.yaml

# Hybrid (config for view configs, flags for the rest)
industrial-model --config generator-config.yaml --mode ts --output-path ./custom
```

When data model flags are omitted and no config is provided, the CLI connects to CDF and presents a fuzzy-searchable list of available data models.

### Available flags

| Flag | Description |
|---|---|
| `--mode` | Output mode: `ts` or `py` |
| `--config` | Path to `generator-config.yaml` |
| `--project` | CDF project name |
| `--base-url` | CDF base URL |
| `--cdf-client-name` | CDF client name identifier |
| `--token` | Bearer token for authentication |
| `--client-id` | OAuth client ID |
| `--client-secret` | OAuth client secret |
| `--token-url` | OAuth token URL |
| `--scopes` | OAuth scopes (comma-separated) |
| `--data-model-space` | Data model space |
| `--data-model-id` | Data model external ID |
| `--data-model-version` | Data model version |
| `--output-path` | Output directory path |
| `--client-name` | Name for the generated client class |
| `--client-mode` | Client mode: `both`, `sync`, or `async` (Python only) |

### Config file

```yaml
cognite:
  project: my-project
  client_name: my-generator
  base_url: https://mycluster.cognitedata.com
  credentials:
    token:
      token: $COGNITE_TOKEN

data_model:
  space: my-space
  external_id: MyDataModel
  version: "1"

output_path: generated
```

Environment variables in the YAML are substituted via `$VAR` syntax. A `.env` file is loaded automatically.

## Testing

**Offline test** (no Cognite access required):

```bash
python -m pytest tests/test_generate_offline.py -v -s
```

Output is written to `tests/output/` for inspection.

**Linting** (run after every change):

```bash
bash scripts/lint.sh
```

This runs ruff, pyright, and the offline tests. All checks must pass before committing.

**Integration test** (requires a Cognite project):

```bash
python tests/test_generate_integration.py
```

Prompts for connection details interactively. Output goes to `tests/output_integration/`.

## Project structure

```
src/
├── __main__.py           # Slim entry point (imports cli.main)
├── cli/
│   ├── main.py           # Click command with flags, merge logic, orchestration
│   ├── prompts.py        # InquirerPy interactive prompts (fuzzy select, auth, etc.)
│   └── display.py        # Rich output helpers (tables, banners, styled messages)
├── core/
│   ├── config.py         # YAML config loading, Cognite auth (token or client credentials)
│   ├── helpers.py        # Name conversion: to_pascal, to_snake, to_camel
│   ├── models.py         # Base FieldDefinition + ViewDefinition (Cognite SDK view → template data)
│   └── generator.py      # BaseGenerator class (pipeline: config → views → render)
├── typescript/
│   ├── constants.py      # Cognite → TypeScript type mapping, reserved words, sortable types
│   ├── models.py         # TsFieldDefinition, TsViewDefinition (TS-specific computed properties)
│   ├── generator.py      # TsGenerator: fetch → parse → group → pre-compute → render → write
│   └── templates/
│       ├── models.ts.j2  # All types per data model
│       ├── queries.ts.j2 # Query factory functions per view
│       ├── client.ts.j2  # createClient factory
│       └── index.ts.j2   # Barrel re-export
└── python/               # Python generator (same structure)

tests/
├── test_generate_offline.py       # Unit test with mock ViewDefinitions
└── test_generate_integration.py   # Interactive integration test against real Cognite
```

## Design decisions

See [CONTEXT.md](./docs/CONTEXT.md) for the full set of design decisions and [IMPLEMENTATION.md](./docs/IMPLEMENTATION.md) for the implementation plan.

Key points:

- **No classes** in generated output — interfaces, type aliases, and plain functions only
- **Factory pattern** — `createClient(engine)` returns a plain object with typed query methods
- **View name only** passed to the engine — `engine.query('User', params)`, not the full view ID
- **Nested where filters** for direct relations — filter by `NodeId` or by the target's filterable properties
- **Pre-formatted** output with `/* eslint-disable */` and `// @ts-nocheck` headers
- **Generator version** stamped in every generated file header
