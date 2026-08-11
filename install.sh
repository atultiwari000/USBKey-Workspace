#!/bin/bash
set -e

# Target directories
INSTALL_DIR="/opt/usbkey"
VENV_DIR="$INSTALL_DIR/venv"
SYS_BIN_DIR="/usr/bin"
PAM_SCRIPT_DIR="$INSTALL_DIR/bin"

if [ "$EUID" -ne 0 ]; then
  echo "Error: Please run as root." >&2
  exit 1
fi

echo "Installing system dependencies..."
# Update/install required system dependencies on Fedora
dnf install -y parted cryptsetup age udisks2 python3 python3-pip python3-virtualenv

echo "Creating installation directory: $INSTALL_DIR..."
mkdir -p "$INSTALL_DIR"
mkdir -p "$PAM_SCRIPT_DIR"

echo "Setting up Python virtual environment..."
python3 -m venv "$VENV_DIR"
"$VENV_DIR/bin/pip" install --upgrade pip
"$VENV_DIR/bin/pip" install .

echo "Creating symlinks in $SYS_BIN_DIR..."
ln -sf "$VENV_DIR/bin/usbkey-init" "$SYS_BIN_DIR/usbkey-init"
ln -sf "$VENV_DIR/bin/usbkey-register" "$SYS_BIN_DIR/usbkey-register"
ln -sf "$VENV_DIR/bin/usbkey-daemon" "$SYS_BIN_DIR/usbkey-daemon"

echo "Installing PAM helper..."
cp src/auth/pam_check.py "$PAM_SCRIPT_DIR/pam_check.py"
chmod +x "$PAM_SCRIPT_DIR/pam_check.py"

# Configure pam rules
PAM_CONF="/etc/pam.d/gdm-password"
if [ -f "$PAM_CONF" ]; then
    if ! grep -q "pam_check.py" "$PAM_CONF"; then
        echo "Injecting Custom PAM configuration to $PAM_CONF..."
        # Backup original
        cp "$PAM_CONF" "${PAM_CONF}.bak"
        # Inject pam_exec just after auth substack or at top of auth
        sed -i 's/^auth[[:space:]]\+substack[[:space:]]\+password-auth/auth        sufficient    pam_exec.so expose_authtok quiet \/opt\/usbkey\/bin\/pam_check.py\nauth        substack      password-auth/' "$PAM_CONF"
    fi
else
    echo "Warning: $PAM_CONF not found. Skipping GDM auto-login setup."
fi

# Create vault files dir config
mkdir -p /etc/usbkey
chmod 700 /etc/usbkey

echo "Installation complete!"
echo "To initialize your USB drive, run: sudo usbkey-init /dev/sdX"
echo "To register another machine with the initialized USB, run: sudo usbkey-register /dev/sdX"
