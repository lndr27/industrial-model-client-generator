"""Offline test that exercises the generator with mock view data.

Run with: python -m pytest tests/test_generate_offline.py -v
Or directly: python tests/test_generate_offline.py
"""

import os
import re
import shutil
from pathlib import Path

from src.core.config import CogniteConfig, Config, Credentials, DataModelId, InstanceSpaceConfig
from src.typescript.generator import (
    TsGenerator,
    _attach_relation_filter_fields,
    _build_imports,
    _collect_engine_imports,
)
from src.typescript.models import TsFieldDefinition, TsViewDefinition


def _make_view_definitions() -> list[TsViewDefinition]:
    """Create TsViewDefinitions directly (bypassing Cognite SDK parsing)."""

    role_view = TsViewDefinition(
        view_name="Role",
        view_external_id="Role",
        view_space="imported_space",
        view_version="1",
        fields=[
            TsFieldDefinition(
                field_name="name", original_name="name",
                cognite_type="text", mapped_type="string",
                is_nullable=False, is_list=False,
            ),
            TsFieldDefinition(
                field_name="description", original_name="description",
                cognite_type="text", mapped_type="string",
                is_nullable=True, is_list=False,
            ),
            # MultiReverseDirectRelation — should appear in FilterEdge, NOT Where
            TsFieldDefinition(
                field_name="users", original_name="users",
                cognite_type="reverse_direct", mapped_type="NodeId",
                is_nullable=False, is_list=True,
                is_relation=True, is_reverse_relation=True,
                relation_target="User",
                relation_target_space="target_space",
                relation_target_external_id="User",
            ),
            # SingleReverseDirectRelation — should appear in neither Where nor FilterEdge
            TsFieldDefinition(
                field_name="primaryUser", original_name="primary_user",
                cognite_type="reverse_direct", mapped_type="NodeId",
                is_nullable=True, is_list=False,
                is_relation=True, is_reverse_relation=True,
                relation_target="User",
                relation_target_space="target_space",
                relation_target_external_id="User",
            ),
        ],
    )

    user_view = TsViewDefinition(
        view_name="User",
        view_external_id="User",
        view_space="target_space",
        view_version="2",
        fields=[
            TsFieldDefinition(
                field_name="name", original_name="name",
                cognite_type="text", mapped_type="string",
                is_nullable=False, is_list=False,
            ),
            TsFieldDefinition(
                field_name="email", original_name="email",
                cognite_type="text", mapped_type="string",
                is_nullable=False, is_list=False,
            ),
            TsFieldDefinition(
                field_name="age", original_name="age",
                cognite_type="int32", mapped_type="number",
                is_nullable=True, is_list=False,
            ),
            TsFieldDefinition(
                field_name="createdAt", original_name="created_at",
                cognite_type="timestamp", mapped_type="Date",
                is_nullable=False, is_list=False,
            ),
            TsFieldDefinition(
                field_name="isActive", original_name="is_active",
                cognite_type="boolean", mapped_type="boolean",
                is_nullable=False, is_list=False,
            ),
            TsFieldDefinition(
                field_name="tags", original_name="tags",
                cognite_type="text", mapped_type="string",
                is_nullable=False, is_list=True,
            ),
            TsFieldDefinition(
                field_name="role", original_name="role",
                cognite_type="direct", mapped_type="NodeId",
                is_nullable=True, is_list=False,
                is_relation=True,
                relation_target="Role",
                relation_target_space="imported_space",
                relation_target_external_id="Role",
            ),
            # List direct relation — filter should be ListFilters<NodeId> only, no union
            TsFieldDefinition(
                field_name="secondaryRoles", original_name="secondary_roles",
                cognite_type="direct", mapped_type="NodeId",
                is_nullable=False, is_list=True,
                is_relation=True, is_list_direct_relation=True,
                relation_target="Role",
                relation_target_space="imported_space",
                relation_target_external_id="Role",
            ),
        ],
    )

    equipment_view = TsViewDefinition(
        view_name="Equipment",
        view_external_id="Equipment",
        view_space="target_space",
        view_version="1",
        fields=[
            TsFieldDefinition(
                field_name="name", original_name="name",
                cognite_type="text", mapped_type="string",
                is_nullable=False, is_list=False,
            ),
            TsFieldDefinition(
                field_name="serialNumber", original_name="serialNumber",
                cognite_type="text", mapped_type="string",
                is_nullable=True, is_list=False,
            ),
            TsFieldDefinition(
                field_name="temperature", original_name="temperature",
                cognite_type="float64", mapped_type="number",
                is_nullable=True, is_list=False,
            ),
        ],
    )

    return [equipment_view, role_view, user_view]


def test_generate_offline():
    """Test generation with pre-built TsViewDefinitions (no Cognite API)."""
    output_dir = os.path.join(os.path.dirname(os.path.abspath(__file__)), "output")
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)
    os.makedirs(output_dir)

    # Create config (needed for instance_space_configs and Jinja env setup)
    config = Config(
        cognite=CogniteConfig(
            project="test", client_name="test", base_url="https://test.cognitedata.com",
            credentials=Credentials(),
        ),
        data_model=DataModelId(space="target_space", external_id="MyDataModel", version="1"),
        instance_space_configs=[
            InstanceSpaceConfig(
                view_or_space_external_id="Equipment",
                instance_spaces=["EquipSpace1", "EquipSpace2"],
            ),
            InstanceSpaceConfig(
                view_or_space_external_id="User",
                instance_spaces_prefix="USR-",
            ),
        ],
    )

    view_definitions = _make_view_definitions()

    # Apply instance space configs to matching views
    space_configs = {
        c.view_or_space_external_id: c
        for c in config.instance_space_configs
    }
    for v in view_definitions:
        sc = space_configs.get(v.view_external_id) or space_configs.get(v.view_space)
        if sc:
            v.instance_spaces = sc.instance_spaces
            v.instance_space_prefix = sc.instance_spaces_prefix

    target_space = "target_space"
    target_folder_name = "MyDataModel"

    target_views = [v for v in view_definitions if v.view_space == target_space]
    imported_groups: dict[str, list[TsViewDefinition]] = {}
    for v in view_definitions:
        if v.view_space != target_space:
            imported_groups.setdefault(v.view_space, []).append(v)

    all_views_by_name = {v.view_name: v for v in view_definitions}

    # Build imports and attach relation filter fields
    imports = _build_imports(target_views, imported_groups)
    _attach_relation_filter_fields(target_views, all_views_by_name)
    _attach_relation_filter_fields(
        imported_groups.get("imported_space", []), all_views_by_name
    )

    # Render using Jinja2 via a TsGenerator instance
    generator = TsGenerator(config)
    env = generator.env
    env.globals["generator_version"] = "0.1.0-test"

    target_dir = os.path.join(output_dir, target_folder_name)
    imported_dir = os.path.join(output_dir, "imported_space")
    os.makedirs(target_dir, exist_ok=True)
    os.makedirs(imported_dir, exist_ok=True)

    imported_space_views = imported_groups.get("imported_space", [])

    generator.render_file("models.ts.j2", os.path.join(target_dir, "models.ts"), {
        "views": target_views, "imports": imports,
        "engine_imports": _collect_engine_imports(target_views),
    })
    generator.render_file("queries.ts.j2", os.path.join(target_dir, "queries.ts"), {
        "views": target_views,
    })
    generator.render_file("client.ts.j2", os.path.join(target_dir, "client.ts"), {
        "views": target_views,
    })
    generator.render_file("index.ts.j2", os.path.join(target_dir, "index.ts"), {
        "is_target": True,
    })
    generator.render_file("models.ts.j2", os.path.join(imported_dir, "models.ts"), {
        "views": imported_space_views, "imports": [],
        "engine_imports": _collect_engine_imports(imported_space_views),
    })
    generator.render_file("index.ts.j2", os.path.join(imported_dir, "index.ts"), {
        "is_target": False,
    })

    # Verify output structure
    assert os.path.isdir(target_dir), f"Target dir missing: {target_dir}"
    assert os.path.isdir(imported_dir), f"Imported dir missing: {imported_dir}"

    # Check target files exist
    for fname in ["models.ts", "queries.ts", "client.ts", "index.ts"]:
        fpath = os.path.join(target_dir, fname)
        assert os.path.isfile(fpath), f"Missing: {fpath}"

    # Check imported files exist (types only, no queries/client)
    assert os.path.isfile(os.path.join(imported_dir, "models.ts"))
    assert os.path.isfile(os.path.join(imported_dir, "index.ts"))
    assert not os.path.isfile(os.path.join(imported_dir, "queries.ts"))
    assert not os.path.isfile(os.path.join(imported_dir, "client.ts"))

    # Read and print generated files for manual inspection
    print("\n" + "=" * 60)
    print("GENERATED OUTPUT")
    print("=" * 60)

    for root, _dirs, files in sorted(os.walk(output_dir)):
        for fname in sorted(files):
            fpath = os.path.join(root, fname)
            rel = os.path.relpath(fpath, output_dir)
            content = Path(fpath).read_text()
            print(f"\n{'~' * 60}")
            print(f"  {rel}")
            print(f"{'~' * 60}")
            print(content)

    # Basic content checks
    models_content = Path(os.path.join(target_dir, "models.ts")).read_text()
    assert "export interface User extends NodeId" in models_content
    assert "export interface Equipment extends NodeId" in models_content
    assert "UserWhere" in models_content
    assert "UserQueryParams" in models_content
    assert "NodeId" in models_content

    # Base node fields in Where types
    assert "externalId?: StringFilters" in models_content
    assert "space?: StringFilters" in models_content

    # QueryParams include spaces/spacePrefix
    assert "spaces?: string[]" in models_content
    assert "spacePrefix?: string" in models_content

    # Filter type checks
    assert "StringFilters" in models_content
    assert "NumberFilters" in models_content
    assert "BooleanFilters" in models_content
    assert "DateFilters" in models_content
    assert "NodeIdFilters" in models_content
    assert "ListFilters<string>" in models_content
    assert "createdAt: Date" in models_content

    # Single direct relation should have union with target's fields
    assert "role?: NodeIdFilters" in models_content
    assert "name?: StringFilters" in models_content  # from Role target

    # List direct relation should be plain ListFilters<NodeId>, no union
    assert "secondaryRoles?: ListFilters<NodeId>" in models_content
    # Ensure no union (pipe) follows secondaryRoles filter type
    secondary_match = re.search(
        r"secondaryRoles\?: ListFilters<NodeId>(.?)", models_content,
    )
    assert secondary_match, "secondaryRoles filter not found"
    assert secondary_match.group(1) != " ", \
        "List direct relation filter should not have a union"
    # Ensure old generic Filters<T> is NOT used (but ListFilters<T> is fine)
    assert not re.search(r'(?<!List)Filters<', models_content)

    queries_content = Path(os.path.join(target_dir, "queries.ts")).read_text()
    assert "createUserQuery" in queries_content
    assert "createEquipmentQuery" in queries_content

    # Space defaults in query factories
    assert "spaces: [\"EquipSpace1\", \"EquipSpace2\"]" in queries_content
    assert "spacePrefix: 'USR-'" in queries_content
    assert "{ ...defaults, ...params }" in queries_content

    client_content = Path(os.path.join(target_dir, "client.ts")).read_text()
    assert "createClient" in client_content
    assert "createUserQuery" in client_content

    imported_models = Path(os.path.join(imported_dir, "models.ts")).read_text()
    assert "export interface Role extends NodeId" in imported_models

    # Reverse direct relation (list) must appear in FilterEdge, NOT in Where
    assert "RoleFilterEdge" in imported_models
    assert "users?" in imported_models
    # The users field should be inside FilterEdge, not inside Where
    role_where_match = re.search(r"export type RoleWhere = \{(.*?)\}", imported_models, re.DOTALL)
    assert role_where_match, "RoleWhere type not found"
    role_where_body = role_where_match.group(1)
    assert "users" not in role_where_body, \
        "Reverse direct relation 'users' should not be in RoleWhere"
    assert "primaryUser" not in role_where_body, \
        "Single reverse direct relation should not be in RoleWhere"

    # Single reverse direct relation should NOT appear in FilterEdge either
    role_filter_edge_match = re.search(
        r"export type RoleFilterEdge = \{(.*?)\}", imported_models, re.DOTALL,
    )
    assert role_filter_edge_match, "RoleFilterEdge type not found"
    role_filter_edge_body = role_filter_edge_match.group(1)
    assert "users?" in role_filter_edge_body, \
        "List reverse direct relation should be in RoleFilterEdge"
    assert "primaryUser" not in role_filter_edge_body, \
        "Single reverse direct relation should not be in RoleFilterEdge"

    print("\nAll assertions passed!")


if __name__ == "__main__":
    test_generate_offline()
