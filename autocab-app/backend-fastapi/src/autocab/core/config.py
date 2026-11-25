"""The app config: its own settings and the library configs each command needs.

Loading, validation of every variable at once and masking in logs come from aiops-core
(``load_app_config``). Order of precedence: real environment > configs/.env.${APP_ENV} >
defaults in code. Read env only through here; other code gets ``Settings``.

Every field of ``Settings`` and every library variable has a line in
configs/.env.example (the AIOps team builds the ConfigMap and Secret from that file).
"""

import os
from collections.abc import Collection
from pathlib import Path
from typing import Literal, Self

import aiops_core
import aiops_netchat
import aiops_postgres
from aiops_auth import AuthConfig
from aiops_auth.authz import AuthzConfig
from aiops_core import LibConfig
from pydantic import BaseModel, Field, field_validator, model_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

# Name of the app in the shared migration ledger (aiops_schema_migrations). Never change
# it after the first deploy: a new name would apply every migration again.
COMPONENT = "autocab"
# Override of the configs/ folder (for example in a container that mounts it elsewhere).
CONFIG_DIR_ENV = "APP_CONFIG_DIR"


def default_config_dir() -> Path:
    """configs/ at the repo root, wherever the command runs from.

    The package lives in <repo>/backend-fastapi/src/autocab/, so the folder is found
    from this file, not from the working directory. In a container there is no file and
    values come from the environment (ConfigMap, Secret).
    """
    override = os.environ.get(CONFIG_DIR_ENV)
    if override:
        return Path(override)
    return Path(__file__).resolve().parents[4] / "configs"


class Settings(BaseSettings):
    """Variables owned by the app. Library variables live in each library's Config."""

    # Required, no default: a missing APP_ENV must not fall back to "local" (docs on,
    # DEV_IDENTITY honoured). Every run sets it: make (APP_ENV ?= local), ConfigMap.
    app_env: Literal["local", "dev", "prod"]
    # ID of the app: service name in logs and traces.
    app_name: str = Field(default="autocab", pattern=r"^[a-z][a-z0-9-]*$")
    # Path prefix the gateway serves the app under, for example /a/autocab.
    root_path: str = Field(default="", pattern=r"^(/[a-z0-9-]+)*$")
    api_host: str = "0.0.0.0"
    api_port: int = Field(default=8000, ge=1, le=65535)
    health_port: int = Field(default=8081, ge=1, le=65535)
    # Local only: "username,group1;group2" stands in for the gateway headers.
    dev_identity: str = ""
    # Admins of the platform, comma-separated: they pass every group check and every
    # OpenFGA check (aiops-auth). Read as text here, split by AuthConfig.
    auth_admin_groups: str = "aiops-admins"

    model_config = SettingsConfigDict(frozen=True, extra="ignore")

    @field_validator("auth_admin_groups")
    @classmethod
    def _some_admin_group(cls, value: str) -> str:
        if not any(name.strip() for name in value.split(",")):
            raise ValueError("give at least one group")
        return value

    @model_validator(mode="after")
    def _dev_identity_only_local(self) -> Self:
        if self.dev_identity and self.app_env != "local":
            raise ValueError(
                f"DEV_IDENTITY is only allowed with APP_ENV=local (APP_ENV={self.app_env}); "
                "unset it"
            )
        return self


class NetchatOff(BaseModel):
    """Stands for "Netchat not configured" (NETCHAT_BASE_URL empty)."""

    enabled: Literal[False] = False


def _load_netchat() -> BaseModel:
    """Netchat is optional: empty NETCHAT_BASE_URL means off; otherwise every key is checked."""
    if not os.environ.get("NETCHAT_BASE_URL", "").strip():
        return NetchatOff()
    return aiops_netchat.Config.load()


def auth_config(settings: Settings) -> AuthConfig:
    """Config of aiops-auth (who is calling, admin groups) from the app's own settings.

    Every field is given explicitly, so aiops-auth reads nothing from the environment.
    """
    return AuthConfig(
        app_env=settings.app_env,
        dev_identity=settings.dev_identity,
        # AuthConfig trims the names and drops empty ones and duplicates.
        admin_groups=tuple(settings.auth_admin_groups.split(",")),
    )


def _load_authz() -> AuthzConfig:
    # The required fields are read from AUTHZ_* by pydantic-settings, not passed here.
    return AuthzConfig()  # pyright: ignore[reportCallIssue]


Need = Literal["postgres", "hatchet", "netchat", "authz"]
API_NEEDS: tuple[Need, ...] = ("postgres", "authz")
WORKER_NEEDS: tuple[Need, ...] = ("postgres", "hatchet", "netchat")

# Library configs, by need. Each library reads its own prefix from the process env.
LIBS: dict[str, LibConfig] = {
    "postgres": LibConfig(prefix="POSTGRES_", load=aiops_postgres.Config.load),
    "netchat": LibConfig(prefix="NETCHAT_", load=_load_netchat),
    "authz": LibConfig(prefix="AUTHZ_", load=_load_authz),
}
# Variables read by SDKs that must be present; their values are not modelled here.
REQUIRED_ENV: dict[str, tuple[str, ...]] = {"hatchet": ("HATCHET_CLIENT_TOKEN",)}

AppConfig = aiops_core.AppConfig[Settings]


def load_config(*, needs: Collection[str], config_dir: Path | None = None) -> AppConfig:
    """Load configs/.env.${APP_ENV} (if present) and validate the configs in ``needs``.

    Raises:
        aiops_core.ConfigError: listing every missing or invalid variable.
    """
    # Checked before the env file is read: aiops-core picks .env.local when APP_ENV is
    # unset, and that file would then set APP_ENV=local by itself.
    if not os.environ.get("APP_ENV", "").strip():
        raise aiops_core.ConfigError(["APP_ENV: required, one of local, dev, prod"])
    return aiops_core.load_app_config(
        Settings,
        libs=LIBS,
        required_env=REQUIRED_ENV,
        needs=needs,
        config_dir=config_dir or default_config_dir(),
    )


def postgres(config: AppConfig) -> aiops_postgres.Config:
    return config.lib("postgres", aiops_postgres.Config)


def authz(config: AppConfig) -> AuthzConfig:
    """OpenFGA config of the API (AUTHZ_*)."""
    return config.lib("authz", AuthzConfig)


def netchat(config: AppConfig) -> aiops_netchat.Config | None:
    """Netchat config, or None when NETCHAT_BASE_URL is empty."""
    value = config.libs.get("netchat")
    return value if isinstance(value, aiops_netchat.Config) else None
