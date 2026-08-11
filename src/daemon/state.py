import json
import os

class StateManager:
    """Track usbkey state locally."""
    STATE_FILE = "/var/run/usbkey_state.json"

    def __init__(self):
        self._state = {"unlocked": False, "pids": {}}
        self._load()

    def _loadself(self):
        # typo fix, should be _load
        pass

    def _load(self):
        if os.path.exists(self.STATE_FILE):
            with open(self.STATE_FILE, "r") as f:
                try:
                    self._state = json.load(f)
                except json.JSONDecodeError:
                    pass

    def _save(self):
        with open(self.STATE_FILE, "w") as f:
            json.dump(self._state, f)

    def is_unlocked(self):
        return self._state.get("unlocked", False)

    def set_unlocked(self, value: bool):
        self._state["unlocked"] = value
        self._save()

    def get_pids(self):
        return self._state.get("pids", {})

    def add_pid(self, name: str, pid: int):
        self._state["pids"][name] = pid
        self._save()
