"""TypeScript-specific view and field models."""

from __future__ import annotations

from typing import ClassVar

from pydantic import Field

from ..core.helpers import to_camel
from ..core.models import FieldDefinition as BaseFieldDefinition
from ..core.models import ViewDefinition as BaseViewDefinition
from .constants import (
    ts_filter_types,
    ts_mapping_types,
    ts_reserved_words,
    unsortable_types,
)


class TsFieldDefinition(BaseFieldDefinition):
    """A field mapped to TypeScript types."""

    ts_type: str  # TypeScript type (e.g. "string", "number", "NodeId")
    relation_target_scalars: list[TsFieldDefinition] = Field(default_factory=list)

    @property
    def is_sortable(self) -> bool:
        return (
            not self.is_list
            and not self.is_relation
            and not self.is_edge
            and self.ts_type not in unsortable_types
        )

    @property
    def is_filterable(self) -> bool:
        return self.ts_type != "unknown" and not self.is_edge

    @property
    def interface_type(self) -> str:
        if self.is_relation and not self.is_list:
            return "NodeId"
        if self.is_edge or (self.is_relation and self.is_list):
            return "NodeId[]"
        if self.is_list:
            return f"{self.ts_type}[]"
        return self.ts_type

    @property
    def relation_resolved_type(self) -> str:
        if self.is_list or self.is_edge:
            return f"{self.relation_target}[]"
        return self.relation_target or "unknown"

    @property
    def filter_type(self) -> str:
        if self.is_list and not self.is_edge:
            element_type = "NodeId" if self.is_relation else self.ts_type
            return f"ListFilters<{element_type}>"
        if self.is_relation:
            return "NodeIdFilters"
        return ts_filter_types.get(self.ts_type, "StringFilters")

    @property
    def filter_type_declaration(self) -> str:
        base = self.filter_type
        if self.is_relation and self.relation_target and self.relation_target_scalars:
            lines = [f"{base} | {{"]
            for sf in self.relation_target_scalars:
                lines.append(f"    {sf.field_name}?: {sf.filter_type}")
            lines.append("  }")
            return "\n".join(lines)
        return base

    @property
    def filter_edge_body(self) -> str:
        if self.relation_target_scalars:
            lines = ["{"]
            for sf in self.relation_target_scalars:
                lines.append(f"    {sf.field_name}?: {sf.filter_type}")
            lines.append("  }")
            return "\n".join(lines)
        return "Record<string, never>"


class TsViewDefinition(BaseViewDefinition):
    """Parsed view ready for TypeScript template rendering."""

    _reserved_words: ClassVar[list[str]] = ts_reserved_words
    _mapping_types: ClassVar[dict[str, str]] = ts_mapping_types

    fields: list[TsFieldDefinition] = Field(default_factory=list)

    @classmethod
    def _transform_field_name(cls, property_name: str) -> str:
        return to_camel(property_name)

    @classmethod
    def _create_field(cls, **kwargs: object) -> TsFieldDefinition:
        mapped_type = kwargs.pop("mapped_type", "NodeId")
        kwargs.pop("source", None)  # not needed for TS
        return TsFieldDefinition(ts_type=mapped_type, **kwargs)

    @property
    def client_property_name(self) -> str:
        return to_camel(self.view_name)

    @property
    def scalar_fields(self) -> list[TsFieldDefinition]:
        return [f for f in self.fields if not f.is_relation and not f.is_edge]

    @property
    def relation_fields(self) -> list[TsFieldDefinition]:
        return [f for f in self.fields if f.is_relation]

    @property
    def edge_fields(self) -> list[TsFieldDefinition]:
        return [f for f in self.fields if f.is_edge]

    @property
    def all_relation_fields(self) -> list[TsFieldDefinition]:
        return [f for f in self.fields if f.is_relation or f.is_edge]

    @property
    def sortable_fields(self) -> list[TsFieldDefinition]:
        return [f for f in self.fields if f.is_sortable]

    @property
    def filterable_fields(self) -> list[TsFieldDefinition]:
        return [f for f in self.fields if f.is_filterable]

    @property
    def sortable_keys_union(self) -> str:
        return " | ".join(f'"{f.field_name}"' for f in self.sortable_fields)

    @property
    def query_params_generic(self) -> str:
        if self.all_relation_fields:
            return f"<T extends {self.view_name}Include = {{}}>"
        return ""
