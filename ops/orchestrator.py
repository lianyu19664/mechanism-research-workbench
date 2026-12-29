"""Finite Worker-side leasing client. No D1 write path and no credentials on disk.
The launcher supplies TLS-only control() and run-scoped diagnostics() transports."""
from concurrent.futures import ThreadPoolExecutor
import json,time

if __package__:
    from .action_diagnostics import failure_handoff
    from .action_routes import public_id
else:
    from action_diagnostics import failure_handoff
    from action_routes import public_id

def ceiling(raw_bytes,allowance):
    # UTF-8 bytes conservatively dominate the text token count; include a separately reserved reasoning allowance.
    x=max(2000,len(raw_bytes)+allowance)
    if x>40000:raise ValueError('task exceeds envelope')
    return x
class Queue:
    def __init__(self,control,diagnostics,emit,window=8):
        if not 1<=window<=8:raise ValueError('window')
        self.control=control;self.diag=diagnostics;self.publish=emit;self.window=window
        self.locks={};self.failures={}
    def run(self,tasks):
        if len({v['claim'] for v in tasks})!=len(tasks):raise ValueError('one lease per claim per wave')
        with ThreadPoolExecutor(max_workers=self.window) as pool:return list(pool.map(self.unit,tasks))
    def run_ranked(self,candidates):
        """One finite batch of prepared, new, phase-two NORMAL requests."""
        jobs={}
        for job in candidates:
            key=job['claim'],job['phase']
            if key in jobs or key[1] not in ('ADMIT','REFUTE','PROVE') or job.get('variant','NORMAL')!='NORMAL':
                raise ValueError('unique first-attempt research requests required')
            jobs[key]=job
        if not jobs:return []
        status,preview=self.control('rank',{})
        if status!=200:raise RuntimeError(preview.get('error','rank unavailable'))
        ordered_jobs=[dict(jobs[(row['claim'],row['phase'])],direction_key=preview['key'])
                      for row in preview['ranked'] if (row['claim'],row['phase']) in jobs]
        return self.run(ordered_jobs[:self.window]) if ordered_jobs else []
    def failure(self,body,ticket,issued_run,brief):
        run=public_id(brief.get('run'))
        if (brief.get('ticket')!=ticket or brief.get('claim')!=body['claim']
                or brief.get('phase')!=body['phase'] or brief.get('head')!=body['head']
                or brief.get('variant')!=body.get('variant','NORMAL')
                or (issued_run is not None and (not run or public_id(issued_run)!=run))):
            raise ValueError('failure identity mismatch')
        try:
            packet=self.diag(run) if run else None
        except Exception:
            # Log availability cannot change the terminal Worker state.
            packet=None
        self.publish(body['claim'],failure_handoff(brief,packet))
    def unit(self,body):
        st,issued=self.control('dispatch',body)
        if st!=202 or 'ticket' not in issued:return {'state':'DENIED','code':issued.get('error','dispatch')}
        t=issued['ticket']
        self.publish(body['claim'],{'kind':'ticket','ticket':t,'run':issued.get('run'),'phase':body['phase']})
        last=None;errors=0
        for i in range(322):
            st,s=self.control('sync',{'ticket':t})
            if st==200:
                errors=0
                if s['state'] in ('FAILED','EXPIRED'):
                    self.failure(body,t,issued.get('run'),s)
                    return s
                if (s['state'],s.get('run'))!=last:
                    last=(s['state'],s.get('run'));self.publish(body['claim'],s)
                if s['state'] in ('CERTIFIED','CONFLICT','REVOKED'):
                    return s
            else:
                errors+=1
                if errors>2:raise RuntimeError('control plane '+str(st)+' '+s.get('error','HTTP'))
            time.sleep(15)
        raise RuntimeError('synchronization deadline')
def ordered(backlog,directives):
    # /api/tasks returns only RECORDED rows for next_wave, in D1 insertion order.
    weights={}
    for row in sorted(directives,key=lambda r:(r.get("ordinal",0),r.get("id",""))):
        if row.get("status")!="RECORDED":continue
        try:limits=json.loads(row["weight"])
        except (ValueError,TypeError):continue
        if not isinstance(limits,dict) or limits.get("writes_claim") is not False or not isinstance(limits.get("weights"),dict):continue
        for root,bps in limits.get("weights",{}).items():
            if type(bps) is int:weights[root]=max(7000,min(13000,bps))
    return sorted(backlog,key=lambda x:(-x["priority"]*weights.get(x["root"],10000),x["id"]))
