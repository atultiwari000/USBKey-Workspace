#!/bin/bash
set -e

# Target directories
INSTALL_DIR="/opt/usbkey"
VENV_DIR="$INSTALL_DIR/venv"
SYS_BIN_DIR="/usr/bin"
PAM_SCRIPT_DIR="$INSTALL_DIR/bin"
APP_BIN_DIR="$INSTALL_DIR/bin"
USBKEY_USER="${USBKEY_USER:-${SUDO_USER:-}}"
USBKEY_SESSION="${USBKEY_SESSION:-plasma}"

if [ -f .env ]; then
  set -a
  # shellcheck disable=SC1091
  source .env
  set +a
fi

USBKEY_USER="${USBKEY_USER:-${SUDO_USER:-}}"
USBKEY_SESSION="${USBKEY_SESSION:-plasma}"
USBKEY_GRACE="${USBKEY_GRACE:-15}"
USBKEY_SESSION_WAIT="${USBKEY_SESSION_WAIT:-45}"

if [ -z "$USBKEY_USER" ]; then
  echo "Error: set USBKEY_USER in .env or run through sudo from the target user." >&2
  exit 1
fi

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
mkdir -p /etc/usbkey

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
chmod 600 /etc/usbkey/machine.key 2>/dev/null || true

echo "Installing daemon scripts..."
cp run-daemon.sh "$APP_BIN_DIR/run-daemon.sh"
cp scan-usbkey.sh "$APP_BIN_DIR/scan-usbkey.sh"
cp lock-if-no-usb.sh "$APP_BIN_DIR/lock-if-no-usb.sh"
chmod +x "$APP_BIN_DIR/run-daemon.sh" "$APP_BIN_DIR/scan-usbkey.sh" "$APP_BIN_DIR/lock-if-no-usb.sh"

echo "Writing usbkey system config..."
cat > /etc/usbkey/usbkey.conf <<EOF
USBKEY_USER=$USBKEY_USER
USBKEY_SESSION=$USBKEY_SESSION
USBKEY_GRACE=$USBKEY_GRACE
USBKEY_SESSION_WAIT=$USBKEY_SESSION_WAIT
EOF
chmod 700 /etc/usbkey

inject_pam_helper() {
    local pam_conf="$1"
    local control="${2:-sufficient}"
    local pam_line="auth        $control    pam_exec.so quiet /opt/usbkey/bin/pam_check.py"

    if [ ! -f "$pam_conf" ]; then
        echo "Warning: $pam_conf not found. Skipping."
        return
    fi

    echo "Ensuring USB key PAM helper is first in the auth stack of $pam_conf..."
    if [ ! -f "${pam_conf}.usbkey.bak" ]; then
        cp "$pam_conf" "${pam_conf}.usbkey.bak"
    fi
    local tmp
    tmp="$(mktemp)"
    awk -v line="$pam_line" '
        BEGIN { inserted = 0 }
        $0 ~ /\/opt\/usbkey\/bin\/pam_check\.py/ { next }
        !inserted && $1 == "auth" {
            print line
            print
            inserted = 1
            next
        }
        { print }
        END {
            if (!inserted) {
                print line
            }
        }
    ' "$pam_conf" > "$tmp"
    mv "$tmp" "$pam_conf"
}

echo "Configuring PAM for display managers..."
inject_pam_helper /etc/pam.d/sddm
inject_pam_helper /etc/pam.d/sddm-autologin required
inject_pam_helper /etc/pam.d/gdm-password

if systemctl list-unit-files sddm.service --no-legend | grep -q '^sddm\.service'; then
    echo "Configuring SDDM autologin for $USBKEY_USER..."
    mkdir -p /etc/sddm.conf.d
    cat > /etc/sddm.conf.d/10-usbkey-autologin.conf <<EOF
[Autologin]
User=$USBKEY_USER
Session=$USBKEY_SESSION
Relogin=false
EOF

    # Keep a legacy /etc/sddm.conf autologin block from overriding the drop-in.
    if [ -f /etc/sddm.conf ] && grep -q '^\[Autologin\]' /etc/sddm.conf \
        && grep -q "^User=$USBKEY_USER$" /etc/sddm.conf; then
        sed -i "s/^Session=.*/Session=$USBKEY_SESSION/" /etc/sddm.conf
    fi
fi

echo "Installing systemd services and udev rules..."
cp usbkey-daemon.service /etc/systemd/system/usbkey-daemon.service
cp usb-auto-lock.service /etc/systemd/system/usb-auto-lock.service
cp usbkey-insert@.service /etc/systemd/system/usbkey-insert@.service
cp usbkey-workspace.service /etc/systemd/system/usbkey-workspace.service
cp 99-usbkey.rules /etc/udev/rules.d/99-usbkey.rules

systemctl daemon-reload
systemctl enable usbkey-daemon.service
systemctl enable usb-auto-lock.service
systemctl enable usbkey-workspace.service
udevadm control --reload-rules
udevadm trigger --subsystem-match=block --action=add || true

echo "Installation complete!"
echo "To initialize your USB drive, run: sudo usbkey-init /dev/sdX"
echo "To register another machine with the initialized USB, run: sudo usbkey-register /dev/sdX"
