import subprocess
import os
import re

from ..daemon.state import daemon_state
from ..workspace.launcher import launch_all_workspaces
from ..auth.session_manager import unlock_all_sessions

MAPPER_NAME = "usbkey_crypt"
MOUNT_POINT = "/mnt/usbkey"
MAPPER_DEV = f"/dev/mapper/{MAPPER_NAME}"
KEY_FILE = "/etc/usbkey/machine.key"
PRESENCE_FILE = "/run/sddm/usbkey-present"
WORKSPACE_FILE = "/run/sddm/usbkey-workspace-launched"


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


def _resolve_device(device: str) -> str:
    """Resolve the device path from the udev device name."""
    if not device:
        raise ValueError("device is required for insert events")
    if device.startswith("/dev/"):
        return device
    return f"/dev/{device}"


def _partition_for_disk(device_path: str) -> str:
    """Return partition 2 for a whole-disk device path."""
    basename = os.path.basename(device_path)
    separator = "p" if re.search(r"(nvme\d+n\d+|mmcblk\d+)$", basename) else ""
    return f"{device_path}{separator}2"


def _resolve_encrypted_partition(device: str) -> str:
    """Accept either a whole USB disk or the encrypted partition itself."""
    dev_path = _resolve_device(device)
    basename = os.path.basename(dev_path)

    if re.search(r"(nvme\d+n\d+p\d+|mmcblk\d+p\d+|sd[a-z]+\d+)$", basename):
        return dev_path

    return _partition_for_disk(dev_path)


def handle_insert(device: str) -> None:
    already_verified = (
        os.path.isfile(PRESENCE_FILE)
        and _mapper_active()
        and _is_mounted()
    )
    partition_path = _resolve_encrypted_partition(device)

    if not already_verified:
        try:
            os.unlink(WORKSPACE_FILE)
        except (FileNotFoundError, PermissionError):
            pass

    if not os.path.exists(partition_path):
        raise FileNotFoundError(f"Partition {partition_path} not found. Is the USB plugged in?")

    # 1. Decrypt. This is idempotent: skip if the mapper already exists.
    if not _mapper_active():
        subprocess.run(
            ["cryptsetup", "open", "--key-file", KEY_FILE, partition_path, MAPPER_NAME],
            check=True
        )
        daemon_state.record_mount(MAPPER_NAME, MOUNT_POINT)

    # 2. Mount through PID 1 so udev does not trap it in a private namespace.
    if not _is_mounted():
        os.makedirs(MOUNT_POINT, exist_ok=True)
        subprocess.run(
            ["systemd-mount", MAPPER_DEV, MOUNT_POINT],
            check=True
        )
        daemon_state.record_mount(MAPPER_NAME, MOUNT_POINT)
    else:
        daemon_state.record_mount(MAPPER_NAME, MOUNT_POINT)

    # This marker is readable by SDDM's SELinux domain, unlike the device and
    # encrypted mount labels. /run is cleared on every boot.
    try:
        os.makedirs(os.path.dirname(PRESENCE_FILE), mode=0o755, exist_ok=True)
        if os.path.exists("/usr/bin/chcon"):
            subprocess.run(
                ["/usr/bin/chcon", "-t", "xdm_var_run_t", os.path.dirname(PRESENCE_FILE)],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
        with open(PRESENCE_FILE, "w") as marker:
            marker.write("verified\n")
        os.chmod(PRESENCE_FILE, 0o644)
        if os.path.exists("/usr/bin/chcon"):
            subprocess.run(
                ["/usr/bin/chcon", "-t", "xdm_var_run_t", PRESENCE_FILE],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except OSError as error:
        print(f"Could not write USB presence marker: {error}")

    # GUI workspaces are launched by usbkey-workspace.service after SDDM has
    # created the graphical session. This mount phase must finish before SDDM.
    if already_verified:
        return


def handle_workspace() -> None:
    """Unlock sessions and launch configured workspaces after the GUI exists."""
    if not os.path.isfile(PRESENCE_FILE):
        return

    try:
        marker_fd = os.open(
            WORKSPACE_FILE,
            os.O_WRONLY | os.O_CREAT | os.O_EXCL,
            0o644,
        )
        try:
            os.write(marker_fd, b"starting\n")
        finally:
            os.close(marker_fd)
        if os.path.exists("/usr/bin/chcon"):
            subprocess.run(
                ["/usr/bin/chcon", "-t", "xdm_var_run_t", WORKSPACE_FILE],
                check=False,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.DEVNULL,
            )
    except FileExistsError:
        return
    except OSError as error:
        print(f"Could not claim workspace startup: {error}")
        return

    unlock_all_sessions()
    if not launch_all_workspaces():
        try:
            os.unlink(WORKSPACE_FILE)
        except (FileNotFoundError, PermissionError):
            pass


def handle_remove() -> None:
    """Handle USB remove event. Lock sessions, unmount, close LUKS."""
    from ..auth.session_manager import lock_all_sessions
    lock_all_sessions()

    if _is_mounted():
        subprocess.run(["systemd-umount", MOUNT_POINT], check=False)

    if _mapper_active():
        subprocess.run(["cryptsetup", "close", MAPPER_NAME], check=False)

    try:
        os.unlink(PRESENCE_FILE)
    except (FileNotFoundError, PermissionError):
        pass
    try:
        os.unlink(WORKSPACE_FILE)
    except (FileNotFoundError, PermissionError):
        pass

    daemon_state.clear_mount()
