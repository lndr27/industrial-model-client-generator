"""Generator orchestrator: fetch → parse → group → render → write."""

import os
import shutil
from importlib.metadata import version as pkg_version
from pathlib import Path

from cognite.client import CogniteClient
from cognite.client.data_classes.data_modeling import View
from jinja2 import Environment, FileSystemLoader

from .config import Config
from .helpers import to_camel
from .models import ViewDefinition


def generate(config_path: Path | None = None) -> None:
    config = Config.from_config(config_path)

    # Set up Jinja2
    templates_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")
    env = Environment(loader=FileSystemLoader(templates_dir))

    try:
        generator_version = pkg_version("industrial-model-ts-generator")
    except Exception:
        generator_version = "0.0.0"
    env.globals["generator_version"] = generator_version

    # Fetch views from Cognite
    views = _get_views(config)

    # Parse into ViewDefinitions
    view_definitions = [ViewDefinition.from_view(view) for view in sorted(views, key=lambda v: v.external_id)]

    # Group by owning space: target vs imported
    target_space = config.data_model.space
    target_views = [v for v in view_definitions if v.view_space == target_space]
    imported_groups: dict[str, list[ViewDefinition]] = {}
    for v in view_definitions:
        if v.view_space != target_space:
            imported_groups.setdefault(v.view_space, []).append(v)

    # Determine output path
    output_path = config.output_path or "generated"
    target_folder_name = config.data_model.external_id

    # Clean and recreate output
    target_dir = os.path.join(output_path, target_folder_name)
    if os.path.exists(target_dir):
        shutil.rmtree(target_dir)
    os.makedirs(target_dir, exist_ok=True)

    # Build cross-model import info for target models
    imports = _build_imports(target_views, imported_groups, target_folder_name)

    # Build relation scalar lookups for nested where types
    all_views_by_name = {v.view_name: v for v in view_definitions}
    views_with_scalars = _attach_relation_scalars(target_views, all_views_by_name)

    # Render target data model
    engine_imports = _collect_engine_imports(views_with_scalars)
    _render_file(env, "models.ts.j2", os.path.join(target_dir, "models.ts"), {
        "views": views_with_scalars,
        "imports": imports,
        "engine_imports": engine_imports,
    })
    _render_file(env, "queries.ts.j2", os.path.join(target_dir, "queries.ts"), {
        "views": views_with_scalars,
    })
    _render_file(env, "client.ts.j2", os.path.join(target_dir, "client.ts"), {
        "views": views_with_scalars,
    })
    _render_file(env, "index.ts.j2", os.path.join(target_dir, "index.ts"), {
        "is_target": True,
    })

    # Render imported data models (types only)
    for space, space_views in imported_groups.items():
        imported_dir = os.path.join(output_path, space)
        if os.path.exists(imported_dir):
            shutil.rmtree(imported_dir)
        os.makedirs(imported_dir, exist_ok=True)

        imported_views_with_scalars = _attach_relation_scalars(space_views, all_views_by_name)

        imported_engine_imports = _collect_engine_imports(imported_views_with_scalars)

        _render_file(env, "models.ts.j2", os.path.join(imported_dir, "models.ts"), {
            "views": imported_views_with_scalars,
            "imports": [],
            "engine_imports": imported_engine_imports,
        })
        _render_file(env, "index.ts.j2", os.path.join(imported_dir, "index.ts"), {
            "is_target": False,
        })


def _render_file(env: Environment, template_name: str, output_path: str, context: dict) -> None:
    template = env.get_template(template_name)
    content = template.render(context)
    with open(output_path, "w") as f:
        f.write(content)


def _build_imports(
    target_views: list[ViewDefinition],
    imported_groups: dict[str, list[ViewDefinition]],
    target_folder_name: str,
) -> list[dict]:
    """Build import declarations for types referenced from other data models."""
    imports: list[dict] = []

    # Collect all relation targets from target views that point to imported spaces
    imported_type_names: dict[str, set[str]] = {}  # space -> set of type names
    for view in target_views:
        for field in view.all_relation_fields:
            if field.relation_target_space and field.relation_target_space in imported_groups:
                imported_type_names.setdefault(field.relation_target_space, set()).add(field.relation_target)

    for space, types in imported_type_names.items():
        imports.append({
            "types": sorted(types),
            "path": f"../{space}",
        })

    return imports


def _attach_relation_scalars(
    views: list[ViewDefinition],
    all_views: dict[str, ViewDefinition],
) -> list[ViewDefinition]:
    """Attach scalar field info from relation targets for nested where/filterEdge types.

    This mutates field objects by adding a `relation_target_scalars` attribute.
    Returns the same list for chaining.
    """
    for view in views:
        for field in view.fields:
            if (field.is_relation or field.is_edge) and field.relation_target:
                target_view = all_views.get(field.relation_target)
                if target_view:
                    # Attach scalar fields of the target for nested filtering
                    field.relation_target_scalars = target_view.filterable_fields
                else:
                    field.relation_target_scalars = []
            else:
                field.relation_target_scalars = []
    return views


def _collect_engine_imports(views: list[ViewDefinition]) -> list[str]:
    """Collect all type names to import from industrial-model-engine for a models file.

    Includes NodeId (if any relation/edge fields), SortDirection (if any sortable fields),
    and all filter types used by filterable fields.
    """
    imports: set[str] = set()

    for view in views:
        if any(f.is_relation or f.is_edge for f in view.fields):
            imports.add("NodeId")
        if view.sortable_fields:
            imports.add("SortDirection")
        for field in view.filterable_fields:
            imports.add(field.filter_type.split("<")[0])
            if field.is_relation and field.relation_target_scalars:
                for sf in field.relation_target_scalars:
                    imports.add(sf.filter_type.split("<")[0])
        for field in view.edge_fields:
            if field.relation_target_scalars:
                for sf in field.relation_target_scalars:
                    imports.add(sf.filter_type.split("<")[0])

    return sorted(imports)


def _get_views(config: Config) -> list[View]:
    """Fetch views from Cognite Data Fusion."""
    cognite_config = config.cognite.model_dump()

    # Build CogniteClient config
    client_config: dict = {
        "project": cognite_config["project"],
        "client_name": cognite_config["client_name"],
        "base_url": cognite_config["base_url"],
    }

    creds = cognite_config["credentials"]
    if creds.get("token"):
        client_config["credentials"] = {"token": creds["token"]["token"]}
    elif creds.get("client_credentials"):
        cc = creds["client_credentials"]
        client_config["credentials"] = {
            "client_credentials": {
                "token_url": cc["token_url"],
                "client_id": cc["client_id"],
                "client_secret": cc["client_secret"],
                "scopes": cc["scopes"],
            }
        }

    cognite_client = CogniteClient.load(client_config)

    data_model_id = (
        config.data_model.space,
        config.data_model.external_id,
        config.data_model.version,
    )

    return (
        cognite_client.data_modeling.data_models.retrieve(
            ids=[data_model_id], inline_views=True
        )
        .latest_version()
        .views
    )
