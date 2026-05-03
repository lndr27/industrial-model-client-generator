"""Base view and field models for code generation.

These base classes handle Cognite SDK view parsing. Language-specific generators
subclass them to add their own type mappings and computed properties.
"""

from __future__ import annotations

from abc import abstractmethod
from typing import ClassVar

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
    is_nullable: bool
    is_list: bool
    is_relation: bool = False
    is_edge: bool = False
    relation_target: str | None = None  # PascalCase view name of target
    relation_target_space: str | None = None
    relation_target_external_id: str | None = None


class ViewDefinition(BaseModel):
    """Base parsed view ready for template rendering."""

    # Subclasses must declare their reserved words and type mapping
    _reserved_words: ClassVar[list[str]] = []
    _mapping_types: ClassVar[dict[str, str]] = {}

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
    @abstractmethod
    def _create_field(cls, **kwargs: object) -> FieldDefinition:
        """Factory to create the language-specific FieldDefinition subclass."""
        ...

    @classmethod
    def _process_mapped_property(
        cls,
        property_name: str,
        field_name: str,
        prop: MappedProperty,
    ) -> dict:
        """Extract common mapped property info. Returns kwargs dict for _create_field."""
        mapped_type = cls._mapping_types.get(prop.type._type, "unknown")
        is_list = isinstance(prop.type, ListablePropertyType) and prop.type.is_list
        is_relation = prop.type._type == "direct"

        relation_target = None
        relation_target_space = None
        relation_target_external_id = None
        if is_relation and prop.source:
            relation_target = to_pascal(prop.source.external_id)
            relation_target_space = prop.source.space
            relation_target_external_id = prop.source.external_id

        return {
            "field_name": field_name,
            "original_name": property_name,
            "mapped_type": mapped_type,
            "is_nullable": prop.nullable,
            "is_list": is_list,
            "is_relation": is_relation,
            "relation_target": relation_target,
            "relation_target_space": relation_target_space,
            "relation_target_external_id": relation_target_external_id,
            "source": prop.source,
        }

    @classmethod
    def _process_relation_property(
        cls,
        property_name: str,
        field_name: str,
        prop: SingleReverseDirectRelation | MultiReverseDirectRelation | EdgeConnection,
    ) -> dict:
        """Extract common relation/edge property info. Returns kwargs dict for _create_field."""
        is_edge = isinstance(prop, EdgeConnection)
        is_single = isinstance(prop, SingleReverseDirectRelation)

        return {
            "field_name": field_name,
            "original_name": property_name,
            "is_nullable": is_single,
            "is_list": not is_single,
            "is_relation": not is_edge,
            "is_edge": is_edge,
            "relation_target": to_pascal(prop.source.external_id),
            "relation_target_space": prop.source.space,
            "relation_target_external_id": prop.source.external_id,
        }

    @classmethod
    def from_view(cls, view: View, **kwargs: object) -> ViewDefinition:
        """Parse a Cognite View into a ViewDefinition.

        Subclasses can override to add extra kwargs or post-processing,
        but should call super().from_view() for the core parsing.
        """
        fields: list[FieldDefinition] = []

        for property_name, prop in view.properties.items():
            field_name = cls._transform_field_name(property_name)

            if field_name in cls._reserved_words:
                field_name = f"{field_name}_"

            if isinstance(prop, MappedProperty):
                info = cls._process_mapped_property(property_name, field_name, prop)
                fields.append(cls._create_field(**info))

            elif isinstance(
                prop,
                SingleReverseDirectRelation | MultiReverseDirectRelation | EdgeConnection,
            ):
                info = cls._process_relation_property(property_name, field_name, prop)
                fields.append(cls._create_field(**info))

        return cls(
            view_name=to_pascal(view.external_id),
            view_external_id=view.external_id,
            view_space=view.space,
            view_version=str(view.version) if view.version else "1",
            fields=fields,
            **kwargs,
        )
