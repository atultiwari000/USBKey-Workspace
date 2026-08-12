import pytest
from unittest.mock import patch, MagicMock
from src.provisioning import partition
import os

@patch("src.provisioning.partition.subprocess.run")
@patch("src.provisioning.partition.os.path.exists")
@patch("src.provisioning.partition.os.geteuid")
def test_partition_usb_success(mock_geteuid, mock_exists, mock_run):
    mock_geteuid.return_value = 0  # root
    mock_exists.return_value = True

    device = "/dev/sdb"
    result = partition.partition_usb(device)

    assert mock_run.call_count == 6  # mklabel, mkpart x2, partprobe, udevadm, mkfs.fat
    assert result["unencrypted"] == "/dev/sdb1"
    assert result["encrypted"] == "/dev/sdb2"

@patch("src.provisioning.partition.subprocess.run")
@patch("src.provisioning.partition.os.path.exists")
@patch("src.provisioning.partition.os.geteuid")
def test_partition_usb_not_root(mock_geteuid, mock_exists, mock_run):
    mock_geteuid.return_value = 1000  # non-root
    mock_exists.return_value = True

    with pytest.raises(PermissionError, match="requires root"):
        partition.partition_usb("/dev/sdb")

@patch("src.provisioning.partition.subprocess.run")
@patch("src.provisioning.partition.os.path.exists")
@patch("src.provisioning.partition.os.geteuid")
def test_partition_usb_device_not_found(mock_geteuid, mock_exists, mock_run):
    mock_geteuid.return_value = 0
    mock_exists.return_value = False

    with pytest.raises(FileNotFoundError, match="not found"):
        partition.partition_usb("/dev/sdb")

@patch("src.provisioning.partition.subprocess.run")
@patch("src.provisioning.partition.os.path.exists")
@patch("src.provisioning.partition.os.geteuid")
def test_partition_usb_nvme_device(mock_geteuid, mock_exists, mock_run):
    mock_geteuid.return_value = 0
    mock_exists.return_value = True

    device = "/dev/nvme0n1"
    partition.partition_usb(device)

    # Check that part_prefix is 'p' for nvme
    calls = mock_run.call_args_list
    # The partprobe and udevadm calls use the device path without partition number
    # The mkfs.fat call uses the partition path with 'p'
    # We can check the mkfs.fat call
    mkfs_call = [call for call in calls if call[0][0] == ["mkfs.fat", "-F32", "/dev/nvme0n1p1"]]
    assert len(mkfs_call) == 1
