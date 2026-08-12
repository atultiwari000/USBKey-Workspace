# Workspace configuration

The encrypted USB is a small, host-aware workspace launcher. The daemon reads
`hostnames.yaml`, selects the file for the current hostname, then processes
each item under `workspaces`.

## Open a project in VS Code

```yaml
workspaces:
  - name: my-project
    path: /home/your-linux-username/projects/my-project
    open_in: vscode
```

`path` is the folder opened by VS Code. Use an absolute path so the same file
has predictable behavior when it is launched by systemd or udev.

## Run setup commands

Commands run in order as the logged-in desktop user, with `path` as the
working directory:

```yaml
commands:
  - python3 -m venv .venv
  - .venv/bin/pip install -r requirements.txt
```

Each command is a separate non-interactive shell. For shell state that must
persist, use one script instead:

```yaml
script: setup.sh
```

The script is read from the encrypted USB's `scripts/` directory. This is the
equivalent of keeping a reusable alias or shell function in one place, while
making the full behavior visible and repeatable.

## Environment variables

Put non-secret values under `env`:

```yaml
env:
  APP_ENV: development
  API_PORT: "8000"
```

Secrets should use the project's encrypted vault support rather than being
written directly into YAML.

## Selecting different behavior per machine

Add a hostname mapping:

```yaml
machines:
  laptop: laptop.yaml
  desktop: desktop.yaml
  default: workstation.yaml
```

The daemon automatically chooses the matching file after the USB is unlocked.
