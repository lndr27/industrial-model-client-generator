"""TypeScript generator: produces models, queries, client, and index files."""

import os
import shutil
from dataclasses import dataclass

from cognite.client.data_classes.data_modeling import View

from ..core.generator import BaseGenerator
from .models import TsFieldDefinition, TsViewDefinition


@dataclass
class TsParsedViews:
    """Holds parsed and grouped view definitions for TS rendering."""

    target_views: list[TsViewDefinition]
    imported_groups: dict[str, list[TsViewDefinition]]
    all_views_by_name: dict[str, TsViewDefinition]
    target_folder_name: str


class TsGenerator(BaseGenerator):
    @property
    def templates_dir(self) -> str:
        return os.path.join(os.path.dirname(os.path.abspath(__file__)), "templates")

    def parse_views(self, views: list[View]) -> TsParsedViews:
        view_definitions: list[TsViewDefinition] = [
            TsViewDefinition.from_view(view)
            for view in sorted(views, key=lambda v: v.external_id)
        ]

        # Apply instance space configs to matching views
        space_configs = {
            c.view_or_space_external_id: c
            for c in self.config.instance_space_configs
        }
        for v in view_definitions:
            config = space_configs.get(v.view_external_id) or space_configs.get(v.view_space)
            if config:
                v.instance_spaces = config.instance_spaces
                v.instance_space_prefix = config.instance_spaces_prefix

        target_space = self.config.data_model.space
        target_views = [v for v in view_definitions if v.view_space == target_space]
        imported_groups: dict[str, list[TsViewDefinition]] = {}
        for v in view_definitions:
            if v.view_space != target_space:
                imported_groups.setdefault(v.view_space, []).append(v)

        all_views_by_name = {v.view_name: v for v in view_definitions}

        return TsParsedViews(
            target_views=target_views,
            imported_groups=imported_groups,
            all_views_by_name=all_views_by_name,
            target_folder_name=self.config.data_model.external_id,
        )

    def render(self, parsed: TsParsedViews, output_path: str) -> None:
        target_dir = os.path.join(output_path, parsed.target_folder_name)
        os.makedirs(target_dir, exist_ok=True)

        # Build cross-model imports and attach relation filter fields
        imports = _build_imports(
            parsed.target_views, parsed.imported_groups
        )
        _attach_relation_filter_fields(parsed.target_views, parsed.all_views_by_name)

        # Render target data model
        engine_imports = _collect_engine_imports(parsed.target_views)
        self.render_file("models.ts.j2", os.path.join(target_dir, "models.ts"), {
            "views": parsed.target_views,
            "imports": imports,
            "engine_imports": engine_imports,
        })
        self.render_file("queries.ts.j2", os.path.join(target_dir, "queries.ts"), {
            "views": parsed.target_views,
        })
        self.render_file("client.ts.j2", os.path.join(target_dir, "client.ts"), {
            "views": parsed.target_views,
        })
        self.render_file("index.ts.j2", os.path.join(target_dir, "index.ts"), {
            "is_target": True,
        })

        # Render imported data models (types only)
        for space, space_views in parsed.imported_groups.items():
            imported_dir = os.path.join(output_path, space)
            if os.path.exists(imported_dir):
                shutil.rmtree(imported_dir)
            os.makedirs(imported_dir, exist_ok=True)

            _attach_relation_filter_fields(space_views, parsed.all_views_by_name)
            imported_engine_imports = _collect_engine_imports(space_views)

            self.render_file("models.ts.j2", os.path.join(imported_dir, "models.ts"), {
                "views": space_views,
                "imports": [],
                "engine_imports": imported_engine_imports,
            })
            self.render_file("index.ts.j2", os.path.join(imported_dir, "index.ts"), {
                "is_target": False,
            })


def _build_imports(
    target_views: list[TsViewDefinition],
    imported_groups: dict[str, list[TsViewDefinition]],
) -> list[dict[str, object]]:
    """Build import declarations for types referenced from other data models."""
    imports: list[dict[str, object]] = []

    imported_type_names: dict[str, set[str]] = {}
    for view in target_views:
        for field in view.all_relation_fields:
            if field.relation_target_space and field.relation_target_space in imported_groups:
                imported_type_names.setdefault(
                    field.relation_target_space, set()
                ).add(field.relation_target or "")

    for space, types in imported_type_names.items():
        imports.append({
            "types": sorted(types),
            "path": f"../{space}",
        })

    return imports


def _attach_relation_filter_fields(
    views: list[TsViewDefinition],
    all_views: dict[str, TsViewDefinition],
) -> None:
    """Attach filterable field info from relation targets for nested where/filterEdge types.

    Includes primitives and direct relations but excludes edges and reverse relations.
    """
    for view in views:
        for field in view.fields:
            if (field.is_relation or field.is_edge) and field.relation_target:
                target_view = all_views.get(field.relation_target)
                if target_view:
                    field.relation_target_filter_fields = [
                        f
                        for f in target_view.filterable_fields
                        if not f.is_reverse_relation and not f.is_edge
                    ]
                else:
                    field.relation_target_filter_fields = []
            else:
                field.relation_target_filter_fields = []


def _collect_engine_imports(views: list[TsViewDefinition]) -> list[str]:
    """Collect type names to import from industrial-model-engine for a models file."""
    # NodeId is always needed (interfaces extend it)
    # StringFilters is always needed (externalId/space in Where types)
    imports: set[str] = {"NodeId", "StringFilters"}

    for view in views:
        if view.sortable_fields:
            imports.add("SortDirection")
        for field in view.filterable_fields:
            if not isinstance(field, TsFieldDefinition):
                continue
            imports.add(field.filter_type.split("<")[0])
            if field.is_relation and field.relation_target_filter_fields:
                for sf in field.relation_target_filter_fields:
                    if isinstance(sf, TsFieldDefinition):
                        imports.add(sf.filter_type.split("<")[0])
        for field in view.edge_fields:
            if not isinstance(field, TsFieldDefinition):
                continue
            if field.relation_target_filter_fields:
                for sf in field.relation_target_filter_fields:
                    if isinstance(sf, TsFieldDefinition):
                        imports.add(sf.filter_type.split("<")[0])

    return sorted(imports)
