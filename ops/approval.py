"""Verify one detached human decision. The private signing key stays outside the workbench."""
import argparse
import base64
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path

CONTROL = Path(__file__).resolve().parents[1] / 'control'
sys.path.insert(0, str(CONTROL))
from common import canon, h, load, require


def impact(card):
    decision = card.get('impact')
    require(type(decision) is dict and set(decision) == {'system', 'decision', 'change'},
            'FORMATION_IMPACT')
    for text in decision.values():
        require(isinstance(text, str) and len(text.strip()) >= 4 and
                not re.match(r'(?i)^(TODO|TBD|N/A|未知|待填|待补|占位|无影响|<|unknown)', text.strip()),
                'FORMATION_IMPACT')
    require(len({v.strip() for v in decision.values()}) == 3, 'FORMATION_IMPACT')
    return decision


def path(control, key):
    require(re.fullmatch('[A-Z][A-Z0-9_-]{1,47}', key), 'FORMATION_ID')
    return control.parent/'ops/research/approvals'/(key+'.json')


def verify_signature(receipt):
    # Trust comes from the operator/Actions environment, never from a submitted card.
    require(type(receipt) is dict and set(receipt) == {'payload', 'signature'}, 'FORMATION_APPROVAL')
    try:
        public = base64.b64decode(os.environ.get('WB_REVIEW_PUBLIC_KEY', ''), validate=True)
        sig = base64.b64decode(receipt['signature'], validate=True)
    except (TypeError, ValueError):
        raise ValueError('FORMATION_SIGNATURE_FORMAT') from None
    require(len(public) == 44 and public[:12].hex() == '302a300506032b6570032100',
            'FORMATION_REVIEW_PUBLIC_KEY')
    require(len(sig) == 64, 'FORMATION_SIGNATURE_FORMAT')
    with tempfile.TemporaryDirectory() as tmp:
        d = Path(tmp)
        (d/'key.der').write_bytes(public)
        (d/'sig').write_bytes(sig)
        (d/'message').write_bytes(canon(receipt['payload']))
        outcome = subprocess.run(['openssl', 'pkeyutl', '-verify', '-pubin', '-inkey', 'key.der',
                                  '-keyform', 'DER', '-rawin', '-in', 'message', '-sigfile', 'sig'],
                                 cwd=d, capture_output=True, timeout=10)
    require(outcome.returncode == 0, 'FORMATION_SIGNATURE')


def payload(control, card, claim):
    """Bind per-claim slices of shared ledgers so later additions do not invalidate signatures."""
    root, key = control.parent, claim['id']
    path(control, key)
    model = claim.get('model', claim['family'])
    require(re.fullmatch('[A-Z][A-Z0-9_-]{0,47}', model), 'FORMATION_MODEL')
    edpath = f'control/editions/{key}.json'
    cardpath = f'ops/research/cards/{key}.formation.json'
    ed = load(root/edpath)
    require(card['id'] == key == ed['id'] and load(root/cardpath) == card, 'FORMATION_ID')
    files = [edpath, cardpath, f'control/models/{model}.lean', 'control/policy.json',
             'control/toolchain/lean-packages.json', 'control/toolchain/lakefile.toml', 'lean-toolchain']
    plan = f'control/plans/{key}.json'
    if (root/plan).exists():
        files.append(plan)
    for name in files:
        require((root/name).is_file() and not (root/name).is_symlink(), 'FORMATION_INPUT')
    anchors = {s['id']: s for s in load(control/'sources.json')}
    return dict(schema='formation/1', claim=key, decision='KEEP',
                formation_digest=claim['formation_digest'], spec_digest=claim['spec_digest'],
                row_digest=h(claim), impact=impact(card),
                obligations_digest=h(load(control/'obligations.json')[key]),
                sources_digest=h([anchors[n] for n in ed['domain']['anchors']]),
                files={s: h((root/s).read_bytes()) for s in files})


def request(control, card, row):
    if __package__:
        from . import catalog
    else:
        import catalog
    require(row['status'] == 'REVIEW' and row.get('probe') == 'pass', 'FORMATION_NOT_REVIEWED')
    key = row['id']
    ed = load(control/'editions'/(key+'.json'))
    previous = None
    if ed.get('parent'):
        parent = load(control/'editions'/(ed['parent']+'.json'))
        previous = parent['id'] + '@' + str(parent.get('version', 1))
    anchors = {s['id']: s for s in load(control/'sources.json')}
    ob = load(control/'obligations.json')[key]
    claim, _ = catalog.materialize(ed, ob, anchors, load(control/'policy.json'), previous, row['digest'])
    return payload(control, card, claim)


def read_receipt(control, key):
    target = path(control, key)
    require(target.is_file() and not target.is_symlink(), 'FORMATION_APPROVAL_MISSING')
    receipt = load(target)
    require(target.read_bytes() == canon(receipt) + b'\n', 'FORMATION_APPROVAL_ENCODING')
    verify_signature(receipt)
    return receipt


def verify(control, card, row):
    receipt = read_receipt(control, row['id'])
    require(receipt['payload'] == request(control, card, row), 'FORMATION_APPROVAL_DRIFT')
    return receipt


def verify_frozen(control, key, spec):
    """Actions check signed bytes and shared input slices without running a second Lean job."""
    receipt = read_receipt(control, key)
    row, = (dict(r) for r in load(control/'index.json')['claims'] if r['id'] == key)
    require(spec == load(control/'spec'/(key+'.json')) and row.pop('approval') == receipt
            and spec['formation_digest'] == row['formation_digest']
            and h((control/'spec'/(key+'.json')).read_bytes()) == row['spec_digest'],
            'FORMATION_FROZEN_DRIFT')
    card = load(control.parent/'ops/research/cards'/(key+'.formation.json'))
    require(receipt['payload'] == payload(control, card, row), 'FORMATION_APPROVAL_DRIFT')


def main():
    if __package__:
        from . import formation
    else:
        import formation
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('id')
    parser.add_argument('--attach', type=Path, help='Attach an externally produced binary Ed25519 signature')
    args = parser.parse_args()
    target = path(CONTROL, args.id)
    cards = formation.read_cards(CONTROL)
    editions = {p.stem: load(p) for p in (CONTROL/'editions').glob('*.json')}
    require(set(cards) == set(editions), 'FORMATION_CARD_SET')
    rows = formation.screen(CONTROL, cards, editions, require_lean=True)
    row, = (r for r in rows if r['id'] == args.id)
    msg = request(CONTROL, cards[args.id], row)
    if args.attach is None:
        sys.stdout.buffer.write(canon(msg))
        return
    receipt = dict(payload=msg, signature=base64.b64encode(args.attach.read_bytes()).decode())
    verify_signature(receipt)
    target.parent.mkdir(parents=True, exist_ok=True)
    require(not target.is_symlink(), 'FORMATION_APPROVAL_PATH')
    target.write_bytes(canon(receipt) + b'\n')
    print(args.id, '签收已核验', msg['spec_digest'])


if __name__ == '__main__':
    main()
