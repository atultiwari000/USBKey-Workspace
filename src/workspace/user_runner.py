import os
import pwd
import re
import shlex
import subprocess


def get_graphical_user(fallback: bool = True) -> str | None:
    """Retrieve username of the active graphical session user."""
    try:
        res = subprocess.run(
            ["loginctl", "list-sessions", "--no-legend"],
            capture_output=True, text=True, check=True
        )
        for line in res.stdout.strip().split("\n"):
            parts = line.split()
            if not parts:
                continue
            s_id = parts[0]
            show_res = subprocess.run(
                ["loginctl", "show-session", s_id],
                capture_output=True, text=True, check=True
            )
            info = {}
            for row in show_res.stdout.strip().split("\n"):
                if "=" in row:
                    k, v = row.split("=", 1)
                    info[k] = v
            if (
                info.get("Class") == "user"
                and info.get("Type") in ("wayland", "x11")
                and info.get("State") == "active"
            ):
                return info.get("Name")
    except Exception as e:
        print(f"Error finding graphical user: {e}")

    if not fallback:
        return None

    # Fallback 1: SUDO_USER (user who invoked sudo)
    sudo_user = os.environ.get('SUDO_USER')
    if sudo_user:
        return sudo_user

    # Fallback 2: who command
    try:
        user = subprocess.run(["who", "-m"], capture_output=True, text=True).stdout.split()
        if user:
            return user[0]
    except Exception:
        pass

    # Fallback 3: first human user (UID >= 1000)
    try:
        for entry in pwd.getpwall():
            if entry.pw_uid >= 1000 and entry.pw_uid < 65534:
                return entry.pw_name
    except Exception:
        pass

    return "root"


def _get_user_session_env(username: str) -> dict[str, str]:
    """Build minimal GUI environment for target user from their session."""
    try:
        pw = pwd.getpwnam(username)
    except KeyError:
        return {}

    uid = pw.pw_uid
    home = pw.pw_dir
    runtime_dir = f"/run/user/{uid}"
    env = {
        "HOME": home,
        "USER": username,
        "LOGNAME": username,
        "XDG_RUNTIME_DIR": runtime_dir,
        "PATH": "/usr/local/bin:/usr/bin:/bin",
    }

    # Try to detect Wayland display from user runtime dir (most reliable)
    # Wayland socket lives at /run/user/<uid>/wayland-N
    import glob
    wayland_sockets = glob.glob(f"{runtime_dir}/wayland-*")
    # Filter out .lock files
    wayland_sockets = [s for s in wayland_sockets if not s.endswith(".lock")]
    if wayland_sockets:
        wayland_display = os.path.basename(sorted(wayland_sockets)[0])
        env["WAYLAND_DISPLAY"] = wayland_display

    # D-Bus socket: /run/user/<uid>/bus
    bus_socket = f"{runtime_dir}/bus"
    if os.path.exists(bus_socket):
        env["DBUS_SESSION_BUS_ADDRESS"] = f"unix:path={bus_socket}"

    # Pass display/session vars from current env IF not already set
    for key in ("DISPLAY", "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS",
                "XAUTHORITY", "XDG_SESSION_TYPE"):
        if key not in env:
            val = os.environ.get(key)
            if val:
                env[key] = val

    return env


def run_as_user(username: str, cmd: str, cwd: str = None, env: dict = None) -> subprocess.Popen:
    """Spawn a process as the target user via sudo -u with explicit HOME.

    GUI apps (konsole, code) need correct HOME and XDG_RUNTIME_DIR
    to find user config files and Wayland/D-Bus sockets.
    """
    try:
        pw = pwd.getpwnam(username)
    except KeyError:
        pw = pwd.getpwnam("root")

    # Get base GUI environment for the user (detects Wayland/DBus sockets)
    base_env = _get_user_session_env(pw.pw_name)
    if not base_env:
        # Fallback to pure root exports if user finding failed
        base_env = {
            "HOME": pw.pw_dir,
            "USER": pw.pw_name,
            "LOGNAME": pw.pw_name,
            "XDG_RUNTIME_DIR": f"/run/user/{pw.pw_uid}",
        }

    # Build env exports for the subshell
    valid_env_name = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*$")
    exports = [
        f"{k}={shlex.quote(str(v))}"
        for k, v in base_env.items()
        if valid_env_name.match(k)
    ]

    # Merge caller-supplied env without overriding core GUI variables.
    core_vars = {
        "HOME", "USER", "LOGNAME", "XDG_RUNTIME_DIR", "PATH",
        "WAYLAND_DISPLAY", "DBUS_SESSION_BUS_ADDRESS",
    }
    if env:
        for k, v in env.items():
            if k not in core_vars and valid_env_name.match(k):
                exports.append(f"{k}={shlex.quote(str(v))}")

    cd_prefix = f"cd {shlex.quote(cwd)} && " if cwd else ""
    full_cmd = f"export {' '.join(exports)} && {cd_prefix}{cmd}"

    proc = subprocess.Popen([
        "sudo", "-u", username, "bash", "-c", full_cmd
    ])
    return proc
