import os
import subprocess
import yaml
import socket
from .user_runner import get_graphical_user, run_as_user
from ..daemon.state import daemon_state
from ..daemon.process_tracker import is_pid_alive

from ..secrets.vault import Vault





def load_workspace_config() -> dict:
    """Read hostname yaml and corresponding workspace config from mounted USB."""
    mount_point = "/mnt/usbkey"
    hostnames_path = os.path.join(mount_point, "configs", "hostnames.yaml")

    if not os.path.exists(hostnames_path):
        raise FileNotFoundError(f"hostnames.yaml not found at {hostnames_path}")

    with open(hostnames_path, "r") as f:
        mapping = yaml.safe_load(f)

    hostname = socket.gethostname()
    config_file = mapping.get("machines", {}).get(hostname, "default.yaml")

    config_path = os.path.join(mount_point, "configs", config_file)
    if not os.path.exists(config_path):
        # Fallback to default
        config_path = os.path.join(mount_point, "configs", "default.yaml")

    if not os.path.exists(config_path):
        raise FileNotFoundError(f"Config path {config_path} not found.")

    with open(config_path, "r") as f:
        return yaml.safe_load(f)

def execute_workspace(workspace: dict, username: str):
    """Execute workspace setup sequentially, tracking alive PIDs."""
    workspace_name = workspace.get("name", "Unnamed Workspace")
    path = workspace.get("path")
    env = os.environ.copy()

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
            script = os.path.join("/mnt/usbkey", "scripts", script)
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

    if open_in == "vscode":
        print(f"[{workspace_name}] Opening VSCode")
        full_cmd = f"cd {path} && code ."
        proc = run_as_user(username, full_cmd, env=env)
        daemon_state.track_process(f"code_{path}", proc.pid)

def launch_all_workspaces():
    """Load config, check running processes, and launch if necessary."""
    try:
        config = load_workspace_config()
    except Exception as e:
        print(f"Error loading configs: {e}")
        return

    user = get_graphical_user()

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
