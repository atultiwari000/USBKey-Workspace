import pytest
from unittest.mock import patch, MagicMock
from src.provisioning import luks_manager
import os

@patch("src.provisioning.luks_manager.run_cmd")
def test_format_luks(mock_run):
    partition = "/dev/sdb2"
    key_file = "/tmp/fake.key"

    # Need file exist for key_file check
    with patch("os.path.exists", return_value=True):
        luks_manager.format_luks(partition, key_file)

    mock_run.assert_called_with([
        "cryptsetup", "luksFormat",
        "--type", "luks2",
        "--key-file", key_file,
        "-q",
        partition
    ])

def test_format_luks_missing_key():
    with pytest.raises(FileNotFoundError, match="not found"):
        luks_manager.format_luks("/dev/sdb2", "/nonexistent/key")

@patch("src.provisioning.luks_manager.run_cmd")
def test_open_luks(mock_run):
    partition = "/dev/sdb2"
    mapper = "usbkey_mapper"
    key_file = "/tmp/fake.key"

    luks_manager.open_luks(partition, mapper, key_file)

    mock_run.assert_called_with([
        "cryptsetup", "open",
        "--key-file", key_file,
        partition, mapper
    ])

@patch("src.provisioning.luks_manager.run_cmd")
def test_close_luks(mock_run):
    mapper = "usbkey_mapper"

    luks_manager.close_luks(mapper)

    mock_run.assert_called_with(["cryptsetup", "close", mapper])

@patch("src.provisioning.luks_manager.run_cmd")
def test_add_key_slot(mock_run):
    partition = "/dev/sdb2"
    existing_key = "/tmpl/key1"
    new_key = "/tmp/key2"

    luks_manager.add_key_slot(partition, existing_key, new_key)

    mock_run.assert_called_with([
        "cryptsetup", "luksAddKey",
        "--key-file", existing_key,
        partition, new_key
    ])
