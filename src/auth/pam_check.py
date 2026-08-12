#!/usr/bin/env python3
import os
import sys

PRESENCE_FILE = os.environ.get("USBKEY_PRESENCE_FILE", "/run/sddm/usbkey-present")


def has_verified_usb() -> bool:
    """Read the root-owned marker created after decrypt and mount succeed."""
    return os.path.isfile(PRESENCE_FILE)


def main():
    # Only answer PAM auth checks. Other PAM phases should continue normally.
    if os.environ.get("PAM_TYPE") != "auth":
        sys.exit(0)

    # PAM runs inside SDDM's SELinux domain. It cannot reliably inspect the
    # device node or the encrypted filesystem, so trust the daemon's marker.
    if has_verified_usb():
        sys.exit(0)

    sys.exit(1)

if __name__ == "__main__":
    main()
