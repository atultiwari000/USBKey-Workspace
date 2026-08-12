import subprocess
import os

from ..daemon.state import daemon_state
from ..workspace.launcher import launch_all_workspaces
from ..auth.session_manager import unlock_all_sessions

MAPPER_NAME = "usbkey_crypt"
MOUNT_POINT = "/mnt/usbkey"
MAPPER_DEV = f"/dev/mapper/{MAPPER_NAME}"
KEY_FILE = "/etc/usbkey/machine.key"


def _mapper_active() -> bool:
    return os.path.exists(MAPPER_DEV)


def _is_mounted() -> bool:
    """Check if /mnt/usbkey is actually mounted."""
    try:
        with open("/proc/mounts", "r") as f:
            for line in f:
                if f" {MOUNT_POINT} " in line:
                    return True
    except Exception:
        pass
    return False


def handle_insert(device: str) -> None:
    # Resolve partition path
    if device.startswith("/dev/"):
        dev_path = device
    else:
        dev_path = f"/dev/{device}"
    partition_path = f"{dev_path}2"

    if not os.path.exists(partition_path):
        raise FileNotFoundError(f"Partition {partition_path} not found. Is the USB plugged in?")

    # 1. Decrypt (idempotent — skip if mapper already active)
    if not _mapper_active():
        subprocess.run(
            ["cryptsetup", "open", "--key-file", KEY_FILE, partition_path, MAPPER_NAME],
            check=True
        )
        daemon_state.record_mount(MAPPER_NAME, MOUNT_POINT)

    # 2. Mount (idempotent — skip if already mounted)
    if not _is_mounted():
        os.makedirs(MOUNT_POINT, exist_ok=True)
        subprocess.run(["mount", MAPPER_DEV, MOUNT_POINT], check=True)
        daemon_state.record_mount(MAPPER_NAME, MOUNT_POINT)

    # 3. Unlock sessions + launch workspaces
    unlock_all_sessions()
    launch_all_workspaces()


def handle_remove() -> None:
    """Handle USB remove event. Lock sessions, unmount, close LUKS."""
    from ..auth.session_manager import lock_all_sessions
    lock_all_sessions()

    if _is_mounted():
        subprocess.run(["umount", MOUNT_POINT], check=False)

    if _mapper_active():
        subprocess.run(["cryptsetup", "close", MAPPER_NAME], check=False)

    daemon_state.clear_mount()
