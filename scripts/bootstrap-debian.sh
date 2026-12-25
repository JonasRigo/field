#!/bin/bash
set -euo pipefail
umask 077
cd /work/app
test -f pyproject.toml && test -f src/field/cli.py || { echo "Expected the Field checkout in /work/app" >&2; exit 1; }
mkdir -p /work/{knowledge,models,state}
packages=(python3 python3-venv python3-libzim python3-bs4 python3-pydantic python3-setuptools python3-wheel ca-certificates curl)
if [[ ${1:-} == --dev ]]; then packages+=(python3-pytest); fi
for pkg in "${packages[@]}"; do
  if ! dpkg-query -W -f='${Status}' "$pkg" 2>/dev/null | grep -q 'install ok installed'; then
    apt-get update
    apt-get install -y --no-install-recommends "${packages[@]}"
    break
  fi
done
v=/opt/field-venv
test -x "$v/bin/python" || python3 -m venv --system-site-packages "$v"
"$v/bin/python" -c 'import pydantic,bs4,sqlite3,libzim.reader,libzim.search; assert pydantic.VERSION.startswith("2."); sqlite3.connect(":memory:").execute("CREATE VIRTUAL TABLE t USING fts5(body)")'
if ! "$v/bin/python" -c 'from importlib.metadata import version; assert [version(x) for x in ("pydantic-ai-slim","pydantic-monty","prompt-toolkit")]==["1.107.12","1.7.0","3.0.53"]' 2>/dev/null; then
  "$v/bin/python" -m pip install --only-binary=:all: pydantic-ai-slim==1.107.12 pydantic-monty==1.7.0 prompt-toolkit==3.0.53
fi
if ! "$v/bin/python" -c 'from importlib.metadata import version;assert version("field")=="1.1.0";import field;assert field.__file__=="/work/app/src/field/__init__.py"' 2>/dev/null; then
  "$v/bin/python" -m pip install --no-index --no-deps --no-build-isolation -e .
fi
dpkg-query -W "${packages[@]}" libzim9 > /work/state/versions.txt
"$v/bin/python" -m pip freeze --local >> /work/state/versions.txt
"$v/bin/python" -m field doctor
