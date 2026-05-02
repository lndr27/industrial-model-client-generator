# AGENTS.md

## Project overview

This is a **Python-based TypeScript code generator** for Cognite Data Fusion data models. It fetches a data model's view definitions from the Cognite API and produces strongly-typed `.ts` files (interfaces, filter types, query factories, and a client).

## Key files

- `docs/CONTEXT.md` — All design decisions (21 items). Read this first.
- `docs/IMPLEMENTATION.md` — Implementation plan with type mappings, output structure, and generated code examples.
- `src/generator.py` — Main orchestrator. Start here for understanding the generation pipeline.
- `src/models.py` — `ViewDefinition` and `FieldDefinition` — the core data structures that bridge Cognite SDK views and Jinja2 templates.
- `src/templates/` — Jinja2 templates that produce the TypeScript output.
- `tests/test_generate_offline.py` — Run this to validate changes without Cognite API access.

## Architecture

```
Cognite API → View objects → ViewDefinition (models.py) → Jinja2 templates → .ts files
```

The generator groups views by owning space. The **target** data model gets full output (types + queries + client). **Imported** data models get types only. Cross-model references use relative imports between output folders.

## Conventions

- Generated TypeScript uses **no classes** — only interfaces, type aliases, and plain functions.
- Python code uses **Pydantic** for config and models, **Jinja2** for templates.
- Name conversions: `to_pascal` for type names, `to_camel` for field/property names.
- Templates use Jinja2 whitespace control (`{%-`, `-%}`) to produce clean output.
- **No logic in templates.** Jinja2 templates must only do variable interpolation and simple loops/conditionals over pre-computed data. All computation (collecting imports, deriving types, filtering lists) must happen in Python before rendering.
- The generator version (from `pyproject.toml`) is stamped in every generated file header.

## Running tests

```bash
# Offline (no API needed) — output goes to tests/output/
python -m pytest tests/test_generate_offline.py -v

# Integration (prompts for Cognite credentials)
python tests/test_generate_integration.py
```

## Important constraints

- The engine package (`industrial-model-engine`) is external and provides: `NodeId`, `Filters<T>`, `Paginated<T>`, `GetPayload<TBase, TRelations, TInclude>`, `Engine`.
- `engine.query()` receives only the view name (string) and params — not the full view identifier.
- v1 scope is **query only**. No upsert, delete, or aggregation.
- Relation nesting is max 1 level deep.
