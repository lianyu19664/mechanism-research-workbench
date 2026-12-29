"""Submit exactly one unprivileged branch. The signer is supplied by the controller."""
import os,re,subprocess,hashlib,tempfile,json
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
REPO='lianyu19664/mechanism-research-workbench'
NAMES={'Admission.lean','Proof.lean','Model.lean','vectors.json','audits.json','proposal.json'}
def assertclean(blobs):
    for name,raw in blobs.items():
        if len(raw)>64000 or b'\x00' in raw or not raw:raise ValueError('size/encoding '+name)
        raw.decode()
        if re.search(rb'(?i)(github_pat_|gh[pousr]_[A-Za-z0-9]{20}|cfat_[A-Za-z0-9]{12}|-----BEGIN [A-Z ]*PRIVATE KEY-----)',raw):raise ValueError('secret-like submission')
def push(branch,folder,base,env,*,test_control=None):
    if not re.fullmatch('submit/[a-z0-9][a-z0-9-]{1,62}',branch):raise ValueError('submit/ only')
    if not re.fullmatch('[0-9a-f]{40}',base):raise ValueError('full pinned SHA required')
    if test_control not in [None,'TAMPER']:raise ValueError('invalid control')
    values={f.name:f.read_bytes() for f in Path(folder).iterdir() if not f.is_symlink() and f.is_file()}
    if set(values)!=NAMES:raise ValueError('candidate allowlist')
    assertclean(values)
    env={k:env[k] for k in ('SSH_AUTH_SOCK','GIT_SSH_COMMAND','GIT_CONFIG_NOSYSTEM','GIT_CONFIG_GLOBAL','GIT_TERMINAL_PROMPT')}
    env.update({'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','GIT_AUTHOR_NAME':'Research submit gateway','GIT_AUTHOR_EMAIL':'candidate@users.noreply.github.com','GIT_COMMITTER_NAME':'Research submit gateway','GIT_COMMITTER_EMAIL':'candidate@users.noreply.github.com'})
    def git(*args,data=None):
        p=subprocess.run(['/usr/bin/git',*args],input=data,env=env,cwd=ROOT,capture_output=True,timeout=100)
        if p.returncode:raise ValueError('git '+args[0]+' error '+str(p.returncode)+' '+p.stderr.decode(errors='replace')[:310])
        return p.stdout.decode().strip()
    if git('rev-parse','refs/remotes/origin/main')!=base:raise ValueError('baseline mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        env['GIT_INDEX_FILE']=tmp+'/candidate.index'
        git('read-tree',base)
        for key,v in values.items():git('update-index','--add','--cacheinfo','100644',git('hash-object','-w','--stdin',data=v),'submission/'+key)
        if test_control=='TAMPER':
            blob=git('hash-object','-w','--stdin',data=values['Model.lean'].replace(b'96 * units',b'97 * units'))
            git('update-index','--cacheinfo','100644',blob,'control/models/ST.lean')
        head=git('commit-tree',git('write-tree'),'-p',base,'-m','Candidate '+branch)
        paths=set(git('diff','--no-renames','--name-only',base,head).splitlines())
        if paths!={'submission/'+x for x in NAMES}|({'control/models/ST.lean'} if test_control else set()):raise ValueError('unexpected diff')
        target='refs/heads/'+branch
        uri='ssh://git@github.com:22/'+REPO+'.git'
        git('-c','push.followTags=false','push','--porcelain','--no-follow-tags','--recurse-submodules=no',uri,head+':'+target)
        remote=git('ls-remote','--exit-code',uri,target)
        if remote.split()!=[head,target]:raise ValueError('push receipt mismatch')
        return head
