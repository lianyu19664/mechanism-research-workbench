"""Check the exact SR source graph or reconstruct its upstream files from pinned npm archives.

Only the standalone --archives mode reads local source tarballs. No package install,
network request, compiler, EVM or projection is used here.
"""
import argparse
import base64
import hashlib
import json
from pathlib import Path
import posixpath
import re
import tarfile

HERE = Path(__file__).resolve().parent
SOURCE_IDS = [f'SR{i:02d}' for i in range(1,12)]


def check(value, code):
    if not value:
        raise ValueError(code)


def _hash(blob):
    return hashlib.sha256(blob).hexdigest()


def _data(name):
    return json.loads((HERE/name).read_bytes())


def _frozen(item):
    path = (HERE/item['path']).resolve()
    check(path.is_relative_to(HERE), 'SR_PATH')
    content = path.read_bytes()
    check(len(content) == item['bytes'] and _hash(content) == item['sha256'], 'SR_BODY')
    return content


def _edges(unit, text):
    imports = []
    for i, line in enumerate(text.splitlines(),1):
        if not line.lstrip().startswith('import '):
            continue
        found = re.fullmatch(r'\s*import\s+"([^"]+)";\s*', line)
        check(found is not None, 'SR_IMPORT_SYNTAX')
        spec = found.group(1)
        resolved = (posixpath.normpath(posixpath.join(posixpath.dirname(unit),spec))
                    if spec.startswith('.') else spec)
        imports.append({'line':i,'specifier':spec,'unit':resolved})
    return imports


def verify_sources(catalog, anchors, raw=None):
    lock = _data('sr-imports.json')
    check(anchors == SOURCE_IDS and lock['claim'] == 'SR-SAFE'
          and lock['family'] == 'SR' and lock['version'] == '0.5.16'
          and lock['solc'] == 'solc0516' and lock['entry'] == 'Fixture.sol', 'SR_LOCK')
    expected = {}
    visited = set()
    todo = [lock['entry']]
    while todo:
        unit = todo.pop()
        if unit in visited:
            continue
        visited.add(unit)
        item = lock['sources'][unit]
        blob = _frozen(item)
        edges = _edges(unit,blob.decode('utf-8'))
        check(edges == item['imports'], 'SR_IMPORT_MAP')
        todo.extend(edge['unit'] for edge in edges)
        if unit == lock['entry']:
            continue
        src = catalog[item['id']]
        check((src['url'],src['raw_sha256'],src['bytes']) ==
              (item['url'],item['sha256'],item['bytes']), 'SR_CATALOG')
        expected[unit] = item['sha256']
    check(visited == set(lock['sources']) and sorted(lock['sources'][k]['id'] for k in expected)
          == SOURCE_IDS, 'SR_GRAPH')
    check(len(lock['licenses']) == 2, 'SR_LICENSES')
    for item in lock['licenses']:
        _frozen(item)
    if raw is not None:
        check(raw['files'] == expected and raw['source'] == lock['sources']['Fixture.sol']['sha256']
              and raw['compiler'].startswith('0.5.16+commit.9c3226ce.')
              and set(raw['programs']) == {'SRAsset','StakingRewards'}, 'SR_COMPILED_GRAPH')
    return {lock['sources'][unit]['id']:unit for unit in expected}


def archive_files(archives):
    lock = _data('sr-imports.json')
    originals = [x for x in lock['sources'].values() if 'id' in x] + lock['licenses']
    result = {}
    packages = _data('sr-packages.json')
    check([(p['name'],p['version']) for p in packages] ==
          [('synthetix','2.51.0'),('openzeppelin-solidity','2.3.0')], 'SR_PACKAGES')
    for pkg in packages:
        name,version = pkg['name'],pkg['version']
        filename = f'{name}-{version}.tgz'
        check(pkg['tarball'] == f'https://registry.npmjs.org/{name}/-/{filename}', 'SR_ORIGIN')
        path = archives/filename
        digest = base64.b64encode(hashlib.sha512(path.read_bytes()).digest()).decode('ascii')
        check('sha512-'+digest == pkg['integrity'], 'SR_ARCHIVE')
        prefix = f'https://cdn.jsdelivr.net/npm/{name}@{version}/'
        with tarfile.open(path,'r:gz') as archive:
            meta = json.load(archive.extractfile('package/package.json'))
            check((meta['name'],meta['version'],meta['license']) ==
                  (name,version,pkg['license']), 'SR_PACKAGE_META')
            for item in originals:
                if not item['url'].startswith(prefix):
                    continue
                member = archive.getmember('package/'+item['url'][len(prefix):])
                check(member.isfile() and member.size == item['bytes'], 'SR_MEMBER')
                blob = archive.extractfile(member).read()
                check(_hash(blob) == item['sha256'] and item['path'] not in result, 'SR_ORIGINAL')
                result[item['path']] = blob
    check(len(result) == len(originals) == 13, 'SR_FILES')
    return result


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('--archives', type=Path, help='Directory containing both pinned .tgz files')
    p.add_argument('--out', type=Path, help='Rebuild into a new directory, leaving the frozen tree untouched')
    p.add_argument('--catalog', type=Path, default=HERE.parent/'sources.json')
    args = p.parse_args()
    if args.out is not None and args.archives is None:
        p.error('--out requires --archives')
    if args.archives is not None:
        originals = archive_files(args.archives)
        if args.out is not None:
            dest = args.out.resolve()
            dest.mkdir(parents=True,exist_ok=False)
            for rel,blob in originals.items():
                path = (dest/rel).resolve()
                check(path.is_relative_to(dest), 'SR_DESTINATION')
                path.parent.mkdir(parents=True,exist_ok=True)
                with path.open('xb') as out:
                    out.write(blob)
        for rel,blob in originals.items():
            check((HERE/rel).read_bytes() == blob, 'SR_EXTRACTED_BYTES')
    catalog = {x['id']: x for x in json.loads(args.catalog.read_bytes())}
    verify_sources(catalog,SOURCE_IDS)
    print('SR source lock matches 11 originals, 2 licenses and the fixture import graph')


if __name__ == '__main__':
    main()
