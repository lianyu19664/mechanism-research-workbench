from common import *
import lean_deps
from submission import MAX_BYTES, validate_files


def formed_claim(meta):
    key = meta['claim']
    row = metadata(key)
    phase = meta['phase']
    require(phase in ('ADMIT', row['goal']) or
            (phase == 'REPLAY' and row['goal'] == 'REFUTE'), 'UNDECLARED_DIRECTION')
    raw = (C/'spec'/(key+'.json')).read_bytes()
    require(h(raw) == row['spec_digest'], 'SPEC_HASH')
    spec = decode(raw)
    require(spec.get('formation_digest') == row['formation_digest'], 'FORMATION_DIGEST')
    # The controller runs as control/wb in Actions, outside the ops package.
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from ops.formation import verify_frozen
    verify_frozen(C, key, spec)
    return row


def claim():
    t=os.environ['TICKET'];require(re.fullmatch(r'T[a-f0-9]{32}',t),'TICKET')
    # Empty is a valid idle catalog. It cannot grant a lease, even for a stale dispatch.
    require(active_catalog(), 'NO_ACTIVE_CLAIMS')
    response=registry('prepare',{'ticket':t})
    m=response['meta']
    require(response['pre']==h(m) and m['ticket']==t and m['baseline']==os.environ['GITHUB_SHA'] and m['run']==os.environ['GITHUB_RUN_ID'],'PROOF_BINDING')
    require(m['commit']==h((t+':'+response['seed']).encode()) and m['manifest']==h(m['paths']),'SEED_OR_MANIFEST')
    require(re.fullmatch('submit/[a-z0-9][a-z0-9-]{1,62}',m['branch']) and re.fullmatch('[0-9a-f]{40}',m['head']),'REF')
    # inspect validates the frozen claim once, alongside the exact input tree.
    save(OUT/'lease.json',response)
    print('Worker bound task to requested run and commit')

def submitted_paths(files, tree, phase):
    require(all(tree.get(k)==v for k,v in files.items()),'PIN_MISMATCH')
    submitted=tree.keys()-files.keys()
    require(all(f.startswith('submission/') for f in submitted),'CANDIDATE_PATHS')
    validate_files((f[11:] for f in submitted), phase)
    return submitted

def discovery_leads(raw):
    """Suggestions become investigation leads only, never a catalog entry or grade."""
    leads = decode(raw)
    require(isinstance(leads, list) and len(leads) <= 4, 'DISCOVERY_CAP')
    for lead in leads:
        require(isinstance(lead, dict)
                and set(lead) == {'id', 'question', 'title', 'source', 'anchor', 'attack', 'impact'}
                and all(isinstance(v, str) and 2 <= len(v.strip()) and len(v) <= 400
                        for v in lead.values())
                and re.fullmatch('[A-Z][A-Z0-9_-]{2,12}', lead['id'])
                and re.fullmatch(r'https://[a-zA-Z0-9./_#?=&:-]+', lead['source'])
                and urllib.parse.urlsplit(lead['source']).hostname, 'DISCOVERY_TRACE')
    return leads


def inspect():
    response=load(OUT/'lease.json');m=response['meta']
    base=m['baseline'];head=m['head'];id=m['claim']
    formed=formed_claim(m)
    files=read_tree(base)
    require(git('rev-parse','HEAD').decode().strip()==base and len(files)==len(m['paths']),'PIN_LIST')
    for a in m['paths']:
        f=ROOT/a['path']
        require(files.get(a['path'])==(a['mode'],a['oid']) and f.is_file() and not f.is_symlink() and h(f.read_bytes())==a['digest'],'PIN_MISMATCH')
    token=base64.b64encode(('x-access-token:'+os.environ['FETCH_TOKEN']).encode()).decode()
    env={**os.environ,'GIT_CONFIG_COUNT':'1','GIT_CONFIG_KEY_0':'http.https://github.com/.extraheader','GIT_CONFIG_VALUE_0':'AUTHORIZATION: basic '+token,'GIT_TERMINAL_PROMPT':'0'}
    git('fetch','--no-tags','--depth=2','origin','refs/heads/'+m['branch'],env=env)
    require(git('rev-parse','FETCH_HEAD').decode().strip()==head,'BRANCH_MOVED')
    require(git('show','-s','--format=%P',head).decode().strip()==base,'PARENT')
    tree=read_tree(head)
    submitted=submitted_paths(files,tree,m['phase'])
    parts={}
    for f in sorted(submitted):
        mode,oid=tree[f]
        require(mode=='100644' and 0<int(git('cat-file','-s',oid))<=MAX_BYTES,'BAD_CANDIDATE_OBJECT')
        raw=git('cat-file','blob',oid)
        require(not re.search(rb'gh[pousr]_|github_pat_|cfat_|-----BEGIN .*PRIVATE KEY',raw),'LEAK')
        parts[f[11:]]=raw.decode('utf-8')
    fam=formed['family'];model=formed.get('model',fam)
    raw_model=(C/'models'/(model+'.lean')).read_bytes()
    require(raw_model==parts['Model.lean'].encode('utf-8'),'FROZEN_DEFINITION_CHANGED')
    require(h(raw_model)==load(C/'spec'/(id+'.json'))['model_digest'],'MODEL_HASH')
    suggest=discovery_leads(parts.get('proposal.json','[]'))
    job=dict(id=id,family=fam,meta=m,pre=response['pre'],parts=parts,proposal=suggest)
    env=lean_deps.for_job(job)
    if env['profile'] and 'GITHUB_OUTPUT' in os.environ:
        with open(os.environ['GITHUB_OUTPUT'],'a') as output:
            print('profile='+h(env),file=output)
    save(OUT/'job.json',job)
    print('BASELINE_OK',base,len(files),'protected blobs, candidate',head)
def owner():
    code=load(os.environ['GITHUB_EVENT_PATH'])['inputs']['code']
    require(re.fullmatch(r'[0-9a-f]{32}',code),'PAIRING_FORMAT')
    ok=registry('authorize',{'code':code})
    require(ok['paired'] is True,'UNPAIRED')
    print('Owner browser paired')


def activate():
    """Install for ADMIT or settle one solve on an already admitted baseline."""
    import time
    sha = os.environ['GITHUB_SHA']
    inputs = load(os.environ['GITHUB_EVENT_PATH']).get('inputs') or {}
    def call(op, **args):
        return registry('activate', dict(op=op, sha=sha, **args))
    phase = inputs.get('phase') or 'ADMIT'
    claim = inputs.get('claim')
    expected = {'ADMIT': 'ADMITTED', 'PROVE': 'PROVED', 'REFUTE': 'REFUTED'}
    require(phase in expected, 'ACTIVATION_PHASE')
    if phase == 'ADMIT':
        parent = git('rev-parse', 'HEAD^').decode().strip()
        files = [dict(path=path, mode=mode, oid=oid, digest=h((ROOT/path).read_bytes()))
                 for path, (mode, oid) in read_tree(sha).items()]
        result = call('install', previous=parent, files=files)
        require(result['sha'] == sha, 'INSTALL_BINDING')
        print('Installed', sha, flush=True)
        if not claim:
            return
    row = metadata(claim)
    require(row['live'], 'UNKNOWN_CLAIM')
    submission = dict(claim=claim, branch=inputs['branch'], head=inputs['head'])
    if phase == 'ADMIT':
        issued = call('dispatch', **submission)
    else:
        require(phase == row['goal'], 'UNDECLARED_DIRECTION')
        cost = inputs.get('token_ceiling') or ''
        require(re.fullmatch(r'[1-9][0-9]{3,4}', cost) and 2000 <= int(cost) <= 40000, 'TOKEN_ENVELOPE')
        issued = call('solve', **submission, phase=phase, token_ceiling=int(cost))
    require('issue' not in issued, issued.get('issue'))
    require(issued['phase'] == phase, 'DISPATCH_BINDING')
    previous = None
    while True:
        task = call('sync', ticket=issued['ticket'])
        require(task['ticket'] == issued['ticket'] and task['head'] == inputs['head']
                and task['claim'] == claim and task['phase'] == phase and task['variant'] == 'NORMAL',
                'DISPATCH_BINDING')
        status = task['state'], task.get('run')
        if previous != status:
            print(claim, *status, flush=True)
            previous = status
        if task['state'] not in ('QUEUED', 'RUNNING', 'PENDING'):
            require(task['state'] == 'CERTIFIED' and task['code'] == expected[phase]
                    and task['jobs'] == 'ALL_GREEN', phase + '_FAILED ' + str(task['code']))
            print('https://github.com/' + load(C/'policy.json')['repository'] + '/actions/runs/' + task['run'])
            return
        time.sleep(12)
