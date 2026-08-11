import os
import psutil

def is_pid_alive(pid: int) -> bool:
    try:
        if psutil.pid_exists(pid):
            process = psutil.Process(pid)
            if process.status() != psutil.STATUS_ZOMBIE:
                return True
    except psutil.NoSuchProcess:
        pass
    return False

def get_running_children(parent_pid: int) -> list[int]:
    """Find all running child processes of a given pid"""
    try:
        parent = psutil.Process(parent_pid)
        return [child.pid for child in parent.children(recursive=True)]
    except psutil.NoSuchProcess:
        return []
