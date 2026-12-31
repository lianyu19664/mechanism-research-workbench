"""Submit one candidate branch using the local SSH configuration or an agent."""
import os,re,subprocess,sys,tempfile
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
REPO='lianyu19664/mechanism-research-workbench'
if not __package__:
    sys.path.insert(0, str(ROOT))
from control.submission import MAX_BYTES, OPTIONAL, SOLVE, proof_surface, required_files, validate_files

NAMES = SOLVE | OPTIONAL


def candidate_files(folder, phase):
    files={p.name:p for p in Path(folder).iterdir()}
    validate_files(files, phase)
    if any(p.is_symlink() or not p.is_file() or
            not 0<p.stat().st_size<=MAX_BYTES for p in files.values()):
        raise ValueError('candidate allowlist or size')
    return files


def assertclean(blobs):
    for name,raw in blobs.items():
        if len(raw)>MAX_BYTES or b'\x00' in raw or not raw:raise ValueError('size/encoding '+name)
        source = raw.decode()
        if name in ("Admission.lean", "Proof.lean"):
            proof_surface(source)
        if re.search(rb'(?i)(github_pat_|gh[pousr]_[A-Za-z0-9]{20}|cfat_[A-Za-z0-9]{12}|-----BEGIN [A-Z ]*PRIVATE KEY-----)',raw):raise ValueError('secret-like submission')


def push(branch,folder,base,env=None,*,phase):
    if not re.fullmatch('submit/[a-z0-9][a-z0-9-]{1,62}',branch):raise ValueError('submit/ only')
    if not re.fullmatch('[0-9a-f]{40}',base):raise ValueError('full pinned SHA required')
    values={name:p.read_bytes() for name,p in candidate_files(folder,phase).items()}
    assertclean(values)
    env=os.environ if env is None else env
    env={k:env[k] for k in ('SSH_AUTH_SOCK','GIT_SSH_COMMAND','GIT_CONFIG_NOSYSTEM','GIT_CONFIG_GLOBAL') if k in env}
    env.update(HOME=str(Path.home()),GIT_TERMINAL_PROMPT='0')
    env.setdefault('GIT_SSH_COMMAND','ssh -o BatchMode=yes')
    env.update({'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','GIT_AUTHOR_NAME':'Research submit gateway','GIT_AUTHOR_EMAIL':'candidate@users.noreply.github.com','GIT_COMMITTER_NAME':'Research submit gateway','GIT_COMMITTER_EMAIL':'candidate@users.noreply.github.com'})
    def git(*args,data=None):
        p=subprocess.run(['/usr/bin/git',*args],input=data,env=env,cwd=ROOT,capture_output=True,timeout=100)
        if p.returncode:raise ValueError('git '+args[0]+' error '+str(p.returncode))
        return p.stdout.decode().strip()
    if git('rev-parse','refs/remotes/origin/main')!=base:raise ValueError('baseline mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        env['GIT_INDEX_FILE']=tmp+'/candidate.index'
        git('read-tree',base)
        for key,v in values.items():git('update-index','--add','--cacheinfo','100644',git('hash-object','-w','--stdin',data=v),'submission/'+key)
        head=git('commit-tree',git('write-tree'),'-p',base,'-m','Candidate '+branch)
        paths=set(git('diff','--no-renames','--name-only',base,head).splitlines())
        if paths!={'submission/'+x for x in values}:raise ValueError('unexpected diff')
        target='refs/heads/'+branch
        uri='git@github.com:'+REPO+'.git'
        git('-c','push.followTags=false','push','--porcelain','--no-follow-tags','--recurse-submodules=no',uri,head+':'+target)
        remote=git('ls-remote','--exit-code',uri,target)
        if remote.split()!=[head,target]:raise ValueError('push receipt mismatch')
        return head
