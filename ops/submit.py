"""Submit a candidate, or run a bounded research cycle via GitHub Actions and the Worker."""
import argparse
import json
import os
import re
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path
ROOT=Path(__file__).resolve().parents[1]
REPO='lianyu19664/mechanism-research-workbench'
SSH='git@github.com:'+REPO+'.git'
if not __package__:
    sys.path.insert(0, str(ROOT))
from control.common import ORIGIN, h, load, require
from control.submission import MAX_BYTES, OPTIONAL, SOLVE, proof_surface, required_files, validate_files

NAMES = SOLVE | OPTIONAL
SECRET = re.compile(rb'(?i)(github_pat_|gh[pousr]_[A-Za-z0-9]{20}|cfat_[A-Za-z0-9]{12}|-----BEGIN [A-Z ]*PRIVATE KEY-----)')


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
        if SECRET.search(raw):raise ValueError('secret-like submission')


def git_env(env=None):
    env=os.environ if env is None else env
    env={k:env[k] for k in ('SSH_AUTH_SOCK','GIT_SSH_COMMAND','GIT_CONFIG_NOSYSTEM','GIT_CONFIG_GLOBAL') if k in env}
    env.update(HOME=str(Path.home()),GIT_TERMINAL_PROMPT='0')
    env.setdefault('GIT_SSH_COMMAND','ssh -o BatchMode=yes')
    env.update({'PATH':'/usr/bin:/bin','LANG':'C.UTF-8','GIT_AUTHOR_NAME':'Research submit gateway','GIT_AUTHOR_EMAIL':'candidate@users.noreply.github.com','GIT_COMMITTER_NAME':'Research submit gateway','GIT_COMMITTER_EMAIL':'candidate@users.noreply.github.com'})
    return env


def command(*args, cwd=None, data=None, env=None):
    if env is None:
        if args[0] == 'gh':
            keys = ('HOME', 'LANG', 'PATH', 'GH_TOKEN', 'GITHUB_TOKEN', 'GH_CONFIG_DIR')
            env = {k: os.environ[k] for k in keys if k in os.environ}
            env.update(GH_NO_UPDATE_NOTIFIER='1', GH_PROMPT_DISABLED='1')
        else:
            env = git_env()
    proc = subprocess.run(args, input=data, env=env, cwd=cwd or ROOT, capture_output=True, timeout=120)
    if proc.returncode:
        error = proc.stderr.decode(errors='replace').strip()
        line = error.rpartition('\n')[2] if error.startswith('Traceback') else error.partition('\n')[0]
        safe = re.sub(r'(?i)bearer .*|https?://\S+|[\w./+=-]{28,}', '[redacted]', line)
        raise ValueError(f'{args[0]} {args[1]} exited {proc.returncode}: {safe[:240]}')
    return proc.stdout.decode().strip()


def push(branch,folder,base,env=None,*,phase):
    if not re.fullmatch('submit/[a-z0-9][a-z0-9-]{1,62}',branch):raise ValueError('submit/ only')
    if not re.fullmatch('[0-9a-f]{40}',base):raise ValueError('full pinned SHA required')
    values={name:p.read_bytes() for name,p in candidate_files(folder,phase).items()}
    assertclean(values)
    env=git_env(env)
    def git(*args,data=None):
        return command('git', *args, env=env, data=data)
    if git('rev-parse','refs/remotes/origin/main')!=base:raise ValueError('baseline mismatch')
    with tempfile.TemporaryDirectory() as tmp:
        env['GIT_INDEX_FILE']=tmp+'/candidate.index'
        git('read-tree',base)
        for key,v in values.items():git('update-index','--add','--cacheinfo','100644',git('hash-object','-w','--stdin',data=v),'submission/'+key)
        head=git('commit-tree',git('write-tree'),'-p',base,'-m','Candidate '+branch)
        paths=set(git('diff','--no-renames','--name-only',base,head).splitlines())
        if paths!={'submission/'+x for x in values}:raise ValueError('unexpected diff')
        target='refs/heads/'+branch
        git('-c','push.followTags=false','push','--porcelain','--no-follow-tags','--recurse-submodules=no',SSH,head+':'+target)
        remote=git('ls-remote','--exit-code',SSH,target)
        if remote.split()!=[head,target]:raise ValueError('push receipt mismatch')
        return head


def workflow(name, base, **inputs):
    """Wait for the dispatch receipt itself. Another run on main cannot satisfy this one."""
    api = 'repos/' + REPO + '/actions/'
    receipt = json.loads(command('gh', 'api', api + f'workflows/{name}.yml/dispatches', '-X', 'POST',
                                 '-H', 'X-GitHub-Api-Version: 2026-03-10', '--input', '-',
                                 data=json.dumps(dict(ref='main', inputs=inputs)).encode()))
    run = str(receipt['workflow_run_id'])
    print(name, receipt['html_url'], flush=True)
    until = time.monotonic() + 45 * 60
    while time.monotonic() < until:
        info = json.loads(command('gh', 'api', api + 'runs/' + run))
        require(info['head_sha'] == base and info['run_attempt'] == 1, 'WORKFLOW_BASELINE')
        if info['status'] == 'completed':
            require(info['conclusion'] == 'success', f'{name} run {run} {info["conclusion"]}')
            return run
        time.sleep(10)
    raise TimeoutError(f'{name} run {run} still pending')


def snapshot(base, claim=None, head=None):
    request = urllib.request.Request(ORIGIN + '/api/state',
                                     headers={'User-Agent': 'mech-workbench-ops/3', 'Accept': 'application/json'})
    with urllib.request.urlopen(request, timeout=45) as response:
        state = json.load(response)
    require(state['baseline'] == base and state['status'] == 'COMPLETE'
            and state['errors'] == state['missing'] == [] and state['counts']['busy'] == 0,
            'WORKER_BASELINE_OR_BUSY')
    if claim:
        node = next((n for n in state['nodes'] if n['id'] == claim), None)
        require(node and node['stage'] == 'ADMITTED' and node['admission_current'], 'NOT_ADMITTED')
        result = next((p for p in state['proofs'] if p['id'] == node['admitted']), None)
        require(result and result['baseline'] == base and result['head'] == head
                and result['claim'] == claim and result['phase'] == 'ADMIT'
                and result['state'] == 'CERTIFIED' and result['job_state'] == 'ALL_GREEN',
                'ADMISSION_MISMATCH')
        print(claim, 'ADMITTED', base, result['links']['run'], flush=True)
    return state


def unavailable_roots(state):
    """A fresh ADMIT must still leave time and resources for one solution."""
    from ops.planner import TTL, CPU, FOLLOW_TOKENS
    latest = int(time.time()) + 2 * TTL
    return {b['root'] for b in state['budgets']
            if b['blocked'] or b['no_gain'] >= 2
            or b['hard_end'] is not None and b['hard_end'] < latest
            or b['token_limit'] - b['tokens_spent'] - b['token_hold'] < 8000 + FOLLOW_TOKENS
            or b['cpu_limit'] - b['cpu_spent'] - b['cpu_hold'] < 2 * CPU}


def publish(tmp, topic):
    from ops import formation
    base, claim, draft = topic['baseline'], topic['claim'], topic['draft']
    work, tree, folder = tmp / 'draft', tmp / 'release', tmp / 'submission'
    require(not SECRET.search(formation.git(work, 'diff', base, draft)), 'secret-like research input')
    command('git', 'push', '--no-follow-tags', SSH, draft + ':refs/heads/submit/research-' + draft, cwd=work)
    run = workflow('formation', base, draft=draft)
    command('gh', 'run', 'download', run, '--repo', REPO, '--name', 'catalog-' + run, '--dir', tmp)
    proof = load(tmp / 'publication.json')
    command('git', 'clone', '-q', '--single-branch', '-b', 'main', ROOT, tree)
    command('git', 'apply', '--index', tmp / 'catalog.patch', cwd=tree)
    require(proof['baseline'] == base == formation.rev(tree) and proof['tree'] == formation.rev_tree(tree)
            and proof['index'] == h((tree / 'control/index.json').read_bytes()), 'PUBLICATION_MISMATCH')
    batch = load(tree / formation.RESEARCH / 'rounds' / f"{topic['round']}.json")
    require(batch['commits']['adversary'] == draft and batch['selected'] == [claim], 'NOT_SELECTED')
    command(sys.executable, '-B', 'ops/catalog.py', '--check', cwd=tree)
    folder.mkdir()
    formation.admission(claim, folder, tree / 'control')
    assertclean({name: p.read_bytes() for name, p in candidate_files(folder, 'ADMIT').items()})
    command('git', 'commit', '-qm', f'Freeze {claim} from formation run {run}', cwd=tree)
    release = formation.rev(tree)
    # The release clone has a single fast-forward commit. Use the same local
    # hooks there, leaving the operator's main intact on a rejected push.
    hooks = command('git', 'rev-parse', '--path-format=absolute', '--git-path', 'hooks')
    row = next(r for r in load(tree/'control/index.json')['claims'] if r['id'] == claim)
    require(row['root'] not in unavailable_roots(snapshot(base)), 'ROOT_EXHAUSTED')
    command('git', '-c', 'core.hooksPath=' + hooks, 'push', '--no-follow-tags',
            SSH, 'refs/heads/main:refs/heads/main', cwd=tree)
    command('git', 'fetch', '--no-tags', 'origin', 'main')
    require(formation.rev(ROOT, 'origin/main') == release, 'MAIN_DRIFT')
    command('git', 'merge', '--ff-only', release)
    print('main', release, flush=True)
    branch = 'submit/admission-' + release
    head = push(branch, folder, release, phase='ADMIT')
    workflow('activate', release, claim=claim, branch=branch, head=head)
    snapshot(release, claim, head)


def explore(direction='', source=None, rounds=1):
    from ops import formation
    require(rounds > 0, 'positive round limit required')
    for _ in range(rounds):
        require(command('git', 'branch', '--show-current') == 'main'
                and not command('git', 'status', '--porcelain'), 'CLEAN_MAIN_REQUIRED')
        command('git', 'fetch', '--no-tags', 'origin', 'main')
        base = formation.rev(ROOT)
        require(base == formation.rev(ROOT, 'origin/main'), 'MAIN_DRIFT')
        unavailable = unavailable_roots(snapshot(base))
        with tempfile.TemporaryDirectory(prefix='wb-research-') as directory:
            tmp = Path(directory)
            topic = formation.autodraft(tmp / 'draft', direction, source, unavailable)
            if not topic:
                print('No new topic')
                break
            require(topic['baseline'] == base, 'DRAFT_BASELINE')
            print('round', topic['round'], topic['claim'], topic['draft'], flush=True)
            publish(tmp, topic)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('command', choices=['explore'])
    parser.add_argument('--direction', default='')
    parser.add_argument('--source', type=Path)
    parser.add_argument('--rounds', type=int, default=1)
    args = parser.parse_args()
    explore(args.direction, args.source, args.rounds)
