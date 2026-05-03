"""Base view and field models for code generation.

These base classes handle Cognite SDK view parsing. Language-specific generators
subclass them to add their own type mappings and computed properties.
"""

from __future__ import annotations

from abc import abstractmethod
from typing import ClassVar, Self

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

from .helpers import to_pascal


class FieldDefinition(BaseModel):
    """Base field definition parsed from a Cognite view property."""

    field_name: str  # language-appropriate name (camelCase or snake_case)
    original_name: str  # original property name from Cognite
    cognite_type: str  # raw Cognite type (e.g. "text", "float64", "direct")
    mapped_type: str  # language-mapped type (e.g. "string", "number", "NodeId")
    is_nullable: bool
    is_list: bool
    is_relation: bool = False
    is_edge: bool = False
    is_reverse_relation: bool = False
    is_list_direct_relation: bool = False
    relation_target: str | None = None  # PascalCase view name of target
    relation_target_space: str | None = None
    relation_target_external_id: str | None = None
    relation_target_filter_fields: list[FieldDefinition] = Field(default_factory=list)

    @property
    def is_sortable(self) -> bool:
        return (
            not self.is_list
            and not self.is_relation
            and not self.is_edge
            and self.mapped_type not in self._unsortable_types()
        )

    @property
    def is_filterable(self) -> bool:
        return self.mapped_type != "unknown" and not self.is_edge and not self.is_reverse_relation

    @classmethod
    def _unsortable_types(cls) -> set[str]:
        """Override in subclasses to specify types that are not sortable."""
        return set()


class ViewDefinition(BaseModel):
    """Base parsed view ready for template rendering."""

    # Subclasses must declare their reserved words, type mapping, and field class
    _reserved_words: ClassVar[list[str]] = []
    _mapping_types: ClassVar[dict[str, str]] = {}
    _field_class: ClassVar[type[FieldDefinition]] = FieldDefinition

    view_name: str  # PascalCase
    view_external_id: str
    view_space: str
    view_version: str

    fields: list[FieldDefinition] = Field(default_factory=list)

    @classmethod
    @abstractmethod
    def _transform_field_name(cls, property_name: str) -> str:
        """Convert a Cognite property name to language-appropriate field name."""
        ...

    @classmethod
    def _process_mapped_property(
        cls,
        property_name: str,
        field_name: str,
        prop: MappedProperty,
    ) -> FieldDefinition:
        """Create a FieldDefinition from a Cognite MappedProperty."""
        cognite_type = prop.type._type
        mapped_type = cls._mapping_types.get(cognite_type, "unknown")
        is_list = isinstance(prop.type, ListablePropertyType) and prop.type.is_list
        is_relation = cognite_type == "direct"

        relation_target: str | None = None
        relation_target_space: str | None = None
        relation_target_external_id: str | None = None
        if is_relation and prop.source:
            relation_target = to_pascal(prop.source.external_id)
            relation_target_space = prop.source.space
            relation_target_external_id = prop.source.external_id

        return cls._field_class(
            field_name=field_name,
            original_name=property_name,
            cognite_type=cognite_type,
            mapped_type=mapped_type,
            is_nullable=prop.nullable,
            is_list=is_list,
            is_relation=is_relation,
            is_list_direct_relation=is_relation and is_list,
            relation_target=relation_target,
            relation_target_space=relation_target_space,
            relation_target_external_id=relation_target_external_id,
        )

    @classmethod
    def _process_relation_property(
        cls,
        property_name: str,
        field_name: str,
        prop: SingleReverseDirectRelation | MultiReverseDirectRelation | EdgeConnection,
    ) -> FieldDefinition:
        """Create a FieldDefinition from a relation/edge property."""
        is_edge = isinstance(prop, EdgeConnection)
        is_single = isinstance(prop, SingleReverseDirectRelation)
        cognite_type = "edge" if is_edge else "reverse_direct"
        mapped_type = cls._mapping_types.get("direct", "unknown")

        return cls._field_class(
            field_name=field_name,
            original_name=property_name,
            cognite_type=cognite_type,
            mapped_type=mapped_type,
            is_nullable=is_single,
            is_list=not is_single,
            is_relation=not is_edge,
            is_edge=is_edge,
            is_reverse_relation=not is_edge,
            relation_target=to_pascal(prop.source.external_id),
            relation_target_space=prop.source.space,
            relation_target_external_id=prop.source.external_id,
        )

    @classmethod
    def from_view(cls, view: View) -> Self:
        """Parse a Cognite View into a ViewDefinition."""
        fields: list[FieldDefinition] = []

        for property_name, prop in view.properties.items():
            field_name = cls._transform_field_name(property_name)

            if field_name in cls._reserved_words:
                field_name = f"{field_name}_"

            if isinstance(prop, MappedProperty):
                fields.append(cls._process_mapped_property(property_name, field_name, prop))

            elif isinstance(
                prop,
                SingleReverseDirectRelation | MultiReverseDirectRelation | EdgeConnection,
            ):
                fields.append(cls._process_relation_property(property_name, field_name, prop))

        return cls(
            view_name=to_pascal(view.external_id),
            view_external_id=view.external_id,
            view_space=view.space,
            view_version=str(view.version) if view.version else "1",
            fields=fields,
        )

    # --- Field subset properties ---

    @property
    def scalar_fields(self) -> list[FieldDefinition]:
        return [f for f in self.fields if not f.is_relation and not f.is_edge]

    @property
    def relation_fields(self) -> list[FieldDefinition]:
        return [f for f in self.fields if f.is_relation]

    @property
    def edge_fields(self) -> list[FieldDefinition]:
        return [f for f in self.fields if f.is_edge or (f.is_reverse_relation and f.is_list)]

    @property
    def all_relation_fields(self) -> list[FieldDefinition]:
        return [f for f in self.fields if f.is_relation or f.is_edge]

    @property
    def sortable_fields(self) -> list[FieldDefinition]:
        return [f for f in self.fields if f.is_sortable]

    @property
    def filterable_fields(self) -> list[FieldDefinition]:
        return [f for f in self.fields if f.is_filterable]
