import click
import sys
from src.provisioning.usbkey_init import init_usbkey
from src.provisioning.usbkey_register import register_machine
from src.secrets.vault import Vault

from src.daemon.pipeline import handle_insert, handle_remove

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
def register_cmd(device_path):
    """Register this machine to work with an existing authenticated USB."""
    try:
        register_machine(device_path)
    except Exception as e:
        click.echo(f"Error: {e}", err=True)
        sys.exit(1)

@click.command()
@click.option('--action', type=click.Choice(['insert', 'remove']), required=True)
@click.option('--device', help="Kernel device name (e.g. sdb)")
def daemon_cmd(action, device):
    """Run daemon task triggered by udev rules."""
    try:
        if action == "insert":
            handle_insert(device)
        elif action == "remove":
            handle_remove()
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
