import os
import tempfile
import subprocess
from .crypto import derive_machine_key
from .luks_manager import add_key_slot

def register_machine(device_path: str):
    """Register this machine to work with an existing formatted USB drive."""
    if os.getuid() != 0:
        raise PermissionError("Machine registration requires root privileges.")

    # Find the unencrypted and encrypted partitions
    part_prefix = "p" if "nvme" in device_path or "mmcblk" in device_path else ""
    part_unenc = f"{device_path}{part_prefix}1"
    part_enc = f"{device_path}{part_prefix}2"

    if not os.path.exists(part_unenc) or not os.path.exists(part_enc):
        raise FileNotFoundError("USB partitions not found. Has it been initialized?")

    # 1. Mount unencrypted partition to read keysalt
    salt = None
    with tempfile.TemporaryDirectory() as tmpdir:
        subprocess.run(["mount", part_unenc, tmpdir], check=True)
        try:
            salt_path = os.path.join(tmpdir, "keysalt")
            if not os.path.exists(salt_path):
                raise FileNotFoundError("Keysalt file not found on unencrypted partition.")
            with open(salt_path, "rb") as f:
                salt = f.read()
        finally:
            subprocess.run(["umount", tmpdir], check=True)

    # 2. Derive key for this new machine
    new_mkey = derive_machine_key(salt)

    # 3. Request user to input the master key or use an existing key file to unlock LUKS
    # to add the new key slot.
    print("To register this machine, we need to unlock the LUKS container.")
    print("Please plug in the USB to a currently authorized machine to fetch its key, or enter passphrase if set.")

    # We will use temporary key file to register the key slot
    temp_key = input("Enter path to a valid machine.key from an authorized host, or press Enter to type password: ").strip()

    os.makedirs("/etc/usbkey", exist_ok=True)
    temp_new_key = "/tmp/usbkey_new.key"
    with open(temp_new_key, "wb") as f:
        f.write(new_mkey)

    try:
        if temp_key and os.path.exists(temp_key):
            add_key_slot(part_enc, temp_key, temp_new_key)
        else:
            # Let cryptsetup prompt for prompt-based unlock
            print("Cryptsetup will now ask for the master passphrase:")
            subprocess.run(
                ["cryptsetup", "luksAddKey", part_enc, temp_new_key],
                check=True
            )

        # Save derived key on the host
        host_key_path = "/etc/usbkey/machine.key"
        shutil.copy(temp_new_key, host_key_path)
        os.chmod(host_key_path, 0o400)

        # Write uuid/serial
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

        print("Machine successfully registered!")
    finally:
        if os.path.exists(temp_new_key):
            os.remove(temp_new_key)
