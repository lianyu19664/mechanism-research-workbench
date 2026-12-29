#!/usr/bin/env bash
set -euo pipefail
[[ "${GITHUB_ACTIONS:-}" = true && "$(id -u)" -gt 0 ]] || { echo 'Remote runner required' >&2; exit 1; }
: "${RUNNER_TEMP:?}" "${GITHUB_PATH:?}"
here="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
# When the source files are stored alongside this lock, install.sh verifies those
# copies. The controller normally stores them in control/refs and passes that path.
source_root="${1:-$here}"
python310="${PYTHON310:-python3.10}"
work="$(mktemp -d "$RUNNER_TEMP/yrd.XXXXXXXX")"
mkdir -p "$work/wheels" "$work/bin"
"$python310" -I -B - "$here" "$source_root" "$work/wheels" <<'PY'
import hashlib
import json
import os
import platform
import subprocess
import sys
from pathlib import Path
from urllib.parse import urlsplit

def require(condition, item):
    if not condition:
        raise SystemExit(f"YRD lock failed for {item}")

require(sys.implementation.name == "cpython" and sys.version_info[:2] == (3, 10), "CPython 3.10")
require(sys.platform == "linux" and platform.machine() == "x86_64", "Linux x86_64")
require(tuple(map(int, os.confstr("CS_GNU_LIBC_VERSION").split()[1].split("."))) >= (2, 17), "glibc")
root, refs, wheels = map(Path, sys.argv[1:])
lock = json.loads((root / "lock.json").read_bytes())
for src in lock["upstream"]:
    p = refs / src["filename"]
    require(p.is_file() and not p.is_symlink(), p)
    b = p.read_bytes()
    require(len(b) == src["bytes"] and hashlib.sha256(b).hexdigest() == src["sha256"], p)
for group, name in [("bootstrap", "bootstrap.txt"), ("runtime", "requirements.txt")]:
    expected = "".join(f"{a['name']}=={a['version']} --hash=sha256:{a['wheel_sha256']}\n" for a in lock[group])
    require((root / name).read_bytes() == expected.encode("ascii"), name)
    for a in lock[group]:
        url = urlsplit(a["wheel_url"])
        dest = wheels / Path(url.path).name
        require(url.scheme == "https" and url.netloc == "files.pythonhosted.org" and
                dest.suffix == ".whl" and not dest.exists(), a["name"])
        subprocess.run(["curl", "--disable", "--fail", "--silent", "--show-error",
                        "--proto", "=https", "--connect-timeout", "15", "--max-time", "90",
                        "--retry", "2", "--output", str(dest), a["wheel_url"]], check=True)
        require(hashlib.sha256(dest.read_bytes()).hexdigest() == a["wheel_sha256"], dest.name)
PY

# Bootstrap straight from the verified wheel. No seed packages or index resolution.
"$python310" -I -B -m venv --without-pip "$work/venv"
py="$work/venv/bin/python"
args=(--no-index --find-links="$work/wheels" --only-binary=:all: --no-deps
      --no-cache-dir --disable-pip-version-check --require-hashes)
PYTHONPATH="$work/wheels/pip-25.3-py3-none-any.whl" "$py" -s -B -m pip --isolated install "${args[@]}" -r "$here/bootstrap.txt"
"$py" -I -B -m pip --isolated install "${args[@]}" -r "$here/requirements.txt"
"$py" -I -B -m pip --isolated check
# Expose only the CLI to the outer controller process, including env -i jobs.
printf '#!/usr/bin/env bash\nset -eu\nexport PYTHONHASHSEED=0 PYTHONNOUSERSITE=1\nunset PYTHONPATH PYTHONHOME\nexec %q "$@"\n' "$work/venv/bin/vyper" > "$work/bin/vyper"
chmod 0755 "$work/bin/vyper"
printf '%s\n' "$work/bin" >> "$GITHUB_PATH"
