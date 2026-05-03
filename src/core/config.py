"""Configuration loading and CogniteClient setup."""

import os
from pathlib import Path
from string import Template
from typing import Literal

import yaml
from dotenv import load_dotenv
from pydantic import BaseModel, Field

CONFIG_FILE = "generator-config.yaml"


class ClientCredentials(BaseModel):
    token_url: str
    client_id: str
    client_secret: str
    scopes: list[str]


class TokenCredentials(BaseModel):
    token: str


class Credentials(BaseModel):
    client_credentials: ClientCredentials | None = None
    token: TokenCredentials | None = None


class CogniteConfig(BaseModel):
    project: str
    client_name: str
    base_url: str
    credentials: Credentials


class DataModelId(BaseModel):
    space: str
    external_id: str
    version: str

    def as_tuple(self) -> tuple[str, str, str]:
        return (self.space, self.external_id, self.version)


class InstanceSpaceConfig(BaseModel):
    view_or_space_external_id: str
    instance_spaces: list[str] | None = None
    instance_spaces_prefix: str | None = None


class Config(BaseModel):
    cognite: CogniteConfig
    data_model: DataModelId
    output_path: str | None = None
    client_name: str | None = None
    client_mode: Literal["both", "sync", "async"] = "both"
    instance_space_configs: list[InstanceSpaceConfig] = Field(default_factory=list)

    @classmethod
    def from_config(cls, config_path: Path | None = None) -> "Config":
        load_dotenv(override=True)

        file_path = Path(CONFIG_FILE) if config_path is None else config_path

        env_sub_template = Template(file_path.read_text())
        file_env_parsed = env_sub_template.safe_substitute(dict(os.environ))

        value = yaml.safe_load(file_env_parsed)
        return Config.model_validate(value)
