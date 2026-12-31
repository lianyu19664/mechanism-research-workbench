"""Trusted Lean environments. Only the frozen catalog can select a profile."""
import re
import subprocess
import tarfile
from pathlib import PurePosixPath

from common import C, ROOT, canon, h, load, metadata, require

LOCK = C/'toolchain/lean-packages.json'
MODULE = r'[A-Za-z][A-Za-z0-9_]*(?:\.[A-Za-z][A-Za-z0-9_]*)*'
RESERVED = {'Init', 'Std', 'Lean', 'Lake', 'Frozen', 'Solution', 'JudgeImports'}
PACKAGE_FIELDS = {'url', 'scope', 'rev', 'sha256', 'tree', 'configFile', 'requires'}


def closure(roots, packages):
    """Return only reachable pins. No lookup by URL, branch, or Lake registry."""
    selected = {}
    visiting = set()

    def visit(name):
        require(name in packages and name not in visiting, 'DEPENDENCY_GRAPH')
        if name in selected:
            return
        pin = packages[name]
        require(re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]*', name) and
                name not in RESERVED | {'judge'} and set(pin) == PACKAGE_FIELDS and
                re.fullmatch(r'https://github\.com/[A-Za-z0-9_-]+/[A-Za-z0-9_][A-Za-z0-9_.-]*', pin['url']) and
                re.fullmatch(r'[A-Za-z0-9_-]*', pin['scope']) and
                re.fullmatch('[0-9a-f]{40}', pin['rev']) and
                all(re.fullmatch('[0-9a-f]{64}', pin[key]) for key in ('sha256', 'tree')) and
                pin['configFile'] in ('lakefile.toml', 'lakefile.lean') and
                isinstance(pin['requires'], list) and len(set(pin['requires'])) == len(pin['requires']),
                'DEPENDENCY_PIN')
        visiting.add(name)
        for child in pin['requires']:
            visit(child)
        visiting.remove(name)
        selected[name] = pin

    for root in roots:
        visit(root)
    return selected


def module_list(names):
    """Validate an ordered, concrete list, never a glob or a Lake argument."""
    require(isinstance(names, list) and 1 <= len(names) <= 64 and
            all(isinstance(m, str) and len(m) <= 256 and re.fullmatch(MODULE, m)
                and m.split('.')[0] not in RESERVED for m in names) and
            len(names) == len(set(names)), 'UNLOCKED_IMPORT')
    return list(names)


def selected_imports(options, requested):
    if set(options) == {'roots', 'imports'}:
        require(requested is None, 'UNLOCKED_IMPORT')
        return module_list(options['imports'])
    require(set(options) == {'roots', 'prefixes'}, 'DEPENDENCY_PROFILE')
    prefixes = module_list(options['prefixes'])
    require(all(p.startswith(('Mathlib.', 'Batteries.')) for p in prefixes), 'DEPENDENCY_PROFILE')
    imports = module_list(requested)
    # A complete dot-separated component must match. DataX is not under Data.
    require(all(any(m == p or m.startswith(p + '.') for p in prefixes) for m in imports),
            'UNLOCKED_IMPORT')
    return imports


def environment(profile, lean_imports=None):
    """Canonical Lean inputs shared by the catalog and the build."""
    policy = load(C/'policy.json')
    version = (ROOT/'lean-toolchain').read_text().strip()
    require(version == policy['toolchain'], 'LEAN_TOOLCHAIN')
    roots, imports, packages = [], [], {}
    if profile is None:
        require(lean_imports is None, 'UNLOCKED_IMPORT')
    else:
        registry = load(LOCK)
        require(set(registry) == {'toolchain', 'profiles', 'packages'} and
                registry['toolchain'] == version and isinstance(profile, str) and
                profile in registry['profiles'], 'DEPENDENCY_PROFILE')
        options = registry['profiles'][profile]
        imports = selected_imports(options, lean_imports)
        roots = options['roots']
        require(isinstance(roots, list) and roots and all(isinstance(r, str) for r in roots)
                and len(roots) == len(set(roots)), 'DEPENDENCY_PROFILE')
        packages = closure(roots, registry['packages'])
        require(all(m.split('.')[0].lower() in packages for m in imports), 'DEPENDENCY_PROFILE')

    lakefile = (C/'toolchain/lakefile.toml').read_text()
    entries = []
    if packages:
        requires = 'fixedToolchain = true\n'
        for name in roots:
            requires += (f'\n[[require]]\nname = "{name}"\nscope = "{packages[name]["scope"]}"\n'
                         f'git = "{packages[name]["url"]}"\nrev = "{packages[name]["rev"]}"\n')
        header, marker, libraries = lakefile.partition('\n[[lean_lib]]')
        require(marker, 'DEPENDENCY_PROFILE')
        lakefile = header + requires + marker + libraries
        lakefile += '\n[[lean_lib]]\nname = "JudgeImports"\n'
        for name, pin in sorted(packages.items()):
            entries.append(dict(name=name, scope=pin['scope'], configFile=pin['configFile'],
                                manifestFile='lake-manifest.json', inherited=name not in roots,
                                type='git', url=pin['url'], rev=pin['rev'], inputRev=pin['rev'],
                                subDir=None))
    manifest = dict(version='1.3.0', name='judge', lakeDir='.lake', packagesDir='.lake/packages',
                    fixedToolchain=bool(packages), packages=entries)
    return dict(toolchain=version, linux_sha256=policy['linux_sha256'], profile=profile,
                roots=roots, imports=imports, packages=packages, lakefile=lakefile, manifest=manifest)


def model_imports(model, env):
    # Frozen models use a plain, contiguous import header. The candidate cannot extend it.
    allowed = {'Init', *env['imports']}
    header = re.match(r'(?:import '+MODULE+r'\n)+', model)
    require(header and all(line[7:] in allowed for line in header.group().splitlines()) and
            not re.search(r'\b(?:import|prelude|module)\b', model[header.end():]), 'UNLOCKED_IMPORT')


def for_job(job):
    claim = metadata(job['id'])
    path = C/'spec'/(claim['id']+'.json')
    spec = load(path)
    model = job['parts']['Model.lean']
    require(h(path.read_bytes()) == claim['spec_digest'] and
            h(model.encode()) == spec['model_digest'], 'MODEL_HASH')
    env = environment(spec.get('lean_profile'), spec.get('lean_imports'))
    digest = h(env) if env['packages'] else None
    require(digest == spec.get('lean_lock') == claim.get('lean_lock'), 'DEPENDENCY_LOCK')
    model_imports(model, env)
    return env


def project_files(env):
    files = {'lakefile.toml': env['lakefile'], 'lean-toolchain': (ROOT/'lean-toolchain').read_text(),
             'lake-manifest.json': canon(env['manifest']).decode()}
    if env['packages']:
        files['lean-lock.json'] = canon(env).decode()
        files['JudgeImports.lean'] = 'import Frozen\n' + ''.join('import '+m+'\n' for m in env['imports'])
    return files


def unpack(name, pin, cache, dest):
    """Cache source archives, never the candidate project or its compiled modules."""
    archive = cache/(pin['sha256']+'.tar.gz')
    if not archive.exists():
        cache.mkdir(parents=True, exist_ok=True)
        repo = pin['url'].removeprefix('https://github.com/')
        url = 'https://codeload.github.com/'+repo+'/tar.gz/'+pin['rev']
        subprocess.run(['curl', '-q', '-fsS', '--proto', '=https', '--connect-timeout', '15',
                        '--max-time', '90', '--retry', '1', '-o', str(archive), url],
                       env={'PATH': '/usr/bin:/bin'}, check=True, timeout=190)
    require(h(archive.read_bytes()) == pin['sha256'], 'DEPENDENCY_ARCHIVE')
    tree = {}
    with tarfile.open(archive, 'r:gz') as tar:
        for item in tar:
            path = PurePosixPath(item.name)
            require(not path.is_absolute() and '..' not in path.parts and
                    not {'.lake', '.git'}.intersection(path.parts), 'DEPENDENCY_PATH')
            if item.isdir() or (item.issym() and name == 'batteries' and
                                path.parts[1:] == ('docs', 'README.md') and item.linkname == '../README.md'):
                continue
            rel = PurePosixPath(*path.parts[1:])
            require(item.isfile() and rel.parts and rel.parts[0].split('.')[0] not in RESERVED,
                    'DEPENDENCY_PATH')
            target = dest/rel
            target.parent.mkdir(parents=True, exist_ok=True)
            with tar.extractfile(item) as src, target.open('xb') as out:
                raw = src.read()
                tree[str(rel)] = h(raw)
                out.write(raw)
    require(h(tree) == pin['tree'], 'DEPENDENCY_TREE')


def materialize(env, cache, project):
    if not env['packages']:
        return
    # Mathlib's cache checks the pinned Git URLs and revisions in lake-manifest.json.
    # Lake's local overrides use those same sources without cloning their Git histories.
    overrides = []
    for name, pin in env['packages'].items():
        path = '.lake/packages/'+name
        dest = project/path
        unpack(name, pin, cache, dest)
        require((dest/'lean-toolchain').read_text().strip() == env['toolchain'], 'LEAN_TOOLCHAIN')
        upstream = load(dest/'lake-manifest.json')
        expected = closure(pin['requires'], env['packages'])
        require(upstream['name'] == name and {p['name'] for p in upstream['packages']} == expected.keys(),
                'DEPENDENCY_GRAPH')
        for child in upstream['packages']:
            require(child['type'] == 'git' and child.get('subDir') is None and
                    all(child[k] == expected[child['name']][k] for k in ('url', 'rev', 'configFile')),
                    'DEPENDENCY_PIN')
        overrides.append(dict(name=name, scope=pin['scope'], configFile=pin['configFile'],
                              manifestFile='lake-manifest.json', inherited=name not in env['roots'],
                              type='path', dir=path, copy=False))
    # Reject typos before requesting a cache or starting compilation, even if
    # a file with the same name happens to exist in a local search path.
    for module in env['imports']:
        package = module.split('.')[0].lower()
        path = project/'.lake/packages'/package/(module.replace('.', '/')+'.lean')
        require(path.is_file(), 'MISSING_PINNED_MODULE')
    (project/'.lake/package-overrides.json').write_bytes(canon({'version':'1.3.0','packages':overrides}))
