import subprocess
import os

def check_root():
    if os.geteuid() != 0:
        raise PermissionError("Partitioning requires root privileges.")

def partition_usb(device_path: str) -> dict[str, str]:
    """Wipe USB and create 2 partitions: 10MB unencrypted, rest encrypted."""
    check_root()

    if not os.path.exists(device_path):
        raise FileNotFoundError(f"Device {device_path} not found.")

    # Wipe existing partition table and create new GPT
    subprocess.run(["parted", "-s", device_path, "mklabel", "gpt"], check=True)

    # 1. Boot/Unencrypted partition (10MB)
    subprocess.run(["parted", "-s", device_path, "mkpart", "primary", "fat32", "1MiB", "11MiB"], check=True)

    # 2. Main LUKS partition (rest of disk)
    subprocess.run(["parted", "-s", device_path, "mkpart", "primary", "11MiB", "100%"], check=True)

    # Sync and wait for device nodes
    subprocess.run(["partprobe", device_path], check=True)
    subprocess.run(["udevadm", "settle"], check=True)

    # Derive partition paths (handling nvme0n1p1 vs sda1 formats)
    part_prefix = "p" if "nvme" in device_path or "mmcblk" in device_path else ""
    part1 = f"{device_path}{part_prefix}1"
    part2 = f"{device_path}{part_prefix}2"

    # Format partition 1 as VFAT
    subprocess.run(["mkfs.fat", "-F32", part1], check=True)

    return {
        "unencrypted": part1,
        "encrypted": part2
    }
