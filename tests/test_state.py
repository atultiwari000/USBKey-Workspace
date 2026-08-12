import pytest
from unittest.mock import patch
from src.daemon.state import DaemonState


@pytest.fixture
def state():
    """Fixture to create a fresh DaemonState for each test."""
    return DaemonState()


def test_initial_state(state):
    """State should start unmounted with no tracked processes."""
    assert state.mounted is False
    assert state.get_running_workspaces() == []


def test_record_mount(state):
    """Mount recording should set mount properties and mark mounted."""
    state.record_mount("usbkey_crypt", "/mnt/usbkey")
    assert state.mounted is True


def test_clear_mount(state):
    """Clear mount should reset to unmounted state."""
    state.record_mount("usbkey_crypt", "/mnt/usbkey")
    state.clear_mount()
    assert state.mounted is False


def test_track_process(state):
    """Track a workspace process PID."""
    state.track_process("api", 42)
    assert state._workspace_processes == {"api": 42}


def test_untrack_process(state):
    """Untrack should remove the process from tracking."""
    state.track_process("api", 42)
    state.untrack_process("api")
    assert state._workspace_processes == {}


def test_untrack_nonexistent_process(state):
    """Untrack non-existent process should not raise."""
    state.untrack_process("none")
    assert state._workspace_processes == {}


@patch("src.daemon.state.os.kill")
def test_is_process_alive_true(mock_kill, state):
    """Alive process check returns True."""
    state.track_process("api", 42)
    mock_kill.return_value = True  # os.kill doesn't really return anything

    result = state.is_process_alive("api")
    mock_kill.assert_called_with(42, 0)
    assert result is True


@patch("src.daemon.state.os.kill")
def test_is_process_alive_false(mock_kill, state):
    """Dead process check returns False."""
    state.track_process("api", 42)
    mock_kill.side_effect = ProcessLookupError

    result = state.is_process_alive("api")
    assert result is False


def test_is_process_alive_not_tracked(state):
    """Process not tracked at all returns False."""
    result = state.is_process_alive("none")
    assert result is False


@patch("src.daemon.state.os.kill")
def test_get_running_workspaces(mock_kill, state):
    """Only alive workspaces returned."""
    state.track_process("api", 42)
    state.track_process("frontend", 43)
    state.track_process("dead_worker", 44)

    def kill_side_effect(pid, signal):
        if pid == 44:
            raise ProcessLookupError
        return True

    mock_kill.side_effect = kill_side_effect

    result = state.get_running_workspaces()
    assert "api" in result
    assert "frontend" in result
    assert "dead_worker" not in result
    assert len(result) == 2
