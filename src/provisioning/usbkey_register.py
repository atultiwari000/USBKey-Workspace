import os
import hashlib

from src.provisioning.luks_manager import add_key_slot


def register_machine(device_path: str) -> str:
    """Register this machine to work with an existing authenticated USB.

    Steps:
    1. Read machine-id from /etc/machine-id
    2. Derive machine-specific key: SHA256(machine-id + usbkey-salt)
    3. Check if /etc/usbkey/machine.key exists; if yes, use it
    4. If not, generate and store
    5. Add key slot to USB's encrypted partition
    6. Store hostname -> config mapping

    Args:
        device_path: Path to the USB device (e.g. /dev/sdb)

    Returns:
        Path to the stored machine-key file.
    """
    machine_id_path = "/etc/machine-id"
    if not os.path.exists(machine_id_path):
        raise RuntimeError(f"machine-id not found at {machine_id_path}")

    with open(machine_id_path, "r") as f:
        machine_id = f.read().strip()

    key_file = "/etc/usbkey/machine.key"
    os.makedirs("/etc/usbkey", exist_ok=True)

    # Check if key already exists (from init or previous register)
    if os.path.exists(key_file):
        with open(key_file, "rb") as f:
            machine_key = f.read()
    else:
        # Derive key: SHA256(machine-id + salt)
        key_material = f"{machine_id}-usbkey-salt".encode("utf-8")
        machine_key = hashlib.sha256(key_material).digest()
        with open(key_file, "wb") as f:
            f.write(machine_key)

    # Find encrypted partition on the USB device
    encrypted_partition = _find_encrypted_partition(device_path)

    # Add machine key as a LUKS key slot
    add_key_slot(encrypted_partition, key_file, key_file)

    # Get hostname for config mapping
    hostname = os.uname().nodename

    # Store hostname mapping
    import yaml
    config_dir = "/etc/usbkey"
    machine_config = {
        "hostname": hostname,
        "key_file": key_file,
        "device_path": device_path,
        "registered_at": __import__("datetime").datetime.now().isoformat()
    }

    config_file = os.path.join(config_dir, f"{hostname}.yaml")
    with open(config_file, "w") as f:
        yaml.dump(machine_config, f)

    return key_file


def _find_encrypted_partition(device_path: str) -> str:
    """Find the LUKS-encrypted partition on a USB device.

    Looks for the second partition (sdb -> sdb2, /dev/sdb -> /dev/sdb2)
    and verifies it is a LUKS partition.

    Args:
        device_path: Path to the USB device (e.g. /dev/sdb)

    Returns:
        Path to the encrypted partition (e.g. /dev/sdb2)

    Raises:
        RuntimeError: If no LUKS partition found
    """
    # Strip trailing slash and normalize
    device_path = device_path.rstrip("/")

    # Determine partition prefix
    # NVMe: /dev/nvme0n1 -> /dev/nvme0n1p2
    # Standard: /dev/sdb -> /dev/sdb2
    basename = os.path.basename(device_path)
    if "nvme" in basename:
        partition_path = f"{device_path}p2"
    else:
        partition_path = f"{device_path}2"

    if not os.path.exists(partition_path):
        raise RuntimeError(
            f"USB partitions not found. Has it been initialized "
            f"with 'usbkey-init'? Expected {partition_path}"
        )

    # Verify it's a LUKS partition
    import subprocess
    try:
        result = subprocess.run(
            ["cryptsetup", "isLuks", partition_path],
            capture_output=True, text=True
        )
        if result.returncode != 0:
            raise RuntimeError(
                f"Partition {partition_path} is not a LUKS volume. "
                f"Initialize the USB with 'usbkey-init' first."
            )
    except FileNotFoundError:
        raise RuntimeError("cryptsetup not found. Install cryptsetup.")

    return partition_path
