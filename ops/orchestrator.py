"""Finite Worker-side leasing client. No D1 write path and no credentials on disk.
The launcher supplies TLS-only control() and run-scoped diagnostics() transports."""
from concurrent.futures import ThreadPoolExecutor
from threading import Lock
import json,time

if __package__:
    from .action_diagnostics import failure_handoff
    from .action_routes import RESULTS,STATES,public_id
else:
    from action_diagnostics import failure_handoff
    from action_routes import RESULTS,STATES,public_id

def ceiling(raw_bytes,allowance):
    # UTF-8 bytes conservatively dominate the text token count; include a separately reserved reasoning allowance.
    x=max(2000,len(raw_bytes)+allowance)
    if x>40000:raise ValueError('task exceeds envelope')
    return x
class Queue:
    """One finite input batch. A null window uses all eligible phase-two tasks."""
    def __init__(self,control,diagnostics,emit,window=None,*,phase=2):
        if type(phase) is not int or phase not in (1,2):raise ValueError('phase')
        if window is not None and (type(window) is not int or window<1):raise ValueError('window')
        self.control=control;self.diag=diagnostics;self.publish=emit
        self.phase=phase;self.window=1 if phase==1 else window
        self._serial=Lock();self._events=Lock()

    def _emit(self,claim,event):
        # Multiple workers may share a line-oriented log sink.
        with self._events:self.publish(claim,event)

    def run(self,tasks):
        tasks=tuple(tasks)
        if not tasks:return []
        if len({v['claim'] for v in tasks})!=len(tasks):raise ValueError('one lease per claim per wave')
        workers=len(tasks) if self.window is None else min(len(tasks),self.window)
        # Drain already submitted tasks even if a different response fails validation.
        with ThreadPoolExecutor(max_workers=workers) as pool:
            pending=[pool.submit(self.unit,task) for task in tasks]
        return [item.result() for item in pending]

    def run_ranked(self,candidates):
        """One finite batch of prepared, new, phase-two NORMAL requests."""
        if self.phase!=2:raise ValueError('rank requires phase two')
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
        if self.window is not None:ordered_jobs=ordered_jobs[:self.window]
        return self.run(ordered_jobs)

    @staticmethod
    def _bound(body,ticket,issued_run,brief,attempt=None):
        run=public_id(brief.get('run'))
        if (brief.get('ticket')!=ticket or brief.get('claim')!=body['claim']
                or brief.get('phase')!=body['phase'] or brief.get('head')!=body['head']
                or brief.get('variant')!=body.get('variant','NORMAL')
                or brief.get('state') not in STATES
                or type(brief.get('attempt')) is not int or brief['attempt'] not in (1,2)
                or (attempt is not None and brief['attempt']!=attempt)
                or (brief.get('run') is not None and not run)
                or (issued_run is not None and (not run or public_id(issued_run)!=run))):
            raise ValueError('response identity mismatch')
        if brief['state']=='CERTIFIED' and (not run or brief['variant']!='NORMAL'
                or brief.get('code')!=RESULTS[body['phase']] or brief.get('jobs')!='ALL_GREEN'):
            raise ValueError('certification mismatch')
        return run

    def failure(self,body,ticket,issued_run,brief):
        run=self._bound(body,ticket,issued_run,brief)
        try:
            packet=self.diag(run) if run else None
        except Exception:
            # Log availability cannot change the terminal Worker state.
            packet=None
        self._emit(body['claim'],failure_handoff(brief,packet))

    def unit(self,body):
        if self.phase==1:
            with self._serial:return self._unit(body)
        return self._unit(body)

    def _unit(self,body):
        st,issued=self.control('dispatch',body)
        if st!=202 or 'ticket' not in issued:return {'state':'DENIED','code':issued.get('error','dispatch')}
        t=issued['ticket']
        run=issued.get('run')
        attempt=1 if 'direction_key' in body else body.get('attempt')
        if (not isinstance(t,str) or not t or (run is not None and not public_id(run))
                or issued.get('phase',body['phase'])!=body['phase']):
            raise ValueError('dispatch identity mismatch')
        self._emit(body['claim'],{'kind':'ticket','ticket':t,'run':run,'phase':body['phase']})
        last=None;errors=0
        for i in range(322):
            st,s=self.control('sync',{'ticket':t})
            if st==200:
                errors=0
                run=self._bound(body,t,run,s,attempt)
                attempt=s['attempt']
                if s['state'] in ('FAILED','EXPIRED'):
                    self.failure(body,t,run,s)
                    return s
                if (s['state'],run)!=last:
                    last=(s['state'],run);self._emit(body['claim'],s)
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
