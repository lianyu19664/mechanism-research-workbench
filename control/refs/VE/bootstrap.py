"""DIFF only. Each Vyper version sees one isolated wheel tree on a locked interpreter."""
import hashlib
import json
import os
from pathlib import Path
import platform
import subprocess
import zipfile

ROOT = Path(__file__).resolve().parent


def require(ok, why):
    if not ok:
        raise ValueError('VE_ENV_' + why)


def fetch(spec, path):
    subprocess.run(['curl', '--fail', '--silent', '--show-error', '--location', '--proto', '=https',
                    '--proto-redir', '=https', '--retry', '2', '--max-time', '90',
                    '--output', str(path), spec['url']], check=True, timeout=300)
    actual = hashlib.sha256(path.read_bytes()).hexdigest()
    require(actual == spec['sha256'], 'ARTIFACT_DIGEST')
    return actual


def main():
    require(os.environ.get('GITHUB_ACTIONS') == 'true' and platform.system() == 'Linux'
            and platform.machine() == 'x86_64', 'REMOTE_LINUX_X64')
    lock = json.loads((ROOT / 'environment.json').read_bytes())
    dest = Path(os.environ['RUNNER_TEMP']) / 've-build'
    require(dest.is_absolute(), 'TEMP')
    dest.mkdir(mode=0o700)
    archive = dest / 'runtime.tar.gz'
    record = {'python': fetch(lock['python'], archive), 'wheels': {}}
    subprocess.run(['tar', '-xzf', str(archive), '-C', str(dest), '--no-same-owner'], check=True)
    runtime = dest / 'python/bin/python3.8'
    require(runtime.is_file(), 'RUNTIME')
    wheels = {}
    for key in ('vyper024', 'vyper0212'):
        packages = dest / key
        packages.mkdir()
        versions = {}
        for row in (ROOT / (key+'.txt')).read_text().splitlines():
            pkg, sha = row.split(' --hash=sha256:')
            name, version = pkg.split('==')
            spec = lock['wheels'][pkg]
            require(sha == spec['sha256'] and name not in versions and
                    spec['url'].startswith('https://files.pythonhosted.org/packages/'), 'MANIFEST')
            versions[name] = version
            if pkg not in wheels:
                wheels[pkg] = dest / spec['url'].split('/')[-1]
                record['wheels'][pkg] = fetch(spec, wheels[pkg])
            with zipfile.ZipFile(wheels[pkg]) as archive:
                archive.extractall(packages)
        # All wheels are importable at their root. Disable inherited packages and
        # inspect the distributions visible to the exact interpreter used by DIFF.
        probe = """import sys,json,importlib.metadata as md
sys.path[0] = sys.argv[1]
print(json.dumps([sys.version.split()[0],
    {d.metadata['Name'].lower().replace('_','-'):d.version for d in md.distributions(path=[sys.argv[1]])}]))"""
        found = subprocess.check_output([runtime, '-B', '-sS', '-c', probe, packages],
                                        env={'LC_ALL': 'C.UTF-8', 'PYTHONHASHSEED': '0'}, timeout=30)
        require(json.loads(found) == [lock['python']['version'], versions], 'DISTRIBUTIONS')
    require(set(wheels) == set(lock['wheels']), 'CLOSURE')
    (dest / 'artifacts.json').write_text(json.dumps(record, sort_keys=True))


if __name__ == '__main__':
    main()
