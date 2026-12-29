from common import *
def claim():
    t=os.environ['TICKET'];require(re.fullmatch(r'T[a-f0-9]{32}',t),'TICKET')
    response=registry('prepare',{'ticket':t})
    m=response['meta']
    require(response['pre']==h(m) and m['ticket']==t and m['baseline']==os.environ['GITHUB_SHA'] and m['run']==os.environ['GITHUB_RUN_ID'],'PROOF_BINDING')
    require(m['commit']==h((t+':'+response['seed']).encode()) and m['manifest']==h(m['paths']),'SEED_OR_MANIFEST')
    require(re.fullmatch('submit/[a-z0-9][a-z0-9-]{1,62}',m['branch']) and re.fullmatch('[0-9a-f]{40}',m['head']),'REF')
    save(OUT/'lease.json',response)
    print('Worker bound task to requested run and commit')
def inspect():
    response=load(OUT/'lease.json');m=response['meta']
    base=m['baseline'];head=m['head'];id=m['claim']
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
    require(all(tree.get(k)==v for k,v in files.items()),'PIN_MISMATCH')
    allow={'submission/'+x for x in ['Model.lean','Admission.lean','Proof.lean','vectors.json','audits.json','proposal.json']}
    require(set(tree)-set(files)==allow,'CANDIDATE_PATHS')
    parts={}
    for f in sorted(allow):
        mode,oid=tree[f]
        require(mode=='100644' and 0<int(git('cat-file','-s',oid))<65536,'BAD_CANDIDATE_OBJECT')
        raw=git('cat-file','blob',oid)
        require(not re.search(rb'gh[pousr]_|github_pat_|cfat_|-----BEGIN .*PRIVATE KEY',raw),'LEAK')
        parts[f[11:]]=raw.decode('utf-8')
    a=metadata(id);fam=a['family'];model=a.get('model',fam)
    require((C/'models'/(model+'.lean')).read_text()==parts['Model.lean'],'FROZEN_DEFINITION_CHANGED')
    require(h((C/'spec'/(id+'.json')).read_bytes())==a['spec_digest'],'SPEC_HASH')
    require(h((C/'models'/(model+'.lean')).read_bytes())==load(C/'spec'/(id+'.json'))['model_digest'],'MODEL_HASH')
    vectors=decode(parts['vectors.json'])
    require(set(vectors)=={'claim','extra','assertions'} and vectors['claim']==id,'BAD_TEST_SET')
    require(len(vectors['extra'])<=32 and 1<=len(vectors['assertions'])<=32,'TEST_CAP')
    for row in vectors['extra']+[r['input'] for r in vectors['assertions']]:
        require(isinstance(row,list) and len(row)==(5 if fam=='ST' else 2) and all(type(x)==int and abs(x)<100000 for x in row),'TEST_INPUT')
    require(all(set(r)=={'input','expect'} and type(r['expect'])==list and all(type(y)==int and abs(y)<2**53 for y in r['expect']) for r in vectors['assertions']),'TEST_ASSERTION')
    reviews=decode(parts['audits.json']);suggest=decode(parts['proposal.json'])
    if m['wave']>1:
        expected=h([parts[k] for k in ('Model.lean','Admission.lean','Proof.lean','vectors.json')])
        require(set(reviews)==set(load(C/'roles.json')),'MISSING_AUDIT')
        require(len(set(v['agent'] for v in reviews.values()))==7 and len(set(v['context'] for v in reviews.values()))==7,'SHARED_AUDITOR')
        for role,r in reviews.items():
            require(r['decision']=='PASS' and r['subject']==expected and 10<len(r['evidence'])<3000 and r['role']==role and re.fullmatch(r'[A-Za-z][A-Za-z0-9_-]{1,60}',r['agent']),'AUDIT_FAIL')
    else:require(reviews=={} and suggest==[],'SINGLE_THREAD')
    require(isinstance(suggest,list) and len(suggest)<=4,'DISCOVERY_CAP')
    for v in suggest:
        require(set(v)=={'id','question','title','source','anchor','attack','impact','score'} and re.fullmatch('[A-Z][A-Z0-9_-]{2,12}',v['id']) and re.fullmatch(r'https://[a-zA-Z0-9./_#?=&:-]+',v['source']),'DISCOVERY_TRACE')
        require(all(isinstance(v[k],str) and 2<=len(v[k])<=400 for k in v if k!='score') and len(v['score'])==5 and all(type(n)==int and 0<=n<=2 for n in v['score']) and min(v['score'][:3])>=1 and sum(v['score'])>=8,'LOW_VALUE')
    job={'id':id,'family':fam,'meta':m,'pre':response['pre'],'seed':response['seed'],'parts':parts,'audit':reviews,'proposal':suggest,'extra':vectors['extra'],'claims':vectors['assertions']}
    save(OUT/'job.json',job)
    print('BASELINE_OK',base,len(files),'protected blobs, candidate',head)
def owner():
    code=load(os.environ['GITHUB_EVENT_PATH'])['inputs']['code']
    require(re.fullmatch(r'[0-9a-f]{32}',code),'PAIRING_FORMAT')
    ok=registry('authorize',{'code':code})
    require(ok['paired'] is True,'UNPAIRED')
    print('Owner browser paired')
