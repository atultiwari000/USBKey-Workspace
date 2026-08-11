import os
import hashlib
import hmac

def get_machine_id() -> bytes:
    """Retrieve the hardware `/etc/machine-id` as bytes."""
    path = "/etc/machine-id"
    if not os.path.exists(path):
        # Fallback to debian/ubuntu DBUS path
        path = "/var/lib/dbus/machine-id"

    if not os.path.exists(path):
        raise FileNotFoundError("System machine-id not found.")

    with open(path, "r") as f:
        return f.read().strip().encode("utf-8")

def derive_machine_key(salt: bytes) -> bytes:
    """Derive key using HMAC-SHA256(machine_id, salt)."""
    mac_id = get_machine_id()
    return hmac.new(mac_id, salt, hashlib.sha256).digest()
