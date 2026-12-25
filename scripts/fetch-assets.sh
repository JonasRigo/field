#!/bin/bash
set -euo pipefail
umask 077
case ${1:-} in zim|model) ;; *) echo 'Explicit online setup: fetch-assets.sh zim|model'; exit 2;; esac
cd /work/app
exec /opt/field-venv/bin/python -c 'from field.assets import fetch; from field.config import connect; from field.server import locked,state; import sys
with locked(state/"download.lock"):
    fetch(connect(),sys.argv[1])' "$1"
