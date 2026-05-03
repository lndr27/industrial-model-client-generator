# AGENTS.md

## Project overview

This is a **Python-based code generator** for Cognite Data Fusion data models. It fetches a data model's view definitions from the Cognite API and produces strongly-typed client code in either **TypeScript** or **Python**, selected via `--mode ts|py`.

## Project structure

```
src/
  cli/              # CLI layer (click + rich + InquirerPy)
    main.py         # Click command with flags, merge logic, orchestration
    prompts.py      # InquirerPy interactive prompts (fuzzy select, auth, etc.)
    display.py      # Rich output helpers (tables, banners, styled messages)
  core/             # Shared code used by both generators
    config.py       # Config, Credentials, DataModelId, InstanceSpaceConfig
    helpers.py      # to_pascal, to_snake, to_camel
    models.py       # Base FieldDefinition & ViewDefinition (Cognite View parsing)
    generator.py    # BaseGenerator class (pipeline: config → views → render)
  typescript/       # TypeScript generator
    constants.py    # ts_mapping_types, ts_filter_types, ts_reserved_words
    models.py       # TsFieldDefinition, TsViewDefinition
    generator.py    # TsGenerator(BaseGenerator)
    templates/      # Jinja2 .j2 templates producing .ts files
  python/           # Python generator
    constants.py    # py_mapping_types, python_keywords, operators
    models.py       # PyFieldDefinition, PyViewDefinition, FilterField
    generator.py    # PyGenerator(BaseGenerator)
    templates/      # Jinja2 .j2 templates producing .py files
  __main__.py       # Slim entry point: imports cli.main
```

## Key files

- `docs/CONTEXT.md` — All design decisions (21 items). Read this first.
- `docs/IMPLEMENTATION.md` — Implementation plan with type mappings, output structure, and generated code examples.
- `src/cli/main.py` — Click CLI with flags and interactive fallbacks. Entry point for `industrial-model` command.
- `src/cli/prompts.py` — All interactive prompts (InquirerPy): mode, auth, data model fuzzy select.
- `src/cli/display.py` — Rich output helpers: banners, tables, success/error messages.
- `src/core/generator.py` — Base generator with shared pipeline. Start here for understanding the generation flow.
- `src/core/models.py` — Base `ViewDefinition` and `FieldDefinition` — the core data structures that bridge Cognite SDK views and Jinja2 templates.
- `src/typescript/generator.py` — TypeScript-specific rendering (cross-model imports, engine imports, 4-template output).
- `src/python/generator.py` — Python-specific rendering (flat package, sync/async clients, ruff/mypy post-processing).
- `tests/test_generate_offline.py` — Run this to validate changes without Cognite API access.

## Architecture

```
Cognite API → View objects → ViewDefinition (core/models.py) → Language-specific subclass → Jinja2 templates → output files
```

The `BaseGenerator` class defines the pipeline: `generate()` → `get_views()` → `parse_views()` → `render()` → `post_process()`. Each language generator subclasses it and implements the abstract methods.

**TypeScript generator** groups views by owning space. The target data model gets full output (types + queries + client). Imported data models get types only. Cross-model references use relative imports.

**Python generator** produces a flat package with Pydantic models, request classes, and sync/async client facades.

## Conventions

- Generated TypeScript uses **no classes** — only interfaces, type aliases, and plain functions.
- Generated Python uses **Pydantic** models with sync/async clients.
- Python code uses **Pydantic** for config and models, **Jinja2** for templates.
- Name conversions: `to_pascal` for type names, `to_camel` for TS field names, `to_snake` for Python field names.
- Templates use Jinja2 whitespace control (`{%-`, `-%}`) to produce clean output.
- **No logic in templates.** Jinja2 templates must only do variable interpolation and simple loops/conditionals over pre-computed data. All computation (collecting imports, deriving types, filtering lists) must happen in Python before rendering.
- The generator version (from `pyproject.toml`) is stamped in every generated file header.
- **No dicts when typed models exist.** Never use `model_dump()` to convert a Pydantic model into a dict just to access its fields. Access attributes directly on the typed object. Dicts are only acceptable when an external API requires one (e.g. `CogniteClient.load()`).
- **No `**kwargs`.** All function parameters must be explicitly typed. Never use `**kwargs` to pass through field values.

## Running tests

```bash
# Offline (no API needed) — output goes to tests/output/
python -m pytest tests/test_generate_offline.py -v

# Integration (prompts for Cognite credentials)
python tests/test_generate_integration.py
```

## Linting

**Run `scripts/lint.sh` after every change.** This script runs ruff, pyright, and the offline tests. All checks must pass before committing.

```bash
bash scripts/lint.sh
```

## CLI usage

The CLI supports three modes of operation: fully flag-driven, config-file-driven, or fully interactive. Values are resolved with precedence: **CLI flags > config file > interactive prompt**.

```bash
# Fully interactive (prompts for everything)
industrial-model

# Config-file-driven
industrial-model --mode ts --config generator-config.yaml

# Fully flag-driven
industrial-model --mode ts --token $TOKEN --project my-proj \
  --base-url https://az-eastus-1.cognitedata.com \
  --data-model-space my-space --data-model-id MyModel \
  --data-model-version 1 --output-path ./generated

# Hybrid (config for auth + view configs, flags for overrides)
industrial-model --config generator-config.yaml --mode ts --output-path ./custom
```

When data model flags are omitted and no config is provided, the CLI connects to CDF and presents a fuzzy-searchable list of available data models.

## Important constraints

- The TS engine package (`industrial-model-engine`) is external and provides: `NodeId`, `Filters<T>`, `Paginated<T>`, `GetPayload<TBase, TRelations, TInclude>`, `Engine`.
- The Python engine package (`industrial-model`) is external and provides: `InstanceId`, `ViewInstance`, `Engine`, `AsyncEngine`, `PaginatedResult`, etc.
- `engine.query()` receives only the view name (string) and params — not the full view identifier.
- TS generator v1 scope is **query only**. No upsert, delete, or aggregation.
- Python generator supports query, search, aggregation, upsert, and delete.
- Relation nesting is max 1 level deep.
