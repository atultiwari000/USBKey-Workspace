# USBKey: how it works, how to extend it, and how to secure it

This project treats an encrypted USB drive as a physical login credential and
as a portable development profile. The computer keeps a small machine-specific
key locally. When the matching USB is present, the computer unlocks and mounts
the encrypted partition, then SDDM logs the configured user in without asking
for the normal account password.

## The boot sequence

1. Linux starts systemd and the display manager.
2. The USB block device appears. `99-usbkey.rules` asks systemd to start the
   templated insert service for the removable LUKS partition. This keeps the
   long-running decrypt/mount work out of the udev worker.
3. `usbkey-daemon` uses `cryptsetup` and `/etc/usbkey/machine.key` to open the
   LUKS volume as `/dev/mapper/usbkey_crypt`.
4. The volume is mounted at `/mnt/usbkey`.
5. SDDM reads its autologin configuration. Its `sddm-autologin` PAM stack also
   runs `pam_check.py`, so autologin is refused when the USB is absent.
   `pam_check.py` reads the root-created `/run/sddm/usbkey-present` marker because
   Fedora's SELinux `xdm_t` domain cannot reliably inspect the encrypted USB
   device directly.
6. For an ordinary login, PAM runs `pam_check.py` as a sufficient method. It
   accepts the login without a password only when the mapper exists, the volume
   is genuinely mounted, and `configs/hostnames.yaml` exists. Without the USB,
   the normal account password remains available.
7. After the graphical session is ready, `usbkey-workspace.service` reads the
   hostname mapping, runs workspace setup commands, and
   asks VS Code to open each configured project folder.
8. A lock prevents boot and udev events from running the daemon concurrently.
9. A per-boot runtime marker prevents the enabled workspace unit and a device
   insertion event from launching the same workspace twice.
10. If the USB is removed, the udev remove rule locks sessions, unmounts the
   volume, and closes the LUKS mapper.

The boot service and the udev rule are intentionally installed on the laptop.
The USB supplies the encrypted data and the physical presence signal. A USB
drive cannot reliably install or register a PAM/systemd rule before Linux has
mounted it, so a target operating system needs a local installation.

## What each library or system component does

| Component | Responsibility |
| --- | --- |
| Python | Coordinates the daemon, config loading, session discovery, and workspace processes. |
| `click` | Provides the `usbkey-init`, `usbkey-register`, and `usbkey-daemon` command-line interfaces. |
| `PyYAML` | Safely parses the hostname and workspace YAML files. |
| `psutil` | Provides process and system helpers used by the project. |
| `cryptsetup` / LUKS | Encrypts the USB partition and opens it only when the local machine key is accepted. |
| `systemd-mount` | Mounts the unlocked mapper through PID 1 so the mount is visible to other services. |
| `udev` | Detects USB block-device add/remove events. |
| `systemd` | Starts the boot scan and coordinates service ordering. |
| SDDM | Provides the graphical login screen and autologin session. |
| PAM / `pam_exec` | Lets the small helper approve a login when the USB checks pass. |
| `loginctl` | Finds graphical sessions and locks them after USB removal. |
| `sudo -u` | Starts setup commands and GUI launch requests as the desktop user rather than root. |
| VS Code CLI | Requests that the user's existing VS Code desktop process open a configured folder. |

The Python package itself is divided into small responsibilities: `src/daemon`
handles insertion/removal, `src/auth` handles PAM and sessions,
`src/workspace` handles configuration and process launching, `src/provisioning`
creates/registers encrypted media, and `src/secrets` is the vault boundary.

## Extending the workspace profile

The active files are on the encrypted USB under `/mnt/usbkey/configs`. The
repository contains examples under `configs/`.

Open a folder automatically:

```yaml
workspaces:
  - name: api
    path: /home/your-linux-username/projects/api
    open_in: vscode
```

Run repeatable setup steps:

```yaml
workspaces:
  - name: api
    path: /home/your-linux-username/projects/api
    env:
      APP_ENV: development
    commands:
      - python3 -m venv .venv
      - .venv/bin/pip install -r requirements.txt
    open_in: vscode
```

Commands are separate shells, so an alias or `cd` in one command does not
survive into the next. For persistent shell state, put the commands in one
USB script and reference it:

```yaml
script: setup.sh
```

That script runs from `/mnt/usbkey/scripts/` as the logged-in user. This gives
you a practical, reviewable equivalent to an alias collection. Keep scripts
non-interactive because they run during device insertion.

To use different projects on different computers, map each hostname to its own
YAML file in `hostnames.yaml`. A `default` mapping is used when no hostname
matches.

## Password changes

Changing the Fedora account password does not invalidate the USB credential.
The password and the local LUKS key are separate. With the USB present, the
configured autologin path should still work. Without the USB, the new password
is used normally because the PAM helper is `sufficient`, not the only possible
authentication method.

One caveat is desktop keyrings: an autologin session may not automatically
unlock a keyring that was created with the old account password. That is a
separate keyring behavior, not a failure of USBKey. You may need to update the
keyring password or use a keyring policy appropriate for autologin.

## Changing Fedora to Ubuntu or Arch

The encrypted LUKS data and the YAML format are portable, but the installed
integration is distribution-specific. Reinstall USBKey after the OS change and
register the new installation with the USB if it has a new machine identity.

The installer currently assumes Fedora commands and packages (`dnf`) and is
written for SDDM. Ubuntu may use GDM and `apt`; Arch may use `pacman`, SDDM,
or another display manager. PAM file names, package names, session names, udev
details, and service defaults can differ. Do not copy `/etc` files blindly.

The safe migration pattern is:

1. Back up the encrypted USB and the old `/etc/usbkey/machine.key`.
2. Install the dependencies and USBKey integration for the new distribution.
3. Register the new OS/machine key against the existing USB. For a different
   machine, authorize that operation with the old key using
   `usbkey-register /dev/sdX --existing-key /path/to/old-machine.key`.
4. Verify the new desktop session name and PAM file.
5. Test with the USB present, then test the normal password path with it absent.

## Security model and improvements

The current design is a bearer-token design: possession of the USB plus access
to the laptop is enough to enter the configured account. It is convenient, but
anybody who finds the laptop with the USB inserted can use the desktop. Removal
locking reduces exposure after removal, but it does not undo an already copied
file or command output. The autologin PAM gate prevents a missing USB from
entering the desktop automatically; the lock service remains a fallback for
late device or session timing.

Important hardening steps include:

- Keep `/etc/usbkey/machine.key` root-owned with mode `0600`.
- Validate YAML paths and scripts against an allowlist if the USB may be used
  on an untrusted computer.
- Require an explicit signed configuration or a hash allowlist for scripts.
- Log and rate-limit insertion attempts without logging secrets.
- Use a short removal grace period and lock the desktop before unmounting.
- Keep full-disk encryption enabled so the local machine key cannot be copied
  offline.
- Do not store passwords in YAML; use the encrypted vault or an external secret
  manager.
- Consider disabling automatic workspace commands and allowing only the VS Code
  folder opener on machines where the USB is not fully trusted.

Stronger alternatives are TPM2-bound systemd credentials, a FIDO2 security key
with PAM U2F, a smart card, or a hardware-backed `systemd-cryptenroll` token.
Those options can require a cryptographic challenge response rather than
treating USB presence as sufficient. A native display-manager autologin is
simpler but has weaker physical security. Full-disk encryption with a hardware
token protects data at rest, while USBKey mainly automates an already-running
system's login and workspace setup.

## Verification commands

```bash
pytest -q
systemctl status usbkey-daemon.service usb-auto-lock.service
findmnt /mnt/usbkey
journalctl -u sddm -b
```

For a real security test, shut down, remove the USB, and confirm that the
normal password is required. Then reconnect it and confirm that the configured
workspace opens without running setup commands as root.
