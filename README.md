# USBKey Workspace

An encrypted USB credential that can unlock a registered laptop, enable passwordless graphical login, and open a configured development workspace in VS Code.

## What it does

When the registered USB is connected, USBKey unlocks its LUKS2 partition, mounts the encrypted workspace, allows SDDM autologin, and launches the project configured for that laptop. Removing the USB locks the graphical session and unmounts the encrypted volume.

## Important security model

The USB and the laptop's local machine key work together. The USB alone is not enough for a registered laptop, and the local key alone cannot unlock the USB. Because this is automatic login, anyone with the unlocked laptop and inserted USB can access the configured account.

The laptop keeps its key at `/etc/usbkey/machine.key`. Keep this file root-owned with mode `600`, and do not commit or copy it casually.

The repository includes `.env.example` only as a template. Copy it to `.env`
for each laptop; `.env` is ignored by Git. Device serials, UUIDs, machine IDs,
LUKS keys, age identities, vault files, and old-key backups must remain outside
the repository.

## Requirements

The current installer targets:

- Fedora Linux
- SDDM
- KDE Plasma Wayland
- Python 3.11 or newer
- A removable USB drive with a second LUKS2 partition

The encrypted USB data and YAML configuration are portable, but the system integration must be installed again after changing distributions or display managers.

## First laptop: create a new USB

Warning: `usbkey-init` repartitions and formats the selected device. Confirm the device path carefully.

```bash
cd /path/to/usbkey
cp .env.example .env
# Edit .env with this laptop's username, hostname, and workspace path.
chmod +x install.sh
sudo ./install.sh
sudo usbkey-init /dev/sdX
```

Replace `/dev/sdX` with the whole USB disk, not a partition such as `/dev/sdX2`.

After initialization, unlock the new volume and place the configuration files under:

```text
/mnt/usbkey/configs/hostnames.yaml
/mnt/usbkey/configs/<machine-config>.yaml
/mnt/usbkey/scripts/<optional-script>.sh
```

The repository includes examples in `configs/` and `scripts/`.

## Existing USB: register another laptop

On the old laptop, securely copy its local key to the new laptop. Do not place it on the USB or in source control:

```bash
sudo install -m 600 /etc/usbkey/machine.key /tmp/old-machine.key
```

Transfer `/tmp/old-machine.key` through a trusted private method. On the new laptop:

```bash
cd /path/to/usbkey
sudo ./install.sh
sudo usbkey-register /dev/sdX --existing-key /path/to/old-machine.key
```

The command derives a new key from the new laptop's `/etc/machine-id`, adds it as a new LUKS key slot using the old key for authorization, and stores the new key locally. Remove the temporary old key afterward:

```bash
shred -u /path/to/old-machine.key
```

If the old key is unavailable, the existing USB cannot safely authorize a new machine through this tool. Use a still-authorized laptop or a deliberate LUKS recovery-key procedure.

Never run `usbkey-init` on an existing USB you want to preserve.

## Configure a project

Edit the encrypted USB configuration for the target hostname. Do not put
machine-specific values in the public repository's example files:

```yaml
machines:
  your-hostname: workstation.yaml
  default: workstation.yaml
```

Then configure the project in `workstation.yaml`:

```yaml
name: workstation

workspaces:
  - name: usbkey-dev
    path: /home/your-linux-username/projects/your-project
    env:
      APP_ENV: development
    commands:
      - echo "workspace started"
    open_in: vscode
```

`path` is the folder opened in VS Code. Use an absolute path. Commands run in order as the logged-in user. Separate commands do not share shell state, so use a script for persistent setup:

```yaml
workspaces:
  - name: api
    path: /home/your-linux-username/projects/api
    script: setup.sh
    open_in: vscode
```

The script is loaded from `/mnt/usbkey/scripts/setup.sh`. Keep insertion scripts non-interactive and review them like executable code.

For secrets, use the encrypted vault support rather than putting passwords in YAML:

```yaml
secrets:
  API_TOKEN: vault:api-token
```

## Verify an installation

Run these checks after installation:

```bash
pytest -q
systemctl is-enabled usbkey-daemon.service usbkey-workspace.service usb-auto-lock.service
systemctl status usbkey-daemon.service usbkey-workspace.service
findmnt /mnt/usbkey
ls -l /run/sddm/usbkey-present
env PAM_TYPE=auth /opt/usbkey/bin/pam_check.py
```

Expected results include enabled services, a mount at `/mnt/usbkey`, the presence marker, and PAM exit status `0` while the authorized USB is connected.

Check the boot/login path with:

```bash
journalctl -b -u usbkey-daemon.service -u 'usbkey-insert@sda2.service' -u sddm.service
```

Replace `sda2` with the actual encrypted USB partition name. Look for successful LUKS opening, mounting, SDDM autologin, and the Plasma session.

## Test failure behavior

With the USB removed, the normal laptop password should be required. After removal while logged in, USBKey should lock the session and unmount `/mnt/usbkey`.

Do not test by changing `/etc/machine-id` on a working installation. That identifier is used by many Linux services. To test invalidation, temporarily move `/etc/usbkey/machine.key` instead and restore it afterward.

## Distribution changes

The architecture is portable, but `install.sh` currently uses Fedora's `dnf` and configures SDDM. On Ubuntu or Arch, adapt these parts:

- Replace `dnf` packages with the distribution's package manager.
- Install the chosen display manager's PAM package and configuration.
- Use the actual desktop session name from `/usr/share/wayland-sessions/`.
- Keep the systemd units, udev rule, local key, and mount paths consistent.
- Register the new installation with `usbkey-register` and an authorized existing key.

Before enabling automatic login on a new system, first verify that normal password login still works without the USB.

## Main files

- `install.sh`: installs dependencies, Python package, PAM integration, systemd units, and udev rules.
- `src/daemon/pipeline.py`: unlocks, mounts, marks USB presence, handles removal, and starts workspace processing.
- `src/auth/pam_check.py`: lets SDDM autologin only when the verified runtime marker exists.
- `usbkey-daemon.service`: scans for an already-connected USB during boot.
- `usbkey-insert@.service`: handles a USB add event through systemd.
- `usbkey-workspace.service`: launches configured workspaces after the graphical user session is ready.
- `99-usbkey.rules`: connects USB block events to the insert service and removal handler.
- `configs/`: example hostname and workspace configuration.
- `USBKEY_GUIDE.md`: detailed architecture, security notes, and alternatives.

## Troubleshooting

```bash
journalctl -b -u usbkey-daemon.service -u usbkey-insert@sda2.service -u usbkey-workspace.service -u sddm.service
tail -n 100 /var/log/usbkey-daemon.log
lsblk -f
findmnt /mnt/usbkey
ls -l /etc/usbkey/machine.key /run/sddm/usbkey-present
```

Common causes are using a partition path instead of the whole disk during initialization, an incorrect SDDM session name, a missing or wrong machine key, a project path inaccessible to the configured user, or a YAML hostname mapping that does not match `hostnamectl --static`.
