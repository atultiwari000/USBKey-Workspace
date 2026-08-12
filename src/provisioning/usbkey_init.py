import os
import subprocess

from src.provisioning.partition import partition_usb
from src.provisioning.luks_manager import format_luks, open_luks, close_luks


def init_usbkey(device_path: str) -> dict[str, str]:
    """Format and provision a new USB pendrive.

    Steps:
    1. Partition the USB: 10MB unencrypted (VFAT) + rest LUKS-encrypted
    2. Generate machine-specific key from /etc/machine-id
    3. Format LUKS2 on encrypted partition
    4. Open LUKS, create ext4 filesystem inside, close LUKS
    5. Return partition paths

    Returns dict with 'unencrypted' and 'encrypted' partition paths.
    """
    # Step 1: Partition the USB
    partition_paths = partition_usb(device_path)
    unencrypted = partition_paths["unencrypted"]
    encrypted = partition_paths["encrypted"]

    # Step 2: Generate machine-specific key
    # HMAC-SHA256(master_salt, machine-id)
    # Use machine-id as salt, or a fixed salt stored on the USB
    machine_id_path = "/etc/machine-id"
    if not os.path.exists(machine_id_path):
        raise RuntimeError(f"machine-id not found at {machine_id_path}")

    with open(machine_id_path, "r") as f:
        machine_id = f.read().strip()

    # Derive key: use first 32 bytes of HMAC-SHA256
    # In production, this would use a proper key derivation
    key_material = f"{machine_id}-usbkey-salt".encode("utf-8")
    import hashlib
    machine_key = hashlib.sha256(key_material).digest()

    # Write key to /etc/usbkey/machine.key
    os.makedirs("/etc/usbkey", exist_ok=True)
    key_file = "/etc/usbkey/machine.key"
    with open(key_file, "wb") as f:
        f.write(machine_key)
    os.chmod(key_file, 0o600)

    # Step 3: Format LUKS2 with machine key as initial key slot
    format_luks(encrypted, key_file)

    # Step 4: Open LUKS, create filesystem, close LUKS
    mapper_name = "usbkey_crypt"
    open_luks(encrypted, mapper_name, key_file)
    mapper_dev = f"/dev/mapper/{mapper_name}"
    subprocess.run(["mkfs.ext4", "-F", mapper_dev], check=True, capture_output=True)
    close_luks(mapper_name)

    return partition_paths
