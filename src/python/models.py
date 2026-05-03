"""Python-specific view and field models."""

from __future__ import annotations

from typing import ClassVar, Self

from pydantic import BaseModel, Field, model_validator

from ..core.config import InstanceSpaceConfig
from ..core.helpers import to_camel, to_pascal, to_snake
from ..core.models import FieldDefinition as BaseFieldDefinition
from ..core.models import ViewDefinition as BaseViewDefinition
from .constants import (
    aggregate_group_types,
    list_operators,
    prefix_operator,
    py_mapping_types,
    python_keywords,
    range_types,
)


class PyFieldDefinition(BaseFieldDefinition):
    """A field mapped to Python types."""

    field_type: str  # Python type (e.g. "str", "int", "InstanceId")
    field_alias: str | None = None

    def __str__(self) -> str:
        type_ = self.field_type

        field_properties: dict[str, str] = {}
        if self.field_alias:
            field_properties["alias"] = f'"{self.field_alias}"'
        if self.is_list:
            field_properties["default_factory"] = f"list[{type_}]"
            type_ = f"list[{type_}]"
        if self.is_nullable and not self.is_list:
            field_properties["default"] = "None"
            type_ += " | None"

        result = f"{self.field_name}: {type_}"
        if not field_properties:
            return result

        if len(field_properties) == 1 and "default" in field_properties:
            result += " = None"
            return result

        field_properties_str = ", ".join(
            f"{key}={value}" for key, value in field_properties.items()
        )
        result += f" = Field({field_properties_str})"
        return result

    @property
    def operators(self) -> list[str]:
        if self.field_type == "Any":
            return []
        if self.is_list:
            return ["contains_all", "contains_any"]

        default_operators = ["eq", "in", "exists"]
        if self.field_type in range_types and not self.is_list:
            return default_operators + ["gt", "gte", "lt", "lte"]
        elif self.field_type == "str":
            return default_operators + ["prefix"]
        return default_operators


class PyViewDefinition(BaseViewDefinition):
    """Parsed view ready for Python template rendering."""

    _reserved_words: ClassVar[list[str]] = python_keywords
    _mapping_types: ClassVar[dict[str, str]] = py_mapping_types

    view_alias: str | None = None
    view_code: str | None = None
    view_module_name: str = ""

    aggregate_fields: list[PyFieldDefinition] = Field(default_factory=list)
    search_fields: list[PyFieldDefinition] = Field(default_factory=list)
    regular_fields: list[PyFieldDefinition] = Field(default_factory=list)
    complete_fields: list[PyFieldDefinition] = Field(default_factory=list)

    instance_space_config: InstanceSpaceConfig | None = None

    # Override base fields since Python generator uses category-specific field lists
    fields: list[PyFieldDefinition] = Field(default_factory=list)

    @classmethod
    def _transform_field_name(cls, property_name: str) -> str:
        return to_snake(property_name)

    @classmethod
    def _create_field(cls, **kwargs: object) -> PyFieldDefinition:
        # Python generator doesn't use the generic _create_field path;
        # from_view is fully overridden below.
        mapped_type = kwargs.pop("mapped_type", "InstanceId")
        kwargs.pop("source", None)
        return PyFieldDefinition(field_type=mapped_type, **kwargs)

    @classmethod
    def from_view(cls, view, **kwargs) -> PyViewDefinition:
        """Parse a Cognite View into a PyViewDefinition.

        The Python generator has a more complex field categorization
        (aggregate, search, regular, complete) so we override from_view entirely.
        """
        instance_space_config = kwargs.pop("instance_space_config", None)

        aggregate_fields: list[PyFieldDefinition] = []
        search_fields: list[PyFieldDefinition] = []
        regular_fields: list[PyFieldDefinition] = []
        complete_fields: list[PyFieldDefinition] = []

        from cognite.client.data_classes.data_modeling import (
            EdgeConnection,
            MappedProperty,
        )
        from cognite.client.data_classes.data_modeling.data_types import (
            ListablePropertyType,
        )
        from cognite.client.data_classes.data_modeling.views import (
            MultiReverseDirectRelation,
            SingleReverseDirectRelation,
        )

        for property_name, prop in view.properties.items():
            field_name = to_snake(property_name)
            is_reserved_name = field_name in python_keywords

            if is_reserved_name:
                field_name = f"{field_name}_"
            field_alias = (
                property_name
                if to_camel(field_name) != property_name or is_reserved_name
                else None
            )

            if isinstance(prop, MappedProperty):
                base_type = py_mapping_types.get(prop.type._type, "Any")
                is_nullable = prop.nullable
                is_list = (
                    isinstance(prop.type, ListablePropertyType) and prop.type.is_list
                )

                if (
                    not is_list
                    and prop.type._type in aggregate_group_types
                    and field_name != "value"
                ):
                    aggregate_fields.append(
                        PyFieldDefinition(
                            field_name=field_name,
                            original_name=property_name,
                            field_alias=field_alias,
                            field_type=base_type,
                            is_nullable=True,
                            is_list=False,
                        )
                    )

                search_fields.append(
                    PyFieldDefinition(
                        field_name=field_name,
                        original_name=property_name,
                        field_alias=field_alias,
                        field_type=base_type,
                        is_nullable=is_nullable,
                        is_list=is_list,
                    )
                )

                target_view = prop.source.external_id if prop.source else None
                complete_fields.append(
                    PyFieldDefinition(
                        field_name=field_name,
                        original_name=property_name,
                        field_alias=field_alias,
                        field_type=(
                            f"{to_pascal(target_view)}Search" if target_view else base_type
                        ),
                        is_nullable=is_nullable,
                        is_list=is_list,
                    )
                )

            elif isinstance(
                prop,
                SingleReverseDirectRelation | MultiReverseDirectRelation | EdgeConnection,
            ):
                is_nullable = isinstance(prop, SingleReverseDirectRelation)
                is_list = not isinstance(prop, SingleReverseDirectRelation)
                regular_fields.append(
                    PyFieldDefinition(
                        field_name=field_name,
                        original_name=property_name,
                        field_alias=field_alias,
                        field_type="InstanceId",
                        is_nullable=is_nullable,
                        is_list=is_list,
                    )
                )
                complete_fields.append(
                    PyFieldDefinition(
                        field_name=field_name,
                        original_name=property_name,
                        field_alias=field_alias,
                        field_type=f"{to_pascal(prop.source.external_id)}Search",
                        is_nullable=is_nullable,
                        is_list=is_list,
                    )
                )
            else:
                raise ValueError(f"Unsupported property type: {type(prop)}")

        view_name = to_pascal(view.external_id)
        view_code = cls._extract_view_code(view)

        return cls(
            view_name=view_name,
            view_external_id=view.external_id,
            view_space=view.space,
            view_version=str(view.version) if view.version else "1",
            view_alias=(view.external_id if view_name != view.external_id else None),
            view_code=view_code,
            view_module_name=to_snake(view_name),
            aggregate_fields=aggregate_fields,
            search_fields=search_fields,
            regular_fields=regular_fields,
            complete_fields=complete_fields,
            instance_space_config=instance_space_config,
        )

    @classmethod
    def _extract_view_code(
        cls, view, code_annotation: str = "@code"
    ) -> str | None:
        if not view.description:
            return None
        description_metadata = view.description.split()
        if not description_metadata or code_annotation not in description_metadata:
            return None

        code_idx = description_metadata.index(code_annotation)
        if code_idx + 1 > len(description_metadata):
            return None

        view_code = description_metadata[code_idx + 1].strip()
        return view_code if len(view_code) > 0 else None

    @property
    def view_config(self) -> str:
        fields = {
            "view_external_id": f'"{self.view_alias or self.view_name}"',
        }
        if self.view_code:
            fields["view_code"] = f'"{self.view_code}"'
        if self.instance_space_config and self.instance_space_config.instance_spaces:
            fields["instance_spaces"] = (
                "["
                + ",".join(
                    [
                        f'"{space}"'
                        for space in self.instance_space_config.instance_spaces
                    ]
                )
                + "]"
            )
        elif (
            self.instance_space_config
            and self.instance_space_config.instance_spaces_prefix
        ):
            fields["instance_spaces_prefix"] = (
                f'"{self.instance_space_config.instance_spaces_prefix}"'
            )

        fields_str = ", ".join(f"{key}={value}" for key, value in fields.items())
        return f"view_config = ViewInstanceConfig({fields_str})"

    @property
    def request_fields(self) -> list[str]:
        filter_fields = FilterField.default_filter_fields()

        for search_field in self.search_fields:
            property_ = search_field.field_alias or to_camel(search_field.field_name)
            for operator in search_field.operators:
                filter_fields.append(
                    FilterField(
                        field_name=f"{search_field.field_name}_{operator}",
                        property=property_,
                        operator=prefix_operator.get(operator, operator),
                        field_type=search_field.field_type,
                    )
                )

        return sorted([str(filter_field) for filter_field in filter_fields])

    @property
    def query_property_field(self) -> str:
        fields: list[str] = []
        for search_field in self.search_fields:
            if not search_field.is_list and search_field.field_type == "str":
                fields.append(
                    search_field.field_alias or to_camel(search_field.field_name)
                )

        fields_as_str = ", ".join([f'"{field}"' for field in fields])
        literal_def = f"Literal[{fields_as_str}]" if fields else "str"
        return f"query_properties: list[{literal_def}] | None = None"

    @property
    def group_by_field(self) -> str:
        fields: list[str] = []
        for aggregate_field in self.aggregate_fields:
            fields.append(
                aggregate_field.field_alias or to_camel(aggregate_field.field_name)
            )

        fields_as_str = ", ".join([f'"{field}"' for field in fields])
        literal_def = f"Literal[{fields_as_str}]" if fields else "str"
        return f"group_by_properties: list[{literal_def}] | None = None"


class FilterField(BaseModel):
    field_name: str
    property: str
    operator: str
    field_type: str

    @model_validator(mode="after")
    def check_model(self) -> Self:
        if self.operator in list_operators:
            self.field_type = f"list[{self.field_type}]"
        elif self.operator == "exists":
            self.field_type = "bool"
        return self

    def __str__(self) -> str:
        return (
            f'{self.field_name}: Annotated[{self.field_type} | None, '
            f'QueryParam(property="{self.property}", operator="{self.operator}")] = None'
        )

    @classmethod
    def default_filter_fields(cls) -> list[FilterField]:
        return [
            cls(
                field_name="external_id_in",
                property="externalId",
                operator="in",
                field_type="str",
            ),
            cls(
                field_name="external_id_eq",
                property="externalId",
                operator="==",
                field_type="str",
            ),
            cls(
                field_name="external_id_prefix",
                property="externalId",
                operator="prefix",
                field_type="str",
            ),
            cls(
                field_name="space_in",
                property="space",
                operator="in",
                field_type="str",
            ),
            cls(
                field_name="space_eq",
                property="space",
                operator="==",
                field_type="str",
            ),
        ]
