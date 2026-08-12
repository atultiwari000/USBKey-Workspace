"""Runtime state tracker for USB AutoKey daemon.

Tracks mount state, session state, and running workspace processes.
"""


class DaemonState:
    """Runtime state for USB AutoKey daemon lifecycle."""

    def __init__(self):
        self._mounted = False
        self._mapper_name = None
        self._mount_point = None
        self._workspace_processes: dict[str, int] = {}

    @property
    def mounted(self) -> bool:
        return self._mounted

    @mounted.setter
    def mounted(self, value: bool):
        self._mounted = value

    def record_mount(self, mapper_name: str, mount_point: str):
        self._mapper_name = mapper_name
        self._mount_point = mount_point
        self._mounted = True

    def clear_mount(self):
        self._mapper_name = None
        self._mount_point = None
        self._mounted = False

    def track_process(self, workspace_name: str, pid: int):
        self._workspace_processes[workspace_name] = pid

    def untrack_process(self, workspace_name: str):
        self._workspace_processes.pop(workspace_name, None)

    def is_process_alive(self, workspace_name: str) -> bool:
        pid = self._workspace_processes.get(workspace_name)
        if pid is None:
            return False
        import os
        try:
            os.kill(pid, 0)  # Signal 0 checks existence without killing
            return True
        except (ProcessLookupError, OSError):
            return False

    def get_running_workspaces(self) -> list[str]:
        return [name for name in self._workspace_processes
                if self.is_process_alive(name)]

# Global instance
daemon_state = DaemonState()
