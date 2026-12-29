"""Finite Worker-side leasing client. No D1 write path and no credentials on disk.
The launcher supplies TLS-only control() and scrubbed diagnostics() transports."""
from concurrent.futures import ThreadPoolExecutor
import json,math,re,time,threading
from pathlib import Path

def ceiling(raw_bytes,allowance):
    # UTF-8 bytes conservatively dominate the text token count; include a separately reserved reasoning allowance.
    x=max(2000,len(raw_bytes)+allowance)
    if x>40000:raise ValueError('task exceeds envelope')
    return x
def scrub(text):
    text=re.sub(r'\x1B\[[0-9;]*[mGKH]','',text)
    text=re.sub(r'(?:gh[pousr]_|github_pat_|cfat_|Bearer |[A-Za-z0-9_-]{100,})[A-Za-z0-9._+/=-]*','[redacted]',text)
    text=re.sub(r'https?://\S+','[link]',text)
    return '\n'.join(line[:480] for line in text.splitlines() if re.search(r'(?i)(error|failure|reject|mismatch|lake_status|forbidden|failed|traceback|solution\.lean|unknown|invalid|rate limit|not found|insufficient|exception|denied|unexpected)',line))[-4400:]
class Queue:
    def __init__(self,control,diagnostics,emit,window=8):
        if not 1<=window<=8:raise ValueError('window')
        self.control=control;self.diag=diagnostics;self.publish=emit;self.window=window
        self.locks={};self.failures={}
    def run(self,tasks):
        if len({v['claim'] for v in tasks})!=len(tasks):raise ValueError('one lease per claim per wave')
        with ThreadPoolExecutor(max_workers=self.window) as pool:return list(pool.map(self.unit,tasks))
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
                if (s['state'],s.get('run'))!=last:
                    last=(s['state'],s.get('run'));self.publish(body['claim'],s)
                if s['state'] in ('CERTIFIED','FAILED','EXPIRED','CONFLICT'):
                    if s['state'] in ('FAILED','EXPIRED') and s.get('run'):
                        self.publish(body['claim'],{'ticket':t,'role':'solver','reason':s['code'],'diagnostic':scrub(self.diag(s['run']))})
                    return s
            else:
                errors+=1
                if errors>2:raise RuntimeError('control plane '+str(st)+' '+s.get('error','HTTP'))
            time.sleep(15)
        raise RuntimeError('synchronization deadline')
def ordered(backlog,directives):
    active=[json.loads(x['weight']) for x in directives if x['status']=='RECORDED']
    return sorted(backlog,key=lambda x:(-x['priority']*(active[0]['weights'].get(x['root'],10000) if active else 10000),x['id']))
