from src.workspace import launcher
from src.workspace import user_runner
from types import SimpleNamespace
from unittest.mock import patch


def test_workspace_config_uses_declared_default(tmp_path, monkeypatch):
    configs = tmp_path / "configs"
    configs.mkdir()
    (configs / "hostnames.yaml").write_text(
        "machines:\n  default: workstation.yaml\n"
    )
    (configs / "workstation.yaml").write_text(
        "name: workstation\nworkspaces: []\n"
    )
    monkeypatch.setattr(launcher, "MOUNT_POINT", str(tmp_path))
    assert launcher.load_workspace_config()["name"] == "workstation"


def test_workspace_config_rejects_absolute_filename(tmp_path, monkeypatch):
    configs = tmp_path / "configs"
    configs.mkdir()
    (configs / "hostnames.yaml").write_text(
        "machines:\n  default: /etc/passwd\n"
    )
    monkeypatch.setattr(launcher, "MOUNT_POINT", str(tmp_path))
    try:
        launcher.load_workspace_config()
    except ValueError as error:
        assert "relative" in str(error)
    else:
        raise AssertionError("absolute workspace config path was accepted")


def test_graphical_user_ignores_display_manager_greeter():
    listing = SimpleNamespace(stdout="1 983 sddm seat0\n2 1000 testuser seat0\n")
    greeter = SimpleNamespace(stdout="Name=sddm\nClass=greeter\nType=wayland\nState=active\n")
    user = SimpleNamespace(stdout="Name=testuser\nClass=user\nType=wayland\nState=active\n")
    with patch.object(
        user_runner.subprocess,
        "run",
        side_effect=[listing, greeter, user],
    ):
        assert user_runner.get_graphical_user(fallback=False) == "testuser"
