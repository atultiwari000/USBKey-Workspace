import subprocess

def get_graphical_user() -> str:
    """Retrieve username of the active graphical session user."""
    try:
        # Get active sessions
        res = subprocess.run(["loginctl", "list-sessions", "--no-legend"], capture_output=True, text=True, check=True)
        for line in res.stdout.strip().split("\n"):
            parts = line.split()
            if not parts:
                continue
            s_id = parts[0]
            # Query session details
            show_res = subprocess.run(["loginctl", "show-session", s_id], capture_output=True, text=True, check=True)
            info = {}
            for row in show_res.stdout.strip().split("\n"):
                if "=" in row:
                    k, v = row.split("=", 1)
                    info[k] = v

            # Check if session is graphical and active
            if info.get("Type") in ("wayland", "x11") and info.get("State") == "active":
                return info.get("Name")
    except Exception as e:
        print(f"Error finding graphical user: {e}")

    # Fallback: check who owns /dev/console or is logged on tty
    try:
        user = subprocess.run(["who", "-m"], capture_output=True, text=True).stdout.split()
        if user:
            return user[0]
    except Exception:
        pass

    return "root" # fallback to root if nothing else found

def run_as_user(username: str, cmd: str, cwd: str = None, env: dict = None) -> subprocess.Popen:
    """Spawn a process as the target user, in the given directory."""
    # Prepare environment variables
    env_str = ""
    if env:
        env_str = " ".join(f'{k}="{v}"' for k, v in env.items()) + " "

    # Build script command
    cd_cmd = f"cd {cwd} && " if cwd else ""
    full_cmd = f"{env_str}{cd_cmd}{cmd}"

    # runuser runs login shell for context
    proc = subprocess.Popen([
        "runuser", "-l", username, "-c", full_cmd
    ])
    return proc
