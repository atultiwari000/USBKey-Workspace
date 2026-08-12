import os
import shlex
import socket
import time
from urllib.parse import quote

import yaml

from .user_runner import get_graphical_user, run_as_user
from ..daemon.state import daemon_state

from ..secrets.vault import Vault

MOUNT_POINT = "/mnt/usbkey"


def load_workspace_config() -> dict:
    """Read hostname yaml and corresponding workspace config from mounted USB."""
    hostnames_path = os.path.join(MOUNT_POINT, "configs", "hostnames.yaml")

    if not os.path.exists(hostnames_path):
        raise FileNotFoundError(f"hostnames.yaml not found at {hostnames_path}")

    with open(hostnames_path, "r") as f:
        mapping = yaml.safe_load(f)

    hostname = socket.gethostname()
    if not isinstance(mapping, dict):
        raise ValueError("hostnames.yaml must contain a YAML mapping")

    machines = mapping.get("machines", {})
    if not isinstance(machines, dict):
        raise ValueError("hostnames.yaml machines entry must be a mapping")
    config_file = machines.get(hostname, machines.get("default", "default.yaml"))
    if not isinstance(config_file, str) or os.path.isabs(config_file):
        raise ValueError("workspace config filename must be relative")

    config_root = os.path.realpath(os.path.join(MOUNT_POINT, "configs"))
    config_path = os.path.realpath(os.path.join(config_root, config_file))
    if os.path.commonpath((config_root, config_path)) != config_root:
        raise ValueError("workspace config must stay inside the configs directory")
    if not os.path.exists(config_path):
        # Fallback to default
        config_path = os.path.join(config_root, "default.yaml")

    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Config path {config_path} not found.")

    with open(config_path, "r") as f:
        return yaml.safe_load(f)

def execute_workspace(workspace: dict, username: str):
    """Execute workspace setup sequentially, tracking alive PIDs."""
    workspace_name = workspace.get("name", "Unnamed Workspace")
    path = workspace.get("path")
    env = {}

    # Workspace-specific variables are intentionally plain config data. Keep
    # secrets separate so the config can be safely edited and versioned.
    configured_env = workspace.get("env", {})
    if isinstance(configured_env, dict):
        env.update({str(key): str(value) for key, value in configured_env.items()})

    # Set up environment variables/secrets if any
    try:
        secrets_conf = workspace.get("secrets", {})
        resolved = Vault.resolve_secrets(secrets_conf)
        env.update(resolved)
    except Exception as e:
        print(f"Error resolving secrets for {workspace_name}: {e}")

    # Run setup/pre-commands - supports both inline commands and external script
    script = workspace.get("script")
    commands = workspace.get("commands", [])

    if script:
        # script can be relative to USB mount or absolute
        if not script.startswith("/"):
            script = os.path.join(MOUNT_POINT, "scripts", script)
        if os.path.exists(script):
            print(f"[{workspace_name}] Running script: {script}")
            proc = run_as_user(username, script, cwd=path, env=env)
            proc.wait()
        else:
            print(f"[{workspace_name}] Script not found: {script}")
    else:
        for cmd in commands:
            print(f"[{workspace_name}] Running command: {cmd}")
            proc = run_as_user(username, cmd, cwd=path, env=env)
            proc.wait()

    # Launch main service / app
    run_cmd = workspace.get("run")
    open_in = workspace.get("open_in")

    if run_cmd:
        print(f"[{workspace_name}] Starting dev runner: {run_cmd}")
        proc = run_as_user(username, run_cmd, cwd=path, env=env)
        daemon_state.track_process(f"run_{workspace_name}", proc.pid)

    if open_in == "vscode" and path:
        print(f"[{workspace_name}] Opening VSCode")

        # Use the desktop URL handler instead of starting a second Electron
        # CLI process from udev. The handler forwards the folder to the user's
        # existing VS Code instance when one is already running.
        folder_uri = f"vscode://file{quote(os.path.abspath(path), safe='/')}"
        proc = run_as_user(username, f"gio open {shlex.quote(folder_uri)}", cwd=path, env=env)
        proc.wait()


def _wait_for_graphical_user(attempts: int = 60, delay: float = 1.0) -> str | None:
    """Wait briefly because USB udev events can arrive before SDDM finishes."""
    for _ in range(attempts):
        username = get_graphical_user(fallback=False)
        if username and username != "root":
            return username
        time.sleep(delay)
    return None

def launch_all_workspaces():
    """Load config, check running processes, and launch if necessary."""
    try:
        config = load_workspace_config()
    except Exception as e:
        print(f"Error loading configs: {e}")
        return False

    user = _wait_for_graphical_user()
    if not user:
        print("No graphical user session is ready; workspace launch deferred")
        return False

    for ws in config.get("workspaces", []):
        ws_name = ws.get("name")

        # Check if code/run processes are already running
        run_alive = daemon_state.is_process_alive(f"run_{ws_name}")
        code_alive = daemon_state.is_process_alive(f"code_{ws_name}")

        if run_alive or code_alive:
            print(f"Workspace '{ws_name}' seems already running. Skipping launch.")
            continue

        print(f"Launching workspace: {ws_name}")
        execute_workspace(ws, user)

    return True
