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
def metadata(id):
    c=load(C/'index.json')
    return next(v for v in c['claims'] if v['id']==id)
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
