#!/bin/bash
set -u

exec >> /var/log/usbkey-daemon.log 2>&1

echo "==========================================="
echo "[$(date)] udev event triggered"
echo "Args: $@"
echo "User: $(whoami)"
echo "Path: $PATH"
echo "Current Dir: $(pwd)"

/usr/bin/usbkey-daemon "$@"
rc=$?
echo "Exit Code: $rc"
echo "==========================================="
exit "$rc"
