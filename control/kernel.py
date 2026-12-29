from common import *
from diff import reference
from composition import build as compose
import shutil,tempfile
# Candidates supply only checked declarations. No model-controlled module resolution.
def parts(job):
    m=job['meta'];o=load(C/'obligations.json')[job['id']]
    for f,k in [('Admission.lean','admit'),('Proof.lean','final')]:
        if k=='final' and m['phase']=='ADMIT':continue
        yield f,o[k]
def grammar(job):
    code=[]
    bad=r'(?<![\w.])(?:sorry|admit|axiom|axioms|constant|constants|opaque|noncomputable|unsafe|partial|unsafeCast|castUnsafe|trustCompiler|compiler|run_tac|run_elab|import|module|prelude|set_option|initialize|builtin_initialize|instance|irreducible_def|macro|syntax|elab|notation|inductive|structure|def|class|abbrev|namespace|open|export|alias|example|lemma|variable|private|attribute|include|omit|section|nonrec|native_decide|ofReduceBool|implemented_by|extern|mutual|deriving|end|termination_by|where|do|IO|meta|infix|scoped|match_pattern|command|deriving_handler|register_option|builtin_initialize)\b'
    for f,ob in parts(job):
        src=job['parts'][f]
        require(len(src)<30000 and not re.search(bad,src) and not any(p in src for p in ['#','@','`','--','/-','«','»','"',';','\\','\u200b','\ufeff','\r']),'FORBIDDEN_PROOF')
        require(all(31<ord(c)<127 or c in '\n\t' or c in '∀∃≤≥→∧∨↔≠¬×ℕℤ·⟨⟩₁₂₃₄₅₆₇₈₉₀←∈αβₓ' for c in src),'PROOF_CHARSET')
        lines=src.splitlines()
        headers=[l for l in lines if l.strip() and not l.startswith(' ')]
        wanted=['theorem '+n+' : '+t+' := by' for n,t in ob.items()]
        require(headers==wanted and len(re.findall(r'\btheorem\b',src))==len(wanted),'TARGET_HEADER_'+f)
        code.append(src)
    return '\n'.join(code)
def check_grammar():
    job=load(OUT/'job.json');grammar(job);print('PROOF_HEADERS_OK',job['id'])
def lnat(a):return '('+str(a)+')' if a<0 else str(a)
def tols(seq):return '['+', '.join(seq)+']'
def project(job,evidence):
    names={k:v for f,o in parts(job) for k,v in o.items()}
    solution=grammar(job)
    goal=job['meta']['phase']
    if goal=='REPLAY':
        require('Task.refute' in names,'INVALID_REPLAY')
        names['Task.replay']=names['Task.refute']
        solution+='\ntheorem Task.replay : '+names['Task.refute']+' := by\n  exact Task.refute\n'
    pre='import Frozen\nset_option autoImplicit false\nset_option maxRecDepth 8192\nset_option maxHeartbeats 2400000\n'
    plan=compose(job['id'],load(C/'obligations.json')[job['id']])
    if plan:
        # A closed theorem over premises, checked before any applicant lemma.
        names={'Task.compose':plan['ty'],**names}
        solution=plan['before']+solution
        if goal!='ADMIT':
            names['Task.assembled']=plan['result']
            solution+='\n'+plan['after']
    challenge=pre;solution=pre+solution+'\n'
    for t,v in names.items():challenge+='theorem '+t+' : '+v+' := by sorry\n'
    domain=load(C/'bindings'/f"{job['id']}.json")
    rows=evidence['rows'];values=evidence['expected']
    seen=0
    # OIF reduces nested signed account minima. Bound the size of each equality,
    # retaining order, output precision and all rows in both kernel checks.
    width=4 if job['family']=='OIF' else 16
    proof='decide' if job['family']=='OIF' else 'rfl'
    for idx in range(0,len(rows),width):
        n='Task.trace'+str(idx//width)
        mapped=[];expected=[]
        for r,obs in zip(rows[idx:idx+width],values[idx:idx+width],strict=True):
            mapped.append(domain['name']+'.step '+' '.join(map(lnat,r)))
            expected.append(tols(list(map(lnat,obs))))
            seen+=1
        statement=tols(mapped)+' = '+tols(expected)
        names[n]=statement
        head='theorem '+n+' : '+statement+' := by '
        challenge+=head+'sorry\n';solution+=head+proof+'\n'
    require(seen==len(rows)==len(values)>0,'PROJECTION_BIJECTION')
    cmp=dict(challenge_module='Challenge',solution_module='Solution',theorem_names=list(names),permitted_axioms=load(C/'policy.json')['axioms'])
    return {'Challenge.lean':challenge,'Solution.lean':solution,'Frozen.lean':job['parts']['Model.lean'],'comparator.json':canon(cmp).decode(),'lakefile.toml':(C/'toolchain/lakefile.toml').read_text(),'lean-toolchain':(ROOT/'lean-toolchain').read_text()},cmp

def concise(raw):
    return re.sub(r'[\x00-\x08\x0b-\x1f]+',' ',raw.replace('::','∶∶'))[:2600]
def lake(cmd,w,limit):
    require(os.geteuid()!=0 and os.environ['GITHUB_ACTIONS']=='true','REMOTE_USER_REQUIRED')
    env={'PATH':'/opt/fmw-lean/bin:/usr/bin:/bin','HOME':str(w.parent),'LANG':'C.UTF-8','LC_ALL':'C.UTF-8','LEAN_NUM_THREADS':'2','COMPARATOR_BWRAP':'/usr/bin/bwrap'}
    # The fixed no-dependency project creates a manifest before candidate text is placed in the sandbox.
    if cmd=='update':
        r=subprocess.run(['lake','update'],env=env,cwd=w,capture_output=True,timeout=45)
        require(r.returncode==0 and (w/'lake-manifest.json').is_file(),'MANIFEST '+concise(r.stderr.decode(errors='replace')))
        return
    args=['lake',cmd]+(['--paranoid'] if cmd=='comparator' else [])+['--json']
    p=subprocess.run(['timeout','-k','10s',str(limit)+'s',*args],env=env,cwd=w,capture_output=True)
    out=p.stdout.decode(errors='replace');err=p.stderr.decode(errors='replace')
    (OUT/(cmd+'.out')).write_text(out)
    (OUT/(cmd+'.err')).write_text(err)
    if p.returncode:
        print('LAKE_REJECTED',cmd,p.returncode,flush=True)
        try:
            obj=json.loads(out)
            for k,v in obj.get('report',{}).items():
                if isinstance(v,dict) and v.get('judgement')=='failure':
                    print(k,concise(json.dumps(v.get('output'),ensure_ascii=False)))
                elif k=='kernel_reports':
                    for name,rr in v.items():
                        if rr.get('judgement')=='failure':print(name,concise(json.dumps(rr,ensure_ascii=False)))
        except Exception:print(concise(out))
        print(concise(err),flush=True)
        raise ValueError('LAKE_STATUS_'+str(p.returncode))
    j=decode(out);r=j['report']
    require(j['judgement']=='accepted' and j['sandboxed'] is True,'SANDBOX_OR_VERDICT')
    keys=r['kernel_reports']
    require(len(keys)==(6 if cmd=='comparator' else 1) and all(v['judgement']=='success' for v in keys.values()),'KERNEL_QUORUM')
    if cmd=='comparator':
        require(set(['Lean paranoid','lean4lean','nanoda','con-leche','con-ron'])<=keys.keys(),'CHECKER_SET')
        require(r['compare_statements']['judgement']=='success','TYPE_EQUIVALENCE')
        require(r['config']['theorem_names']==load(w/'comparator.json')['theorem_names'],'TARGET_SET')
    require(r['check_axioms']['judgement']=='success','AXIOM_AUDIT')
    print(cmd,'ACCEPTED',sorted(keys),flush=True)
    return h(p.stdout)
def kernel():
    job=load(OUT/'job.json');data=load(OUT/'evidence.json');raw=load(OUT/'reference.json')
    require(data==reference(job,load(C/'bindings'/f"{job['id']}.json"),raw),'PROJECTION_MISMATCH')
    files,cfg=project(job,data);proofdir=OUT/'cert';proofdir.mkdir(exist_ok=True)
    for name,content in files.items():(proofdir/name).write_text(content)
    reports={}
    for kind,seconds in [('comparator',1100),('check',650)]:
        with tempfile.TemporaryDirectory(prefix='wb-') as folder:
            f=Path(folder)/'judge';f.mkdir()
            for name in ('lakefile.toml','lean-toolchain'):(f/name).write_text(files[name])
            lake('update',f,45)
            manifest=load(f/'lake-manifest.json');require(not manifest['packages'],'UNLOCKED_IMPORT')
            save(proofdir/'lake-manifest.json',manifest)
            for name,val in files.items():
                if kind=='check' and name=='Challenge.lean':continue
                (f/name).write_text(val)
            reports[kind]=lake(kind,f,seconds)
    cert=dict(comparator=0,check=0,paranoid=True,version='4.37.0',sandbox=True,axioms=True,targets=cfg['theorem_names'],vectors=len(data['rows']),input_hash=h(data['rows']),reports=reports,source=h(files))
    save(OUT/'kernel.json',cert)
