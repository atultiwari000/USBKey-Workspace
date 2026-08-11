import os
import subprocess
from .state import StateManager

from ..workspace.launcher import launch_all_workspaces
from ..auth.session_manager import unlock_all_sessions, lock_all_sessions

def handle_insert(device: str):
    print(f"USB inserted: {device}")
    state = StateManager()

    # 1. Decrypt LUKS (if not already opened)
    if not os.path.exists("/dev/mapper/usbkey"):
        # We need the key file from host
        key_file = "/etc/usbkey/machine.key"
        try:
            subprocess.run(["cryptsetup", "open", device, "usbkey", "--key-file", key_file], check=True)
        except subprocess.CalledProcessError:
            print("Failed to decrypt LUKS. Using invalid machine key?")
            return

    # 2. Mount
    if not os.path.ismount("/mnt/usbkey"):
        os.makedirs("/mnt/usbkey", exist_ok=True)
        subprocess.run(["mount", "/dev/mapper/usbkey", "/mnt/usbkey"], check=True)

    # 3. Unlock screen session directly if locked
    unlock_all_sessions()

    # 4. Handle Login/Auth
    # In practice, GDM auth is handled by PAM module for cold boots.

    # 5. Workspace Launcher
    if not state.is_unlocked():
        # Clean cold-start unlock
        state.set_unlocked(True)

    launch_all_workspaces()


def handle_remove():
    print("USB removed")
    state = StateManager()

    # 1. Lock screen (leave processes running)
    lock_all_sessions()

    # 2. Unmount & Close LUKS
    if os.path.ismount("/mnt/usbkey"):
        subprocess.run(["umount", "/mnt/usbkey"], check=True)
    if os.path.exists("/dev/mapper/usbkey"):
        subprocess.run(["cryptsetup", "close", "usbkey"], check=True)

    state.set_unlocked(False)
