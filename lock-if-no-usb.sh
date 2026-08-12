#!/bin/bash
# After boot with SDDM autologin, wait briefly for the USB to mount.
# If the USB never mounts, lock the session so the desktop is not exposed.
# Unlock path: insert USB (unlock_all_sessions) OR type the user password.

set -u

GRACE="${USBKEY_GRACE:-15}"
SESSION_WAIT="${USBKEY_SESSION_WAIT:-45}"
USBKEY_USER="${USBKEY_USER:-}"

for i in $(seq 1 $GRACE); do
    if [ -f /run/sddm/usbkey-present ] && mountpoint -q /mnt/usbkey; then
        echo "USB key present at boot; leaving session unlocked"
        exit 0
    fi
    sleep 1
done

for i in $(seq 1 $SESSION_WAIT); do
    if [ -f /run/sddm/usbkey-present ] && mountpoint -q /mnt/usbkey; then
        echo "USB key appeared before lock; leaving session unlocked"
        exit 0
    fi

    if [ -z "$USBKEY_USER" ] || loginctl list-sessions --no-legend | awk -v user="$USBKEY_USER" '$3 == user { found = 1 } END { exit !found }'; then
        echo "USB key absent at boot; locking sessions"
        loginctl lock-sessions
        exit 0
    fi

    sleep 1
done

echo "USB key absent and no matching session was detected; locking all sessions"
loginctl lock-sessions
exit 0
