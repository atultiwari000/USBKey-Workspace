# USB AutoKey — Encrypted Auto-Login & Workspace Launcher

## Context

Build a secure USB-based authentication and automation system for Fedora. On inserting an authorized pendrive into a registered machine:
1. Machine decrypts the USB using a machine-specific key
2. Auto-logs in at GDM login screen (or unlocks if locked)
3. Reads workspace config from USB and executes it (git pull, docker compose, open VSCode, npm run dev, etc.)

Security constraint: USB is LUKS-encrypted with machine-bound keys — useless if stolen and plugged into unauthorized machine.

---

## Architecture Overview

```
┌─────────────────────────────────────────────────────────────┐
│                      USB PENDRIVE                           │
│                                                             │
│  Partition 1 (unencrypted, 10MB)                           │
│  └── machine-id-hash  (identifies which key slot to use)   │
│                                                             │
│  Partition 2 (LUKS encrypted)                              │
│  ├── configs/                                              │
│  │   ├── hostnames.yaml      (hostname → config mapping)   │
│  │   ├── workstation-1.yaml  (workspace config)            │
│  │   └── server-prod.yaml   (workspace config)             │
│  ├── secrets/                                              │
│  │   └── credentials.enc    (encrypted passwords/tokens)   │
│  └── keys/                                                 │
│      └── gpg-key.asc        (for decrypting credentials)   │
└─────────────────────────────────────────────────────────────┘

┌─────────────────────────────────────────────────────────────┐
│                    HOST MACHINE                              │
│                                                             │
│  /etc/usbkey/                                              │
│  ├── machine.key         (LUKS key file, unique per host)  │
│  ├── usb-uuid            (expected USB UUID)               │
│  └── config.yaml         (local overrides)                 │
│                                                             │
│  /etc/udev/rules.d/                                        │
│  └── 99-usbkey.rules     (triggers on USB insert/remove)   │
│                                                             │
│  /opt/usbkey/                                              │
│  ├── usbkey-daemon       (main orchestrator)               │
│  ├── usb-decrypt.sh      (unlock LUKS partition)           │
│  ├── usb-auth.sh         (PAM/GDM login trigger)           │
│  ├── usb-workspace.sh    (workspace launcher)              │
│  └── usb-lock.sh         (lock on USB remove)              │
│                                                             │
│  PAM config:                                               │
│  └── /etc/pam.d/gdm-password (modified for USB auth)      │
└─────────────────────────────────────────────────────────────┘
```

---

## Component Breakdown

### 1. USB Provisioning Tool (`usbkey-init`)

**Purpose:** Format and provision a new USB pendrive.

**What it does:**
- Partition USB: small unencrypted partition + LUKS-encrypted partition
- Generate machine-specific LUKS key from `/etc/machine-id` + salt
- Store key on host at `/etc/usbkey/machine.key`
- Add key to LUKS key slot
- Create config directory structure on encrypted partition
- Record USB serial number / UUID for udev matching

**Language:** Python 3 (CLI tool using `click`)

**Key files:**
- `src/provisioning/usbkey_init.py` — main provisioning logic
- `src/provisioning/luks_manager.py` — LUKS create/open/key management
- `src/provisioning/partition.py` — partition table creation (via `parted`)

### 2. Machine Registration (`usbkey-register`)

**Purpose:** Register a new machine to work with an existing USB.

**What it does:**
- Derive machine-specific key: `HMAC-SHA256(master_salt, machine-id)`
- Add new LUKS key slot to USB's encrypted partition
- Write hostname → config mapping to USB
- Store key on this machine at `/etc/usbkey/machine.key`

**Key files:**
- `src/provisioning/usbkey_register.py`

### 3. udev Detection Layer

**Purpose:** Detect USB insert/remove and trigger the pipeline.

**udev rule (`/etc/udev/rules.d/99-usbkey.rules`):**
```
ACTION=="add", SUBSYSTEM=="block", ENV{ID_SERIAL}=="<usb-serial>", \
  RUN+="/opt/usbkey/usbkey-daemon --action=insert --device=%k"

ACTION=="remove", SUBSYSTEM=="block", ENV{ID_SERIAL}=="<usb-serial>", \
  RUN+="/opt/usbkey/usbkey-daemon --action=remove"
```

**Key files:**
- `src/daemon/udev_rules.py` — generates udev rules for registered USBs
- `configs/99-usbkey.rules.template`

### 4. Main Daemon (`usbkey-daemon`)

**Purpose:** Orchestrate the full pipeline on USB insert.

**Flow on FIRST insert (cold start):**
1. Verify USB serial/UUID matches registered device
2. Decrypt LUKS partition using `/etc/usbkey/machine.key`
3. Mount encrypted partition to `/mnt/usbkey`
4. Read `hostnames.yaml` → find config for this hostname
5. Trigger PAM authentication → user auto-logged in at GDM
6. Launch workspace config commands (git pull, docker compose, open vscode, npm run dev)
7. All processes run under user session — persist after USB removal

**Flow on USB REMOVE:**
1. Lock screen (`loginctl lock-session`) — GDM lock screen appears
2. **DO NOT kill any running processes** — VSCode, docker, npm dev all keep running
3. Unmount & close LUKS (secrets no longer accessible, but running processes unaffected)

**Flow on RE-INSERT (warm unlock):**
1. Decrypt + mount USB again
2. PAM auth → unlock screen (not a new login — same session resumes)
3. **Skip workspace commands** — everything is already running
4. Daemon checks state: if processes from config are still alive → no-op
5. Only re-runs commands for workspaces that crashed/stopped since last insert

**Key files:**
- `src/daemon/main.py` — entry point
- `src/daemon/pipeline.py` — insert/remove pipeline logic
- `src/daemon/state.py` — tracks mount state, session state, running processes
- `src/daemon/process_tracker.py` — monitors launched workspace processes (PIDs alive?)

### 5. Login Screen Authentication

**Purpose:** Auto-login at GDM when USB is inserted.

**Approach: Custom PAM module**

Instead of simulating keystrokes at login screen (fragile, Wayland blocks it), use PAM:

- Custom PAM module checks if authenticated USB is mounted
- If yes → authenticate user without password
- Modify `/etc/pam.d/gdm-password` to include USB PAM check

**Alternative (simpler, less secure): GDM auto-login**
- Temporarily enable GDM auto-login via `/etc/gdm/custom.conf`
- Trigger session restart
- Disable auto-login after login completes

**Recommended: PAM approach** — more secure, doesn't expose auto-login window.

**Key files:**
- `src/auth/pam_usbkey.py` — PAM module (or C for `pam_usbkey.so`)
- `src/auth/gdm_autologin.py` — GDM auto-login fallback
- `configs/pam-gdm-password.conf` — PAM config template

### 6. Workspace Config & Launcher

**Purpose:** Execute project setup commands after login.

**Config format (`configs/workstation-1.yaml`):**
```yaml
name: "Dev Workstation"
hostname: "your-workstation"

workspaces:
  - name: "Backend API"
    path: "/home/your-linux-username/projects/my-api"
    commands:
      - "git pull origin main"
      - "docker compose build"
      - "docker compose up -d"
    
  - name: "Frontend App"  
    path: "/home/your-linux-username/projects/my-frontend"
    commands:
      - "git pull origin main"
      - "npm install"
    open_in: "vscode"
    run: "npm run dev"
    terminal: true  # open in new terminal tab

secrets:
  sudo_password: "vault:sudo"     # reference to encrypted secret
  github_token: "vault:github"    # injected as env var
```

**Hostname mapping (`configs/hostnames.yaml`):**
```yaml
machines:
  your-workstation: workstation-1.yaml
  your-server: server-prod.yaml
  default: workstation-1.yaml  # fallback
```

**Key files:**
- `src/workspace/launcher.py` — reads config, executes commands sequentially
- `src/workspace/vscode.py` — opens VSCode with correct workspace
- `src/workspace/docker.py` — docker compose helpers
- `src/workspace/git.py` — git pull with auth token injection

### 7. Secret Management

**Purpose:** Encrypt/decrypt passwords stored on USB.

**Approach:**
- Secrets encrypted with age (modern, simple alternative to GPG)
- Age key derived from machine key + USB key (requires both)
- Secrets file: `secrets/vault.age`
- Decrypted in memory only, never written to disk

**Key files:**
- `src/secrets/vault.py` — encrypt/decrypt secrets
- `src/secrets/age_wrapper.py` — age CLI wrapper

### 8. Installer (`usbkey-install`)

**Purpose:** Install all host-side components on a new machine.

**What it installs:**
- Python package + dependencies
- udev rules
- PAM module
- systemd service (optional, for daemon mode)
- Required system packages: `cryptsetup`, `age`, `udisks2`

**Key files:**
- `install.sh` — system-level installer
- `pyproject.toml` — Python package config

---

## Project Structure

```
usbkey/
├── pyproject.toml
├── README.md
├── install.sh
├── configs/
│   ├── 99-usbkey.rules.template
│   ├── pam-gdm-password.conf
│   └── example-workspace.yaml
├── src/
│   ├── __init__.py
│   ├── cli.py                    # click CLI entry points
│   ├── provisioning/
│   │   ├── __init__.py
│   │   ├── usbkey_init.py        # format & provision USB
│   │   ├── usbkey_register.py    # register new machine
│   │   ├── luks_manager.py       # LUKS operations
│   │   └── partition.py          # disk partitioning
│   ├── daemon/
│   │   ├── __init__.py
│   │   ├── main.py               # usbkey-daemon entry
│   │   ├── pipeline.py           # insert/remove flow
│   │   ├── state.py              # runtime state
│   │   └── udev_rules.py         # udev rule generator
│   ├── auth/
│   │   ├── __init__.py
│   │   ├── pam_usbkey.py         # PAM integration
│   │   └── gdm_autologin.py      # GDM auto-login fallback
│   ├── workspace/
│   │   ├── __init__.py
│   │   ├── launcher.py           # workspace orchestrator
│   │   ├── vscode.py             # VSCode integration
│   │   ├── docker.py             # docker compose helper
│   │   └── git.py                # git operations
│   └── secrets/
│       ├── __init__.py
│       ├── vault.py              # secret store
│       └── age_wrapper.py        # age encryption
└── tests/
    ├── test_luks.py
    ├── test_pipeline.py
    ├── test_workspace.py
    └── test_vault.py
```

---

## Security Model

1. **USB encryption:** LUKS2 with machine-bound key slots. Each authorized machine has its own key slot derived from `HMAC-SHA256(master_salt, /etc/machine-id)`.

2. **No readable secrets:** Encrypted partition unreadable without machine-specific key. Secrets inside are double-encrypted with `age`.

3. **Machine binding:** Key derivation uses `/etc/machine-id` (unique per install). Plugging USB into unknown machine → LUKS decrypt fails → nothing exposed.

4. **USB remove = lock (not kill):** Removing USB locks screen but **preserves all running processes**. VSCode, docker containers, npm dev servers — all keep running. Re-inserting USB unlocks screen and resumes the existing session.

5. **Re-insert = unlock only:** Daemon tracks process state. On re-insert, it skips workspace commands if processes are still running. Only re-launches crashed/stopped workspaces.

5. **No plaintext on disk:** Secrets decrypted in memory only. Workspace commands receive secrets via environment variables (not CLI args, not files).

6. **PAM security:** USB PAM module runs as `sufficient` in GDM only — if USB auth fails, normal password prompt appears. No lockout risk. **No password is stored on the USB.** USB presence + LUKS decryption success = the auth credential.

7. **Sudo stays password-protected:** PAM module only modifies `/etc/pam.d/gdm-password` (login screen). Sudo PAM config untouched — sudo always requires typed password. Workspace commands should not require sudo (add user to `docker` group, etc.).

---

## Implementation Order

### Phase 1: Core Infrastructure
1. Project scaffolding (pyproject.toml, CLI structure)
2. LUKS manager — create, open, close, add key slot
3. Partition manager — create USB layout
4. `usbkey-init` — provision a new USB

### Phase 2: Machine Registration & Detection  
5. Key derivation from machine-id
6. `usbkey-register` — register machine with USB
7. udev rule generation and installation
8. `usbkey-daemon` — basic insert/remove detection

### Phase 3: Authentication
9. PAM module for USB-based login
10. GDM integration (auto-login fallback)
11. Screen lock on USB remove (**lock only — no process termination**)
12. Process tracker — record PIDs of launched workspace processes, check aliveness on re-insert

### Phase 4: Workspace Automation
12. Config parser (YAML workspace configs)
13. Workspace launcher — sequential command execution
14. VSCode integration
15. Git + Docker helpers

### Phase 5: Secrets
16. Age-based secret vault
17. Secret injection into workspace commands
18. `usbkey-secret` CLI for managing secrets

### Phase 6: Polish
19. Installer script
20. Error handling, logging, notifications
21. Tests

---

## Verification

- **Unit tests:** `pytest` for each module (LUKS mock, config parsing, vault)
- **Integration test:** VM-based test with actual USB passthrough (or loop device simulating USB)
- **Manual test sequence:**
  1. `usbkey-init /dev/sdX` → format USB
  2. `usbkey-register` → register this machine
  3. Add workspace config to USB
  4. Eject, re-insert → verify auto-decrypt, auto-login, workspace launch
  5. Plug into different machine → verify LUKS refuses to decrypt
  6. Remove USB → verify screen locks

---

## Tech Stack

- **Language:** Python 3.11+ (with `click` for CLI)
- **Encryption:** LUKS2 (via `cryptsetup`), `age` for secrets
- **Auth:** Custom PAM module (Python via `pam` bindings, or C `.so`)
- **Detection:** udev rules + systemd
- **Config:** YAML (via `pyyaml`)
- **Key derivation:** HMAC-SHA256 (via `hashlib`)
- **System deps:** `cryptsetup`, `udisks2`, `age`, `parted`



The simplest things that make it stop working are:
Remove or alter /etc/usbkey/machine.key
Change the laptop’s /etc/machine-id
Register the USB to another machine
Change the LUKS key slots or reformat the encrypted partition
Rename/remove /mnt/usbkey/configs/hostnames.yaml
Change the mapper name or mount path in the installed configuration
Yes, you can change the machine ID, but it is generally a bad idea on a running Linux installation. It can affect systemd services, databases, networking, licenses, caches, and other machine-specific state. If you change it, USBKey will likely stop unlocking the USB because the derived identity no longer matches.
To check the current ID:
cat /etc/machine-id
To intentionally invalidate USBKey without changing the system identity, the safer test is to back up the local key:
sudo cp -a /etc/usbkey/machine.key /etc/usbkey/machine.key.backup
sudo rm /etc/usbkey/machine.key
Restore it with:
sudo mv /etc/usbkey/machine.key.backup /etc/usbkey/machine.key
sudo chmod 600 /etc/usbkey/machine.key
Changing the machine ID alone may not be enough if the existing machine.key remains present, because the daemon currently uses the stored key rather than recalculating it at every boot.
