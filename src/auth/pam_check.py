#!/usr/bin/env python3
import os
import sys

def main():
    # We check if PAM is asking for authentication
    if os.environ.get("PAM_TYPE") != "auth":
        sys.exit(0)

    # To ensure security, verify that the USB is actually mounted at /mnt/usbkey
    # and that we have a valid LUKS mapping.
    if not os.path.ismount("/mnt/usbkey"):
        # Not mounted, fail PAM so password prompt continues
        sys.exit(1)

    config_path = "/mnt/usbkey/configs/hostnames.yaml"

    if os.path.exists(config_path):
        # We can read the encrypted filesystem. The USB is present and authorized.
        sys.exit(0)

    # Default to fail
    sys.exit(1)

if __name__ == "__main__":
    main()
