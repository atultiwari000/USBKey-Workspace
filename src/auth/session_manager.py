import subprocess

def get_active_sessions() -> list[str]:
    """Get list of active session IDs."""
    try:
        res = subprocess.run(["loginctl", "list-sessions", "--no-legend"], capture_output=True, text=True, check=True)
        sessions = []
        for line in res.stdout.strip().split("\n"):
            parts = line.split()
            if parts:
                sessions.append(parts[0])
        return sessions
    except Exception:
        return []

def lock_all_sessions():
    """Lock all active user sessions."""
    try:
        subprocess.run(["loginctl", "lock-sessions"], check=True)
    except Exception as e:
        print(f"Error locking sessions: {e}")

def unlock_all_sessions():
    """Unlock all active user sessions."""
    for s_id in get_active_sessions():
        try:
            subprocess.run(["loginctl", "unlock-session", s_id], check=True)
        except Exception as e:
            print(f"Error unlocking session {s_id}: {e}")
