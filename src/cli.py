import click
import fcntl
import os
import sys
from src.provisioning.usbkey_init import init_usbkey
from src.provisioning.usbkey_register import register_machine
from src.secrets.vault import Vault

from src.daemon.pipeline import handle_insert, handle_remove, handle_workspace


def _run_daemon_action(action, device):
    """Serialize boot, udev, and manual daemon actions."""
    os.makedirs("/run/lock", exist_ok=True)
    lock_fd = os.open("/run/lock/usbkey-daemon.lock", os.O_CREAT | os.O_RDWR, 0o600)
    try:
        try:
            fcntl.flock(lock_fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            return
        if action == "insert":
            handle_insert(device)
        elif action == "remove":
            handle_remove()
        else:
            handle_workspace()
    finally:
        os.close(lock_fd)

@click.group()
def cli():
    """USB AutoKey Management CLI"""
    pass

@click.command()
@click.argument('device_path')
def init_cmd(device_path):
    """Format and provision a new USB pendrive at DEVICE_PATH."""
    try:
        init_usbkey(device_path)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

@click.command()
@click.argument('device_path')
@click.option('--existing-key', type=click.Path(exists=True, dir_okay=False), default=None,
              help="Existing key file used to authorize adding this machine.")
def register_cmd(device_path, existing_key):
    """Register this machine to work with an existing authenticated USB."""
    try:
        register_machine(device_path, existing_key)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

@click.command()
@click.option('--action', type=click.Choice(['insert', 'remove', 'workspace']), required=True)
@click.option('--device', help="Kernel device name (e.g. sdb)")
def daemon_cmd(action, device):
    """Run daemon task triggered by udev rules."""
    try:
        _run_daemon_action(action, device)
    except Exception as e:
        click.echo(f"Daemon Error: {e}", err=True)
        sys.exit(1)

@click.command()
@click.argument('key')
@click.argument('value')
def set_secret_cmd(key, value):
    """Set a secret in the encrypted vault."""
    try:
        Vault.initialize()
        secrets = Vault.load()
        secrets[key] = value
        Vault.save(secrets)
        click.echo(f"Secret '{key}' set successfully.")
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

@click.command()
@click.argument('key')
def get_secret_cmd(key):
    """Retrieve a secret from the encrypted vault."""
    try:
        secrets = Vault.load()
        if key in secrets:
            click.echo(secrets[key])
        else:
            click.echo(f"Secret '{key}' not found.", err=True)
            sys.exit(1)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

cli.add_command(init_cmd)
cli.add_command(register_cmd)
cli.add_command(daemon_cmd)
cli.add_command(set_secret_cmd, name="set-secret")
cli.add_command(get_secret_cmd, name="get-secret")

if __name__ == '__main__':
    cli()
