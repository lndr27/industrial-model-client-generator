"""View and field models adapted for TypeScript generation."""

from typing import Self

from cognite.client.data_classes.data_modeling import (
    EdgeConnection,
    MappedProperty,
    View,
)
from cognite.client.data_classes.data_modeling.data_types import (
    ListablePropertyType,
)
from cognite.client.data_classes.data_modeling.views import (
    MultiReverseDirectRelation,
    SingleReverseDirectRelation,
)
from pydantic import BaseModel, Field

from .constants import ts_filter_types, ts_mapping_types, ts_reserved_words, unsortable_types
from .helpers import to_camel, to_pascal


class FieldDefinition(BaseModel):
    """A single field/property of a view, mapped to TypeScript."""

    field_name: str  # camelCase name used in TS
    original_name: str  # original property name from Cognite
    ts_type: str  # TypeScript type (e.g. "string", "number", "NodeId")
    is_nullable: bool
    is_list: bool
    is_relation: bool = False  # True for direct relations
    is_edge: bool = False  # True for edge connections
    relation_target: str | None = None  # PascalCase view name of target
    relation_target_space: str | None = None  # space of target view
    relation_target_external_id: str | None = None  # external_id of target view
    relation_target_scalars: list["FieldDefinition"] = Field(default_factory=list)  # populated during pre-compute

    @property
    def is_sortable(self) -> bool:
        """Whether this field can be used in sort clauses."""
        return (
            not self.is_list
            and not self.is_relation
            and not self.is_edge
            and self.ts_type not in unsortable_types
        )

    @property
    def is_filterable(self) -> bool:
        """Whether this field can be used in where clauses."""
        return self.ts_type != "unknown" and not self.is_edge

    @property
    def supports_range(self) -> bool:
        """Whether this field supports range operators (gt, gte, lt, lte)."""
        return self.ts_type == "number" or self.ts_type == "string"

    @property
    def filter_type(self) -> str:
        """The TypeScript filter type for this field (e.g. StringFilters, ListFilters<string>)."""
        if self.is_list and not self.is_edge:
            element_type = "NodeId" if self.is_relation else self.ts_type
            return f"ListFilters<{element_type}>"
        if self.is_relation:
            return "NodeIdFilters"
        return ts_filter_types.get(self.ts_type, "StringFilters")


class ViewDefinition(BaseModel):
    """Parsed view ready for TypeScript template rendering."""

    view_name: str  # PascalCase
    view_external_id: str  # original external_id
    view_space: str  # owning space
    view_version: str  # version string

    fields: list[FieldDefinition] = Field(default_factory=list)

    @property
    def client_property_name(self) -> str:
        """camelCase name for use as client property (e.g. 'user', 'equipmentType')."""
        name = self.view_name
        return name[0].lower() + name[1:]

    @property
    def scalar_fields(self) -> list[FieldDefinition]:
        """Fields that are plain scalars (not relations/edges)."""
        return [f for f in self.fields if not f.is_relation and not f.is_edge]

    @property
    def relation_fields(self) -> list[FieldDefinition]:
        """Direct relation fields."""
        return [f for f in self.fields if f.is_relation]

    @property
    def edge_fields(self) -> list[FieldDefinition]:
        """Edge connection fields."""
        return [f for f in self.fields if f.is_edge]

    @property
    def all_relation_fields(self) -> list[FieldDefinition]:
        """All relation + edge fields (for include type)."""
        return [f for f in self.fields if f.is_relation or f.is_edge]

    @property
    def sortable_fields(self) -> list[FieldDefinition]:
        """Fields that can be sorted."""
        return [f for f in self.fields if f.is_sortable]

    @property
    def filterable_fields(self) -> list[FieldDefinition]:
        """Fields that can be filtered."""
        return [f for f in self.fields if f.is_filterable]

    @classmethod
    def from_view(cls, view: View) -> "ViewDefinition":
        fields: list[FieldDefinition] = []

        for property_name, property in view.properties.items():
            field_name = to_camel(property_name)

            # Escape TS reserved words
            if field_name in ts_reserved_words:
                field_name = f"{field_name}_"

            if isinstance(property, MappedProperty):
                ts_type = ts_mapping_types.get(property.type._type, "unknown")
                is_nullable = property.nullable
                is_list = (
                    isinstance(property.type, ListablePropertyType)
                    and property.type.is_list
                )
                is_relation = property.type._type == "direct"

                relation_target = None
                relation_target_space = None
                relation_target_external_id = None
                if is_relation and property.source:
                    relation_target = to_pascal(property.source.external_id)
                    relation_target_space = property.source.space
                    relation_target_external_id = property.source.external_id

                fields.append(
                    FieldDefinition(
                        field_name=field_name,
                        original_name=property_name,
                        ts_type=ts_type,
                        is_nullable=is_nullable,
                        is_list=is_list,
                        is_relation=is_relation,
                        relation_target=relation_target,
                        relation_target_space=relation_target_space,
                        relation_target_external_id=relation_target_external_id,
                    )
                )

            elif isinstance(
                property,
                SingleReverseDirectRelation
                | MultiReverseDirectRelation
                | EdgeConnection,
            ):
                is_edge = isinstance(property, EdgeConnection)
                is_single = isinstance(property, SingleReverseDirectRelation)

                relation_target = to_pascal(property.source.external_id)
                relation_target_space = property.source.space
                relation_target_external_id = property.source.external_id

                fields.append(
                    FieldDefinition(
                        field_name=field_name,
                        original_name=property_name,
                        ts_type="NodeId",
                        is_nullable=is_single,
                        is_list=not is_single,
                        is_relation=not is_edge,
                        is_edge=is_edge,
                        relation_target=relation_target,
                        relation_target_space=relation_target_space,
                        relation_target_external_id=relation_target_external_id,
                    )
                )

        return cls(
            view_name=to_pascal(view.external_id),
            view_external_id=view.external_id,
            view_space=view.space,
            view_version=str(view.version) if view.version else "1",
            fields=fields,
        )
