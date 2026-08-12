#!/bin/bash
set -u

# Try every removable LUKS partition. cryptsetup will reject devices that were
# not provisioned with this machine's key.
while read -r path type fstype removable _rest; do
    if [ "$type" = "part" ] && [ "$fstype" = "crypto_LUKS" ] && [ "$removable" = "1" ]; then
        /opt/usbkey/bin/run-daemon.sh --action insert --device "$path" && exit 0
    fi
done < <(/usr/bin/lsblk -rpno PATH,TYPE,FSTYPE,RM)

exit 0
