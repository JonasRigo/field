#!/data/data/com.termux/files/usr/bin/bash
set -euo pipefail
umask 077
guest=${FIELD_GUEST:-field-debian}
trap 'echo "Check proot-distro list and run proot-distro login $guest --bind $HOME/field:/work -- bash /work/app/scripts/bootstrap-debian.sh"' ERR
test "$(uname -m)" = aarch64
cd "$HOME/field/app"
df -h .
test "$(df -Pk . | awk 'END {print $4}')" -gt 524288
mkdir -p ../{knowledge,models,state}
command -v proot-distro || pkg install -y proot-distro
command -v llama-server || pkg install -y llama-cpp
llama-server --version
proot-distro login "$guest" --bind "$HOME/field:/work" -- bash /work/app/scripts/bootstrap-debian.sh "$@"
if [[ -e "$PREFIX/bin/field" ]] && ! cmp -s bin/field "$PREFIX/bin/field"; then
  echo "Existing field differs. Review before replacing."
  exit 1
fi
install -m 700 bin/field "$PREFIX/bin/field"
field doctor
