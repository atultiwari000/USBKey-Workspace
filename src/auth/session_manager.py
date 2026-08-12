import subprocess


def _session_info(session_id: str) -> dict[str, str]:
    res = subprocess.run(
        ["loginctl", "show-session", session_id],
        capture_output=True,
        text=True,
        check=True,
    )
    info = {}
    for row in res.stdout.strip().split("\n"):
        if "=" in row:
            key, value = row.split("=", 1)
            info[key] = value
    return info


def get_graphical_sessions() -> list[str]:
    """Get active graphical user session IDs."""
    try:
        res = subprocess.run(["loginctl", "list-sessions", "--no-legend"], capture_output=True, text=True, check=True)
        sessions = []
        for line in res.stdout.strip().split("\n"):
            parts = line.split()
            if parts:
                s_id = parts[0]
                info = _session_info(s_id)
                if (
                    info.get("Class") == "user"
                    and info.get("Type") in ("wayland", "x11")
                    and info.get("State") == "active"
                ):
                    sessions.append(s_id)
        return sessions
    except Exception:
        return []


def get_active_sessions() -> list[str]:
    """Backward-compatible alias for graphical sessions."""
    return get_graphical_sessions()

def lock_all_sessions():
    """Lock all active user sessions."""
    try:
        subprocess.run(["loginctl", "lock-sessions"], check=True)
    except Exception as e:
        print(f"Error locking sessions: {e}")

def unlock_all_sessions():
    """Unlock all active user sessions."""
    for s_id in get_graphical_sessions():
        try:
            subprocess.run(["loginctl", "unlock-session", s_id], check=True)
        except Exception as e:
            print(f"Error unlocking session {s_id}: {e}")
