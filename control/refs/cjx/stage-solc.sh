#!/usr/bin/env bash
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" = true && "$(id -u)" -gt 0 && "$(uname -sm)" = "Linux x86_64" ]] || exit 1
: "${RUNNER_TEMP:?}"
dir="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
target="$RUNNER_TEMP/cjx-solc-0.8.10"
temp="$(mktemp "$RUNNER_TEMP/cjx.XXXXXX")"
trap 'rm -f -- "$temp"' EXIT
expected="c7effacf28b9d64495f81b75228fbf4266ac0ec87e8f1adc489ddd8a4dd06d89"
for key in mirror url; do
  url="$(python3 -I -B -c 'import json,sys; print(json.load(open(sys.argv[1]))[sys.argv[2]])' "$dir/solc-lock.json" "$key")"
  if curl --disable --proto '=https' --proto-redir '=https' --fail --show-error --silent --location \
      --retry 1 --connect-timeout 15 --max-time 90 --output "$temp" "$url"; then
    printf '%s  %s\n' "$expected" "$temp" | sha256sum -c -
    chmod 0755 "$temp"
    mv -- "$temp" "$target"
    exit 0
  fi
done
exit 1
