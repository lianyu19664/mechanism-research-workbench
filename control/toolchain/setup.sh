#!/usr/bin/env bash
set -euo pipefail
test "$(cat lean-toolchain)" = 'leanprover/lean4:v4.37.0'
file="$RUNNER_TEMP/lean-cache/lean-4.37.0-linux.tar.zst"
prefix="$RUNNER_TEMP/fmw-lean"
mkdir -p "$(dirname "$file")" "$prefix"
if [[ ! -f "$file" ]]; then
  curl -fsSL --proto '=https' --proto-redir '=https' --connect-timeout 20 --max-time 350 --retry 2 \
    -o "$file.tmp" https://github.com/leanprover/lean4/releases/download/v4.37.0/lean-4.37.0-linux.tar.zst
  mv "$file.tmp" "$file"
fi
hash=$(python3 -c "import json; print(json.load(open('control/policy.json'))['linux_sha256'])")
printf '%s  %s\n' "$hash" "$file" | sha256sum -c -
tar -I zstd -xf "$file" -C "$prefix" --strip-components=1 --no-same-owner
"$prefix/bin/lean" --version
echo "$prefix/bin" >> "$GITHUB_PATH"
