#!/usr/bin/env bash
set -euo pipefail
test "$GITHUB_ACTIONS" = true
test "$(id -u)" -gt 0
test "$(cat lean-toolchain)" = 'leanprover/lean4:v4.37.0'
dir="$RUNNER_TEMP/lean-cache"
mkdir -p "$dir"
file="$dir/lean-4.37.0-linux.tar.zst"
if [[ ! -e "$file" ]]; then
  curl -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 20 --max-time 350 --retry 1 \
      -o "$file.tmp" https://github.com/leanprover/lean4/releases/download/v4.37.0/lean-4.37.0-linux.tar.zst
  mv "$file.tmp" "$file"
fi
hash=$(python3 -c "import json; print(json.load(open('control/policy.json'))['linux_sha256'])")
printf '%s  %s\n' "$hash" "$file" | sha256sum -c -
if ! command -v bwrap >/dev/null; then
  sudo apt-get -qq update
  sudo apt-get -qq install -y --no-install-recommends bubblewrap
fi
bwrap --ro-bind / / --unshare-all --die-with-parent -- /bin/true
sudo install -d -m 0755 -o "$(id -u)" -g "$(id -g)" /opt/fmw-lean
tar -I zstd -xf "$file" -C /opt/fmw-lean --strip-components=1 --no-same-owner
/opt/fmw-lean/bin/lean --version | grep '4.37.0'
for checker in lake leanexport leanchecker leanchecker-paranoid lean4lean nanoda_bin con-leche con-ron; do
  test -x "/opt/fmw-lean/bin/$checker"
done
echo '/opt/fmw-lean/bin' >> "$GITHUB_PATH"
