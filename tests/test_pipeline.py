import unittest
from unittest.mock import patch, MagicMock
from src.daemon.pipeline import handle_insert, handle_remove
from src.daemon.state import daemon_state

class TestPipeline(unittest.TestCase):
    def setUp(self):
        daemon_state.clear_mount()

    @patch("src.workspace.launcher.run_as_user")
    @patch("src.workspace.launcher.get_graphical_user")
    @patch("src.workspace.launcher.load_workspace_config")
    @patch("src.daemon.pipeline.unlock_all_sessions")
    @patch("src.daemon.pipeline.subprocess.run")
    @patch("src.daemon.pipeline.os.makedirs")
    @patch("src.daemon.pipeline._is_mounted", return_value=False)
    @patch("src.daemon.pipeline._mapper_active", return_value=False)
    @patch("src.daemon.pipeline.os.path.exists", return_value=True)
    def test_handle_insert_success(self, mock_exists, mock_mapper, mock_mounted,
                                    mock_makedirs, mock_run, mock_unlock,
                                    mock_load_config, mock_get_user, mock_run_as_user):
        mock_get_user.return_value = "testuser"
        mock_load_config.return_value = {
            "workspaces": [
                {"name": "test-ws", "path": "/tmp", "commands": ["echo hello"]}
            ]
        }
        mock_proc = MagicMock()
        mock_proc.pid = 12345
        mock_proc.wait.return_value = None
        mock_run_as_user.return_value = mock_proc

        handle_insert("sdb")

        self.assertTrue(daemon_state.mounted)
        self.assertEqual(daemon_state._mapper_name, "usbkey_crypt")
        self.assertEqual(daemon_state._mount_point, "/mnt/usbkey")

        # cryptsetup open + mount called; SELinux labeling may add helper calls.
        self.assertIn(
            ["cryptsetup", "open", "--key-file", "/etc/usbkey/machine.key",
             "/dev/sdb2", "usbkey_crypt"],
            [call.args[0] for call in mock_run.call_args_list],
        )
        self.assertIn(
            ["systemd-mount", "/dev/mapper/usbkey_crypt", "/mnt/usbkey"],
            [call.args[0] for call in mock_run.call_args_list],
        )

    @patch("src.daemon.pipeline.subprocess.run")
    @patch("src.daemon.pipeline._mapper_active", return_value=True)
    @patch("src.daemon.pipeline._is_mounted", return_value=True)
    def test_handle_remove_success(self, mock_mounted, mock_mapper, mock_run):
        daemon_state.record_mount("usbkey_crypt", "/mnt/usbkey")

        handle_remove()

        self.assertFalse(daemon_state.mounted)
        self.assertTrue(mock_run.called)
