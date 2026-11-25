"""Config: the env file of APP_ENV, per-command needs, optional Netchat, DEV_IDENTITY rule,
aiops-auth (AUTH_ADMIN_GROUPS) and OpenFGA (AUTHZ_*)."""

from __future__ import annotations

from pathlib import Path

import aiops_core
import pytest
from pydantic import ValidationError

from autocab.core import config as cfg

pytestmark = pytest.mark.usefixtures("clean_environ")


def write_env(tmp_path: Path, text: str, env: str = "local") -> Path:
    (tmp_path / f".env.{env}").write_text(text, encoding="utf-8")
    return tmp_path


PG = "POSTGRES_HOST=127.0.0.1\nPOSTGRES_DB=autocab\nPOSTGRES_USER=autocab\n"
FGA = "AUTHZ_API_URL=http://127.0.0.1:8095\nAUTHZ_STORE_ID=01JSTORE\n"


def clear(monkeypatch: pytest.MonkeyPatch, app_env: str | None = "local") -> None:
    """Remove the variables of a real run; set APP_ENV (required) unless ``app_env`` is None."""
    for name in (
        "APP_ENV",
        "DEV_IDENTITY",
        "ROOT_PATH",
        "POSTGRES_HOST",
        "POSTGRES_DB",
        "POSTGRES_USER",
        "POSTGRES_PASSWORD",
        "NETCHAT_BASE_URL",
        "NETCHAT_CHANNEL_ID",
        "NETCHAT_BOT_TOKEN",
        "APP_CONFIG_DIR",
        "AUTH_ADMIN_GROUPS",
        "AUTHZ_API_URL",
        "AUTHZ_STORE_ID",
        "AUTHZ_MODEL_ID",
        "AUTHZ_API_KEY",
        "AUTHZ_TIMEOUT_S",
        "AUTHZ_CHECK_CACHE_TTL_S",
    ):
        monkeypatch.delenv(name, raising=False)
    if app_env is not None:
        monkeypatch.setenv("APP_ENV", app_env)


def test_default_config_dir_is_repo_configs() -> None:
    assert cfg.default_config_dir() == (Path(__file__).resolve().parents[3] / "configs")


def test_config_dir_env_override(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    monkeypatch.setenv("APP_CONFIG_DIR", str(tmp_path))
    assert cfg.default_config_dir() == tmp_path


def test_api_loads_settings_and_postgres(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    clear(monkeypatch)
    write_env(tmp_path, PG + FGA + "DEV_IDENTITY=an,team-aiops\nROOT_PATH=/a/autocab\n")
    config = cfg.load_config(needs=cfg.API_NEEDS, config_dir=tmp_path)
    assert config.settings.app_name == "autocab"
    assert config.settings.dev_identity == "an,team-aiops"
    assert config.settings.root_path == "/a/autocab"
    assert cfg.postgres(config).db == "autocab"
    assert cfg.authz(config).store_id == "01JSTORE"
    assert cfg.authz(config).check_cache_ttl_s == 5


def test_api_without_openfga_lists_both_authz_variables(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clear(monkeypatch)
    write_env(tmp_path, PG)
    with pytest.raises(aiops_core.ConfigError) as excinfo:
        cfg.load_config(needs=cfg.API_NEEDS, config_dir=tmp_path)
    text = " ".join(excinfo.value.problems)
    assert "AUTHZ_API_URL" in text and "AUTHZ_STORE_ID" in text


def test_auth_config_comes_from_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("AUTH_ADMIN_GROUPS", raising=False)
    settings = cfg.Settings.model_validate(
        {"app_env": "local", "dev_identity": "an,x", "auth_admin_groups": " a , ,b,a"}
    )
    auth = cfg.auth_config(settings)
    assert (auth.app_env, auth.dev_identity, auth.admin_groups) == ("local", "an,x", ("a", "b"))
    assert cfg.auth_config(cfg.Settings.model_validate({"app_env": "dev"})).admin_groups == (
        "aiops-admins",
    )


@pytest.mark.parametrize("value", ["", " , ,"])
def test_empty_admin_groups_is_refused(value: str) -> None:
    with pytest.raises(ValidationError, match="auth_admin_groups"):
        cfg.Settings.model_validate({"app_env": "local", "auth_admin_groups": value})


def test_api_without_postgres_lists_every_problem(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clear(monkeypatch)
    write_env(tmp_path, "")
    with pytest.raises(aiops_core.ConfigError) as excinfo:
        cfg.load_config(needs=cfg.API_NEEDS, config_dir=tmp_path)
    text = " ".join(excinfo.value.problems)
    assert "POSTGRES_HOST" in text and "POSTGRES_DB" in text


def test_dev_identity_outside_local_is_a_config_error(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clear(monkeypatch, app_env="dev")
    write_env(tmp_path, PG + "DEV_IDENTITY=an,team-aiops\n", env="dev")
    with pytest.raises(aiops_core.ConfigError, match="DEV_IDENTITY"):
        cfg.load_config(needs=cfg.API_NEEDS, config_dir=tmp_path)


def test_worker_without_netchat_url_has_no_netchat(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clear(monkeypatch)
    write_env(tmp_path, PG + "NETCHAT_BASE_URL=\n")
    config = cfg.load_config(needs=cfg.WORKER_NEEDS, config_dir=tmp_path)
    assert cfg.netchat(config) is None


def test_worker_with_netchat_url_validates_the_rest(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    clear(monkeypatch)
    write_env(tmp_path, PG + "NETCHAT_BASE_URL=http://netchat.test\n")
    with pytest.raises(aiops_core.ConfigError) as excinfo:
        cfg.load_config(needs=cfg.WORKER_NEEDS, config_dir=tmp_path)
    assert any(p.startswith("NETCHAT_CHANNEL_ID") for p in excinfo.value.problems)


def test_worker_with_full_netchat(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    clear(monkeypatch)
    write_env(
        tmp_path,
        PG + "NETCHAT_BASE_URL=http://netchat.test\nNETCHAT_CHANNEL_ID=c\nNETCHAT_BOT_TOKEN=t\n",
    )
    config = cfg.load_config(needs=cfg.WORKER_NEEDS, config_dir=tmp_path)
    netchat = cfg.netchat(config)
    assert netchat is not None and netchat.channel_id == "c"


def test_needs_per_command() -> None:
    assert set(cfg.API_NEEDS) == {"postgres", "authz"}
    assert set(cfg.WORKER_NEEDS) == {"postgres", "hatchet", "netchat"}


def test_local_example_loads_for_the_api(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """configs/.env.local.example, copied to .env.local, is a working local config."""
    clear(monkeypatch)
    example = (cfg.default_config_dir() / ".env.local.example").read_text(encoding="utf-8")
    # make up runs make fga-init, which fills the store id in .env.local.
    write_env(tmp_path, example.replace("AUTHZ_STORE_ID=\n", "AUTHZ_STORE_ID=01JSTORE\n"))
    config = cfg.load_config(needs=cfg.API_NEEDS, config_dir=tmp_path)
    assert config.settings.app_env == "local"
    assert config.settings.dev_identity
    assert cfg.authz(config).api_url == "http://127.0.0.1:8095"


def test_missing_app_env_is_a_config_error(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    clear(monkeypatch, app_env=None)
    write_env(tmp_path, PG + "APP_ENV=local\n")
    with pytest.raises(aiops_core.ConfigError) as excinfo:
        cfg.load_config(needs=cfg.API_NEEDS, config_dir=tmp_path)
    assert any(p.startswith("APP_ENV") for p in excinfo.value.problems)


def test_settings_have_no_default_app_env(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("APP_ENV", raising=False)
    with pytest.raises(ValidationError, match="app_env"):
        cfg.Settings.model_validate({})


@pytest.mark.parametrize("env", ["local", "dev", "prod"])
def test_app_env_accepts_the_three_environments(env: str) -> None:
    assert cfg.Settings.model_validate({"app_env": env}).app_env == env


def test_app_env_other_value_is_refused() -> None:
    with pytest.raises(ValidationError):
        cfg.Settings.model_validate({"app_env": "staging"})
