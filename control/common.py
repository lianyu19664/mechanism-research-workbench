import os,sys,hashlib,json,re,subprocess,urllib.request,urllib.error,urllib.parse,base64,datetime,resource
from pathlib import Path
C=Path(__file__).resolve().parent
ROOT=C.parent
OUT=Path(os.environ.get('RUNNER_TEMP','/tmp'))/'stage'
ORIGIN='https://mech-research-workbench.38bexosol7mxms5a.workers.dev'
def require(x,why):
    if not x:raise ValueError(why)
def read_pairs(rows):
    out={}
    for k,v in rows:
        require(k not in out,'DUPLICATE_JSON_KEY')
        out[k]=v
    return out
def decode(b):
    return json.loads(b,object_pairs_hook=read_pairs,parse_constant=lambda x:require(False,'NONFINITE'))
def load(p):return decode(Path(p).read_bytes())
def canon(x):return json.dumps(x,sort_keys=True,ensure_ascii=False,separators=(',',':'),allow_nan=False).encode()
def h(x):return hashlib.sha256(x if isinstance(x,bytes) else canon(x)).hexdigest()
def save(p,v):
    p=Path(p);p.parent.mkdir(exist_ok=True,parents=True);p.write_bytes(canon(v))
def stamp(sec):return datetime.datetime.fromtimestamp(sec,datetime.timezone.utc).strftime('%Y-%m-%dT%H:%M:%SZ')
def check(k,v):
    from jsonschema import Draft202012Validator,FormatChecker
    schema=load(C/'schemas'/(k+'.schema.json'))
    errs=list(Draft202012Validator(schema,format_checker=FormatChecker()).iter_errors(v))
    require(not errs,'SCHEMA '+k+' '+str([(x.json_path,x.validator) for x in errs[:8]]))


def assessment(row):
    """Recompute this display/dispatch projection from the bound machine record.

    Publication authority is established by the registry before leasing. Here we
    only validate its exact catalog representation, without another Lean build.
    """
    binding = row.get('formation')
    require(isinstance(binding, dict) and set(binding) == {'record', 'row_digest'}
            and binding['row_digest'] == h({k: v for k, v in row.items() if k != 'formation'}),
            'CATALOG_FORMATION_ROW')
    record = binding['record']
    digests = {'world_digest', 'input_digest', 'evidence_digest', 'round_digest', 'holdout_commitment'}
    require(isinstance(record, dict)
            and set(record) == digests | {'schema', 'claim', 'round', 'baseline', 'contribution'}
            and record['schema'] == 'formation/2' and record['claim'] == row['id']
            and type(record['round']) is int and 1 <= record['round'] < 2**53
            and isinstance(record['baseline'], str) and re.fullmatch('[0-9a-f]{40}', record['baseline'])
            and all(isinstance(record[k], str) and re.fullmatch('[0-9a-f]{64}', record[k]) for k in digests)
            and record['contribution'] in ('COVERAGE', 'DERIVATION')
            and row.get('formation_digest') == h(record), 'CATALOG_FORMATION_RECORD')
    require(all(isinstance(row.get(k), str) and row[k].strip() for k in ('root', 'question')),
            'CATALOG_CLAIM')
    return dict(claim=row['id'], spec_digest=row['spec_digest'], grade='KEEP', group=row['root'],
                question=row['question'], reason=f"受保护的机器形成证据已通过核验（{record['contribution']}）。")


def active_catalog():
    """Read the local task set without requiring a schema package in the build job."""
    index = load(C/'index.json')
    require(isinstance(index, dict) and set(index) == {'repo', 'jobs', 'claims', 'assessments'}
            and index.get('jobs') == ['BUILD']
            and index.get('repo') == load(C/'policy.json')['repository']
            and isinstance(index.get('claims'), list)
            and isinstance(index.get('assessments'), list), 'CATALOG_SHAPE')
    claims = {}
    for row in index['claims']:
        require(isinstance(row, dict) and isinstance(row.get('id'), str)
                and re.fullmatch(r'[A-Z][A-Z0-9_-]{1,47}', row['id'])
                and row['id'] not in claims and row.get('live') is True
                and row.get('goal') in ('PROVE', 'REFUTE')
                and all(isinstance(row.get(k), str) and re.fullmatch(r'[0-9a-f]{64}', row[k])
                        for k in ('spec_digest', 'formation_digest')), 'CATALOG_CLAIM')
        claims[row['id']] = row
    require(index['assessments'] == [assessment(row) for row in claims.values()], 'CATALOG_ASSESSMENT')
    return claims

def metadata(id):
    claims = active_catalog()
    require(isinstance(id, str) and id in claims, 'UNKNOWN_CLAIM')
    return claims[id]
class NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self,*args,**kw):return None
def request(url,credential,body=None):
    r=urllib.request.Request(url,headers={'Content-Type':'application/json','Authorization':'Bearer '+credential,'User-Agent':'fmw-remote/2'},data=canon(body) if body is not None else None)
    try:
        with urllib.request.build_opener(NoRedirect()).open(r,timeout=60) as response:return decode(response.read())
    except urllib.error.HTTPError as err:
        try:reason=decode(err.read()).get('error','REJECT')
        except Exception:reason='REJECT'
        if not re.fullmatch(r'[A-Z_0-9 -]{1,65}',str(reason)):reason='REJECT'
        raise ValueError('HTTP '+str(err.code)+' '+str(reason)) from None
def registry(stage,b):
    role='owner' if stage=='authorize' else stage
    url=os.environ['ACTIONS_ID_TOKEN_REQUEST_URL']+'&audience='+urllib.parse.quote(ORIGIN+'/'+role,safe='')
    jwt=request(url,os.environ['ACTIONS_ID_TOKEN_REQUEST_TOKEN'])['value']
    return request(ORIGIN+'/api/'+stage,jwt,b)
def git(*args,env=None):
    return subprocess.run(['git',*args],cwd=ROOT,env=env,capture_output=True,check=True,timeout=90).stdout
def read_tree(sha):
    return {path.decode():(t.split()[0].decode(),t.split()[2].decode()) for row in git('ls-tree','-rz',sha).split(b'\0') if row for t,path in [row.split(b'\t',1)]}
def remote():
    require(os.environ.get('GITHUB_ACTIONS')=='true' and os.environ.get('GITHUB_REPOSITORY_ID')=='1517044711' and os.environ['GITHUB_REF']=='refs/heads/main' and os.environ['GITHUB_RUN_ATTEMPT']=='1' and os.environ['GITHUB_EVENT_NAME']=='workflow_dispatch','UNTRUSTED_RUN')
    OUT.mkdir(exist_ok=True)
    sys.setrecursionlimit(2000)
    os.umask(0o077)
