import os

def generate_udev_rules():
    """Generate udev rules based on stored uuid and serial."""
    uuid_path = "/etc/usbkey/usb-uuid"
    serial_path = "/etc/usbkey/usb-serial"

    if not os.path.exists(uuid_path):
        raise FileNotFoundError("usb-uuid not found. Run usbkey-init or usbkey-register first.")

    with open(uuid_path, "r") as f:
        uuid = f.read().strip()

    # Rule matching the LUKS partition UUID
    rule = (
        f'ACTION=="add", SUBSYSTEM=="block", ENV{{ID_FS_UUID}}=="{uuid}", '
        f'RUN+="/usr/bin/usbkey-daemon --action=insert --device=/dev/%k"\n'
        f'ACTION=="remove", SUBSYSTEM=="block", ENV{{ID_FS_UUID}}=="{uuid}", '
        f'RUN+="/usr/bin/usbkey-daemon --action=remove"\n'
    )

    rules_path = "/etc/udev/rules.d/99-usbkey.rules"
    with open(rules_path, "w") as f:
        f.write(rule)

    print(f"udev rules written to {rules_path}")
