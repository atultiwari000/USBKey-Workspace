import os
import shutil
import tempfile
from .partition import partition_usb
from .crypto import derive_machine_key
from .luks_manager import format_luks, open_luks, close_luks
import subprocess

def init_usbkey(device_path: str):
    """Format and provision a new USB drive."""
    # 1. Partition disk
    partitions = partition_usb(device_path)
    part_unenc = partitions["unencrypted"]
    part_enc = partitions["encrypted"]

    # 2. Mount FAT partition to write salt
    with tempfile.TemporaryDirectory() as tmpdir:
        subprocess.run(["mount", part_unenc, tmpdir], check=True)
        try:
            # Generate random salt
            salt = os.urandom(32)
            salt_path = os.path.join(tmpdir, "keysalt")
            with open(salt_path, "wb") as f:
                f.write(salt)
        finally:
            subprocess.run(["umount", tmpdir], check=True)

    # 3. Derive key for this host
    mkey = derive_machine_key(salt)

    # 4. Save host key on the host
    os.makedirs("/etc/usbkey", exist_ok=True)
    host_key_path = "/etc/usbkey/machine.key"
    with open(host_key_path, "wb") as f:
        f.write(mkey)
    os.chmod(host_key_path, 0o400) # read only by root

    # 5. Format LUKS partition with derived key
    format_luks(part_enc, host_key_path)

    # 6. Initialize filesystem inside LUKS
    mapper_name = "usbkey_install"
    open_luks(part_enc, mapper_name, host_key_path)
    try:
        mapped_dev = f"/dev/mapper/{mapper_name}"
        subprocess.run(["mkfs.ext4", "-F", mapped_dev], check=True)

        # Mount LUKS filesystem and create initial directories
        with tempfile.TemporaryDirectory() as mount_dir:
            subprocess.run(["mount", mapped_dev, mount_dir], check=True)
            try:
                os.makedirs(os.path.join(mount_dir, "configs"), exist_ok=True)
                os.makedirs(os.path.join(mount_dir, "secrets"), exist_ok=True)

                # Write default empty hostname mapping
                mapping_path = os.path.join(mount_dir, "configs", "hostnames.yaml")
                with open(mapping_path, "w") as f:
                    f.write("machines:\n  default: default.yaml\n")

                # Write example workspace config
                example_wk = os.path.join(mount_dir, "configs", "default.yaml")
                with open(example_wk, "w") as f:
                    f.write("# Default workspace workspace config\nworkspaces: []\n")
            finally:
                subprocess.run(["umount", mount_dir], check=True)
    finally:
        close_luks(mapper_name)

    # 7. Safe UUID and serial info
    usb_uuid = subprocess.run(
        ["blkid", "-o", "value", "-s", "UUID", part_enc],
        capture_output=True, text=True, check=True
    ).stdout.strip()

    usb_serial = subprocess.run(
        ["udevadm", "info", "--query", "property", "--property", "ID_SERIAL", device_path],
        capture_output=True, text=True, check=True
    ).stdout.split("=")[-1].strip()

    with open("/etc/usbkey/usb-uuid", "w") as f:
        f.write(usb_uuid)
    with open("/etc/usbkey/usb-serial", "w") as f:
        f.write(usb_serial)

    print(f"USB drive initialized successfully.")
    print(f"Serial: {usb_serial}")
    print(f"LUKS UUID: {usb_uuid}")
