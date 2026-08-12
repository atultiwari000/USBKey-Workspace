#!/usr/bin/env bash
set -euo pipefail

# Put project-specific setup here. It runs as the desktop user in the
# workspace directory selected by the YAML file.
echo "Preparing ${USBKEY_WORKSPACE:-workspace}"
