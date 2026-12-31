#!/usr/bin/env node
// Usage: node check-ui.mjs [--all-evidence] [--preview] [--local-empty]
// Node built-ins and Chrome only. CHROME may name a local Chrome executable.
import {spawn} from 'node:child_process'
import {mkdtempSync,readFileSync,rmSync} from 'node:fs'
import {tmpdir} from 'node:os'
import {join} from 'node:path'
import {isDeepStrictEqual} from 'node:util'

const localEmpty=process.argv.slice(2).includes('--local-empty')
const site=localEmpty?'https://empty.invalid':'https://mech-research-workbench.38bexosol7mxms5a.workers.dev'
const archivePath='/api/state?archive=1'
const evidencePath=/^\/api\/evidence\/R[0-9a-f]{32}$/
function must(ok,reason){if(!ok)throw new Error(reason)}
function deferred(){
 let resolve,reject
 const promise=new Promise((r,j)=>{resolve=r;reject=j})
 return {promise,resolve,reject}
}
function bounded(work,ms,reason){
 let timer
 const deadline=new Promise((_,reject)=>{timer=setTimeout(()=>reject(new Error(reason)),ms)})
 return Promise.race([work,deadline]).finally(()=>clearTimeout(timer))
}

// Exercise the checked-in shell offline, with both a recent and a full state.
function emptyFixture(full){
 const fields='nodes links runs budgets queue digests proofs withdrawn controls counterexamples withdrawnCases replays'.split(' ')
 const totals=fields.concat('archived conflicts notes busy pending certified results admitted proved refuted replayed receipts activeReceipts'.split(' '))
 return {phase:2,baseline:'a'.repeat(40),asof:1700000000,catalog:[],assessments:[],decompositions:[],
  historicalDecompositions:[],tracking:[],strategy:{cards:[],choices:[],leads:[]},
  ...Object.fromEntries(fields.map(k=>[k,[]])),
  counts:{paths:0,...Object.fromEntries(totals.map(k=>[k,0]))},
  archive:{schema:'archive/1',full,complete:full,issues:[],truncated:[]},
  status:full?'COMPLETE':'INCOMPLETE',errors:[],missing:full?[]:['PREVIEW_REQUEST_ARCHIVE_1'],alignedClaims:0}
}

// A fresh profile has no paired owner. All requests pass a method, origin and
// path check before Chrome may send them. No external link is followed.
async function chrome(inspect){
 const origin=site
 const dir=mkdtempSync(join(tmpdir(),'mech-ui-'))
 const proc=spawn(process.env.CHROME||'google-chrome',[
  '--headless=new','--disable-background-networking','--disable-extensions',
  '--disable-component-update','--disable-default-apps','--disable-sync',
  '--no-default-browser-check','--no-first-run','--disable-dev-shm-usage',
  '--disable-breakpad','--user-data-dir='+dir,'--remote-debugging-pipe',
  'about:blank'
 ],{stdio:['ignore','ignore','pipe','pipe','pipe'],
   env:{PATH:process.env.PATH,HOME:dir,TMPDIR:dir,XDG_CACHE_HOME:dir,XDG_CONFIG_HOME:dir,LANG:'zh_CN.UTF-8'}})
 proc.stderr.resume()
 const closed=new Promise(resolve=>proc.on('close',resolve))
 const pending=new Map(),ready=deferred(),archive=deferred(),failure=deferred()
 const paths=[],requests=new Map(),allowedEvidence=new Set()
 let sessionId,seq=0,buffer='',stopping=false,archiveBody
 const fault=e=>{if(!stopping)failure.reject(e instanceof Error?e:new Error(e))}
 const call=(method,params={})=>new Promise((resolve,reject)=>{
  const id=++seq
  pending.set(id,{resolve,reject})
  proc.stdio[3].write(JSON.stringify({id,method,params,sessionId})+'\0')
 })
 proc.on('error',e=>fault('Chrome could not start ('+e.code+')'))
 proc.on('close',()=>fault('Chrome stopped before completing the UI checks'))
 for(const stream of [proc.stdio[3],proc.stdio[4]])stream.on('error',fault)
 async function intercept({requestId,request:r}){
  const u=new URL(r.url),path=u.pathname+u.search
  const allowed=path==='/'||path==='/api/me'||path==='/favicon.ico'||path===archivePath||
    (evidencePath.test(path)&&allowedEvidence.has(path))
  if(r.method!=='GET'||u.origin!==origin||u.username||u.password||!allowed){
   await call('Fetch.failRequest',{requestId,errorReason:'BlockedByClient'})
   throw new Error('Unexpected browser request blocked ('+r.method+')')
  }
  const respond=(body,contentType,headers=[])=>call('Fetch.fulfillRequest',{
   requestId,responseCode:body===null?204:200,
   responseHeaders:[{name:'content-type',value:contentType},...headers],
   body:Buffer.from(body??'').toString('base64')
  })
  if(path==='/favicon.ico')return respond(null,'image/x-icon')
  // If the UI's 30 s timer fires during a large run, keep it on the same
  // snapshot. A timer must never cause another archive request on the wire.
  if(path===archivePath&&archiveBody)return respond(archiveBody,'application/json')
  if(path===archivePath&&paths.includes(path))throw new Error('Duplicate in-flight archive request')
  paths.push(path)
  if(localEmpty){
   if(path==='/'){
    const html=readFileSync(new URL('../ui/index.html',import.meta.url),'utf8')
     .replaceAll('@@NONCE@@','local').replace('@@DATA@@',()=>JSON.stringify(emptyFixture(false)))
    return respond(html,'text/html; charset=utf-8')
   }
   if(path==='/api/me')return respond('{"owner":false}','application/json')
   must(path===archivePath,'Unexpected offline path')
   return respond(JSON.stringify(emptyFixture(true)),'application/json')
  }
  return call('Fetch.continueRequest',{requestId})
 }
 async function event(method,p){
  if(method==='Fetch.requestPaused')return intercept(p)
  if(method==='Page.loadEventFired')ready.resolve()
  if(method==='Runtime.exceptionThrown')throw new Error('Page script error, line '+(p.exceptionDetails.lineNumber+1))
  if(method==='Network.responseReceived'){
   const url=new URL(p.response.url)
   if(url.origin!==origin)return
   const path=url.pathname+url.search
   if(path==='/favicon.ico')return
   must(p.response.status===200,'HTTP '+p.response.status+' '+path)
   if(path===archivePath&&!archiveBody)requests.set(p.requestId,path)
  }
  if(method==='Network.loadingFinished'&&requests.get(p.requestId)===archivePath){
   requests.delete(p.requestId)
   const raw=await call('Network.getResponseBody',{requestId:p.requestId})
   archiveBody=raw.base64Encoded?Buffer.from(raw.body,'base64').toString('utf8'):raw.body
   archive.resolve(JSON.parse(archiveBody))
  }
 }
 proc.stdio[4].setEncoding('utf8').on('data',chunk=>{
  buffer+=chunk
  let split
  while((split=buffer.indexOf('\0'))>=0){
   const msg=JSON.parse(buffer.slice(0,split))
   buffer=buffer.slice(split+1)
   if(msg.id){
    const job=pending.get(msg.id)
    pending.delete(msg.id)
    if(msg.error)job.reject(new Error('Chrome protocol '+msg.error.message))
    else job.resolve(msg.result)
   }else if(msg.sessionId===sessionId)event(msg.method,msg.params).catch(fault)
  }
 })
 const evaluate=async(fn,...args)=>{
  const expression='('+fn.toString()+')('+args.map(a=>JSON.stringify(a)).join(',')+')'
  const reply=await call('Runtime.evaluate',{expression,returnByValue:true,awaitPromise:true})
  if(reply.exceptionDetails)throw new Error((reply.exceptionDetails.exception?.description||'DOM check failed').split('\n')[0])
  return reply.result.value
 }
 const resize=async(width,height)=>{
  await call('Emulation.setDeviceMetricsOverride',{width,height,deviceScaleFactor:1,mobile:width<=560,screenWidth:width,screenHeight:height})
  await evaluate(()=>new Promise(r=>requestAnimationFrame(()=>requestAnimationFrame(()=>r(true)))))
 }
 async function start(){
  const version=(await call('Browser.getVersion')).product
  const target=(await call('Target.getTargets')).targetInfos.find(t=>t.type==='page')
  sessionId=(await call('Target.attachToTarget',{targetId:target.targetId,flatten:true})).sessionId
  await call('Network.enable',{maxTotalBufferSize:67108864,maxResourceBufferSize:33554432})
  await call('Network.setCacheDisabled',{cacheDisabled:true})
  await call('Network.setBypassServiceWorker',{bypass:true})
  for(const name of ['Page','Runtime','Fetch'])await call(name+'.enable')
  await resize(1366,950)
  const nav=await call('Page.navigate',{url:origin+'/'})
  must(!nav.errorText,'Page navigation '+nav.errorText)
  await ready.promise
  await evaluate(()=>document.fonts.ready.then(()=>true))
  return inspect({version,evaluate,resize,paths,archive:archive.promise,allowedEvidence})
 }
 try{return await bounded(Promise.race([start(),failure.promise]),150000,'Chrome acceptance deadline exceeded')}
 finally{
  stopping=true
  if(proc.exitCode===null&&proc.signalCode===null)proc.kill('SIGTERM')
  await closed
  rmSync(dir,{recursive:true,force:true})
 }
}

// All expected values below come from the actual archive response body.
// This code reads DOM nodes and uses the page controls. It never reads the
// page's internal state variables or calls its rendering helpers directly.
// Capture the initial guest view without issuing another state request.
function readPreview(){
 const all=(s,e=document)=>Array.from(e.querySelectorAll(s))
 const links=e=>all('a[href^="#result="]',e).map(a=>a.hash)
 const button=document.querySelector('#archiveToggle')
 if(!button||button.getAttribute('aria-pressed')!=='false')throw new Error('Expected a recent snapshot')
 if(!document.querySelector('#pendingDirections')?.hidden||document.querySelector('#mode')?.textContent!=='只读')throw new Error('Expected the public view')
 return {
  baseline:document.querySelector('#sha').textContent,
  idle:!!document.querySelector('#emptyCatalog:not([hidden])')?.getClientRects().length,
  summary:document.querySelector('#archiveState').textContent,
  graph:all('#map .node').map(e=>e.dataset.pick).sort(),
  stages:all('#map .node').map(e=>[e.dataset.pick,e.querySelector('.state').textContent])
    .filter(([,state])=>['待绑定','验证阶段','待核销'].includes(state)).sort(),
  links:all('#map .edge').map(e=>[e.dataset.from,e.dataset.to,e.dataset.relation]).sort(),
  runs:document.querySelector('#tabs [data-tab="远程运行"]')?.getAttribute('aria-current')!=='true'?[]:all('#records tbody tr').map(e=>e.querySelector('a[href*="/actions/runs/"]')?.pathname.split('/').at(-1)??null),
  digests:all('#digests article').map(e=>[links(e)[0],e.querySelector('h3').textContent,e.querySelector('p').textContent,e.querySelector('div').textContent]),
  cards:all('#strategyCards article').map(links).sort()
 }
}
function checkPreview(p,d){
 if(!p.baseline.includes(d.baseline.slice(0,10)))return {status:'CHANGED',reason:'Baseline changed during the check'}
 const total=n=>Number(n).toLocaleString('zh-CN')
 for(const [label,key,cap] of [['运行','runs',45],['简报','digests',Infinity],['验收','controls',4]]){
  const size=d[key].length
  if(!p.summary.includes(label+' '+total(Math.min(size,cap))+' / '+total(size)))return {status:'CHANGED',reason:'Archive totals changed during the check'}
 }
 const same=(actual,expected,name)=>must(isDeepStrictEqual(actual,expected),'Preview mismatch '+name)
 same(p.idle,d.catalog.length===0,'initial empty catalog')
 same(p.graph,d.nodes.map(n=>n.id).sort(),'graph')
 const names={QUEUED:'待绑定',RUNNING:'验证阶段',PENDING:'待核销'}
 const open=new Set(d.nodes.filter(n=>!['PROVED','REFUTED','CONFLICT'].includes(n.stage)).map(n=>n.id))
 same(p.stages,d.runs.filter(r=>r.variant==='NORMAL'&&open.has(r.claim)&&names[r.state])
   .map(r=>[r.claim,names[r.state]]).sort(),'in-flight graph including runs beyond the preview')
 same(p.links,d.links.map(l=>[l.parent,l.child,l.relation]).sort(),'edges')
 same(p.runs,d.runs.slice(0,45).map(r=>r.run),'runs')
 same(p.digests,d.digests.map(v=>['#result='+v.id,v.name,v.body,'下一步 · '+v.next_move]),'digests')
 same(p.cards,d.strategy.cards.map(c=>c.evidence.map(e=>'#result='+e.result)).sort(),'strategy evidence')
 return {status:'PASS',runs:p.runs.length,digests:p.digests.length,strategyCards:p.cards.length}
}
function requestArchive(){
 const btn=document.querySelector('#archiveToggle')
 if(!btn||btn.hidden||!document.querySelector('#graphPanel #map'))return 'NOT_READY'
 if(btn.disabled||btn.getAttribute('aria-pressed')!=='false')throw new Error('Archive control not in preview mode')
 return new Promise((resolve,reject)=>{
  const observer=new MutationObserver(()=>{
   if(btn.disabled)return
   observer.disconnect()
   if(btn.getAttribute('aria-pressed')==='true')resolve('FULL')
   else reject(new Error('Archive control did not render the full archive'))
  })
  observer.observe(btn,{attributes:true,attributeFilter:['disabled','aria-pressed']})
  btn.click()
 })
}
function snapshotCheck(d){
 const a=d.archive,c=d.counts
 // counts.notes is an aggregate. Guest responses must leave owner preferences private.
 for(const key of ['directives','directions','pendingDirections'])must(!Object.hasOwn(d,key),'Unexpected private field '+key)
 must(a?.schema==='archive/1'&&a.full&&a.complete&&!a.issues.length&&!a.truncated.length,'Archive incomplete')
 for(const key of ['nodes','links','proofs','runs','queue','budgets','digests','controls','counterexamples','withdrawn','withdrawnCases','replays']){
  must(Array.isArray(d[key])&&c[key]===d[key].length,'Archive count '+key)
 }
 const all=[...d.proofs,...d.withdrawn]
 const ids=new Set(d.nodes.map(n=>n.id))
 must(ids.size===d.nodes.length,'Duplicate claims')
 must(all.length===c.results&&new Set(all.map(p=>p.id)).size===all.length,'Archive result count')
 must(d.proofs.every(p=>p.active===1)&&d.withdrawn.every(p=>p.active===0),'Archive active markers')
 must(all.every(r=>ids.has(r.claim)&&/^R[0-9a-f]{32}$/.test(r.id)&&r.links?.evidence==='/api/evidence/'+r.id),'Archive evidence links')
 for(const k of ['ADMITTED','PROVED','REFUTED','REPLAYED'])must(c[k.toLowerCase()]===d.proofs.filter(r=>r.polarity===k).length,'Archive count '+k)
 must(d.runs.filter(r=>['RUNNING','PENDING','QUEUED'].includes(r.state)).length===c.busy,'Busy count')
 must(d.runs.filter(r=>r.state==='PENDING').length===c.pending,'Pending count')
 must(d.runs.filter(r=>r.state==='CERTIFIED').length===c.certified,'Certified count')
}
async function inspectDOM(d,detailIds){
 const one=(s,e=document)=>e.querySelector(s),all=(s,e=document)=>Array.from(e.querySelectorAll(s))
 const text=e=>e?.textContent??''
 const num=v=>Number(v).toLocaleString('zh-CN')
 const check=(ok,where)=>{if(!ok)throw new Error('DOM mismatch '+where)}
 const href=e=>e?.getAttribute('href')
 // Older public shells showed LINKED verbatim and did not split the linked count.
 const linkedLabel=one('#outcomeLegend .linked')?'已关联':'LINKED'
 const labels={LINKED:linkedLabel,READMIT:'待再准入',PROVED:'已证明',REFUTED:'已证伪',ADMITTED:'已准入',READY:'待研究',OPEN:'未决',CONFLICT:'冲突',RUNNING:'验证阶段',PENDING:'待核销',QUEUED:'待绑定',BACKLOG:'排队中',CERTIFIED:'已核销',FAILED:'已拒收',EXPIRED:'已超时',REPLAYED:'重放通过',DONE:'完成',DEPENDENCY:'待上游',REPAIR:'待修复',LEASED:'已预留'}
 const label=k=>labels[k]||k
 const c=d.counts
 const busy=new Map(d.runs.filter(r=>r.variant==='NORMAL'&&!r.finished&&['QUEUED','RUNNING','PENDING'].includes(r.state)).map(r=>[r.claim,r.state]))
 const stage=n=>busy.has(n.id)&&!['PROVED','REFUTED','CONFLICT'].includes(n.stage)?busy.get(n.id):n.stage==='ADMITTED'&&n.admission_current===0&&n.admitted&&!n.result_id?'READMIT':n.stage
 const cards=new Map(all('#metrics .tile').map(e=>[text(one('div',e)),text(one('strong',e))]))
 const waiting=d.queue.filter(q=>!['DONE','OPEN','CONFLICT'].includes(q.state)).length
 for(const [k,v] of [['研究命题',d.nodes.length],['已证明',c.proved],['已证伪',c.refuted],['在途运行',c.busy],['待研究',waiting]])check(cards.get(k)===num(v),'metric '+k)
 const split=['QUEUED','RUNNING','PENDING'].map(s=>label(s)+' '+num(d.runs.filter(r=>r.state===s).length)).join(' · ')
 const busyTile=all('#metrics .tile').find(e=>text(one('div',e))==='在途运行')
 check(text(one('small',busyTile))===split&&text(one('#metrics')).includes('依赖关系 '+d.links.length),'registration stages')
 one('#tabs [data-tab="远程运行"]').click()
 check(!one('#runStageNote').hidden&&text(one('#runStageNote')).includes('GitHub')&&text(one('#runStageNote')).includes('Actions'),'GitHub status note')
 check(text(one('#sha')).includes(d.baseline.slice(0,10)),'baseline')
 const totals=text(one('#certifiedTotals'))
 const expected='历史核销 '+num(c.certified)+' · 当前有效 '+num(c.proofs)+'（准入 '+num(c.admitted)+'、证明 '+num(c.proved)+'、证伪 '+num(c.refuted)+'、重放 '+num(c.replayed)+'） · 撤回 '+num(c.withdrawn)
 check(totals===expected,'archive totals')
 const archive=text(one('#archiveState'))
 check(archive.includes('公开档案核对通过')&&href(one('#archiveSave'))==='/api/state?archive=1'&&!one('#archiveSave').hidden,'archive status')
 for(const [k,key] of [['运行','runs'],['简报','digests'],['验收','controls']])check(archive.includes(k+' '+num(c[key])+' / '+num(c[key])),'archive '+key)
 const ns=new Map(d.nodes.map(n=>[n.id,n]))
 const nodes=all('#map .node[data-pick]')
 check(nodes.length===d.nodes.length&&new Set(nodes.map(e=>e.dataset.pick)).size===ns.size,'graph card coverage')
 for(const e of nodes){
  const n=ns.get(e.dataset.pick),aria=e.getAttribute('aria-label')
  check(n&&aria.includes(n.id)&&aria.includes(n.title)&&text(one('.state',e))===label(stage(n)),'graph label '+e.dataset.pick)
 }
 const closed=d.nodes.filter(n=>['PROVED','REFUTED'].includes(n.stage)).length
 check(text(one('#outcome')).includes(num(closed)+' / '+num(ns.size)),'closed nodes')
 const edges=all('#map .edge')
 const route=(a,b,t)=>JSON.stringify([a,b,t])
 const byEdge=new Set(edges.map(e=>route(e.dataset.from,e.dataset.to,e.dataset.relation)))
 check(edges.length===d.links.length&&d.links.every(l=>byEdge.has(route(l.parent,l.child,l.relation))),'dependency edges')
 one('#modes [data-mode=list]').click()
 const list=all('#map .claimList')
 check(list.length===d.nodes.length,'list coverage')
 for(const [i,n] of d.nodes.entries()){
  const e=list[i]
  check(e.dataset.card===n.id&&text(one('.pickTitle',e)).includes(n.title)&&text(one('.label',e))===label(stage(n)),'list row '+n.id)
  const parents=d.links.filter(l=>l.child===n.id)
  const links=all('.branch a',e).map(href)
  check(links.length===parents.length&&parents.every(l=>links.includes('#claim='+l.parent)),'list parent '+n.id)
 }
 one('#modes [data-mode=graph]').click()
 const enhanced=!!one('#strategyCards'),active=new Map(d.proofs.map(r=>[r.id,r]))
 const single=r=>r.mode==='lake-build'
 const isLead=n=>n?.stage==='READY'&&n.scope==='线索待独立准入'&&!n.result_id
 const strategy=d.strategy||{},published=[],leadRows=[]
 if(enhanced){
  for(const card of strategy.cards||[]){
   if(!Array.isArray(card.evidence)||!card.evidence.length)continue
   if(card.evidence.every(p=>{
    const r=active.get(p.result),n=ns.get(p.claim)
    return n&&r&&n.result_id===p.result&&r.claim===p.claim&&r.run===p.run&&['PROVED','REFUTED'].includes(n.stage)&&
     r.polarity===n.stage&&(!p.polarity||p.polarity===r.polarity)&&!r.issues?.length&&(single(r)?r.build===0&&r.no_sorry===1:r.roles===7&&r.mismatch===0)
   }))published.push(card)
  }
  const articles=all('#strategyCards article')
  check(articles.length===published.length&&(!articles.length||!one('#strategyPanel').hidden),'strategy card count')
  const unseen=new Set(articles)
  for(const card of published){
   const article=[...unseen].find(e=>text(one('h3',e))===card.title&&all('.source a[href^="#result="]',e).map(href).join()===card.evidence.map(p=>'#result='+p.result).join())
   check(article,'strategy evidence '+card.claim)
   unseen.delete(article)
   const facts=card.facts?.length?card.facts:[{claim:card.claim,text:card.surprise}]
   const ps=all('.verified p',article)
   check(ps.length===facts.length&&facts.every((f,i)=>{
    const scope=one('small.sub',ps[i]),body=ps[i].cloneNode(true),ref=card.evidence[i]
    if(!scope||!ref||f.result!==ref.result||f.scope!==ref.scope||ref.claim!==f.claim)return false
    body.querySelector('small.sub')?.remove()
    return one('[data-pick]',ps[i])?.dataset.pick===f.claim&&text(body)===f.claim+' '+f.text&&text(scope)==='适用范围　'+ref.scope
   }),'strategy facts '+card.claim)
   check(text(one('.proposal p',article))===card.hypothesis&&text(one('.next p',article))===card.next&&text(one(':scope>p',article)).includes(card.friction),'strategy proposal '+card.claim)
   const sources=all('.source',article)
   for(const [i,e] of card.evidence.entries()){
    const links=all('a',sources[i]).map(href),r=active.get(e.result)
    check(links.includes(r.links.run)&&links.includes(r.links.bindings)&&text(one('small',sources[i]))===String(e.scope??''),'strategy source '+e.claim)
    if(r.links.archive)check(links.includes(r.links.archive),'strategy archive '+e.claim)
   }
  }
  for(const l of strategy.leads||[]){
   const n=ns.get(l.claim)
   if(isLead(n)&&n.stage==='READY')leadRows.push(l)
  }
  const shown=all('#leads article')
  check(shown.length===leadRows.length&&one('#leadsPanel').hidden===!shown.length&&text(one('#leadCount'))===shown.length+' 项待独立准入','lead count')
  for(const [i,l] of leadRows.entries())check(one('[data-pick]',shown[i])?.dataset.pick===l.claim&&text(one('p',shown[i]))===l.question&&text(one('div',shown[i])).includes(l.review),'lead '+l.claim)
 }
 const digests=all('#digests article')
 check(digests.length===d.digests.length,'digest count')
 d.digests.forEach((v,i)=>{
  const e=digests[i]
  check(href(one('a',e))==='#result='+v.id&&text(one('h3',e))===v.name&&text(one('p',e))===v.body&&text(one('div',e))==='下一步 · '+v.next_move,'digest '+v.id)
 })
 const budgets=all('#budget tbody tr')
 check(budgets.length===d.budgets.length,'budget count')
 d.budgets.forEach((b,i)=>{
  const cells=all('td',budgets[i])
  check(text(cells[0])===b.root&&text(cells[2])===num(b.token_hold)&&text(cells[4])===num(b.cpu_hold),'held budget '+b.root)
 })
 const clickTab=name=>{
  const button=all('#tabs [data-tab]').find(b=>b.dataset.tab===name)
  check(button,'missing tab '+name)
  button.click()
  check(button.getAttribute('aria-current')==='true','inactive tab '+name)
  return all('#records tbody tr')
 }
 const fastCases=d.proofs.filter(r=>single(r)&&r.polarity==='REFUTED').map(r=>({origin:r.id,claim:r.claim,summary:r.summary}))
 const tabs=[['远程运行',d.runs],['有效核销',d.proofs],['定理',d.proofs.filter(p=>p.polarity==='PROVED')],['反例',[...fastCases,...d.counterexamples]],['回归',d.replays],['队列',d.queue],['验收',d.controls]]
 if(d.withdrawn.length)tabs.push(['已撤回',d.withdrawn])
 const tableIds=[]
 for(const [name,items] of tabs){
  const rows=clickTab(name)
  check(rows.length===items.length,'tab count '+name)
  for(const [i,v] of items.entries()){
   const row=rows[i],cells=all('td',row),ref=name+' row '+(i+1)
   if(v.claim)check(one('[data-pick]',row)?.dataset.pick===v.claim,ref+' claim')
   const id=name==='远程运行'?v.result_id:name==='回归'?v.result:name==='反例'?v.origin:v.polarity?v.id:null
   const result=one('a[href^="#result="]',row)
   check(id?href(result)==='#result='+id:!result,ref+' result')
   if(v.polarity){
    if(enhanced&&v.links.archive)check(href(one('.permanent a',row))===v.links.archive,ref+' permanent archive')
    check(text(one('.label',row))===label(v.polarity)&&text(cells[2])===(single(v)?'lake build':'历史多内核')&&text(cells[3])===v.lean_version,ref+' summary')
    if(name!=='定理')tableIds.push(id)
   }
   if(name==='远程运行'||name==='队列')check(text(one('.label',row))===label(name==='队列'&&v.state==='QUEUED'?'BACKLOG':v.state),ref+' status')
   if(v.run)check(all('a',row).some(a=>a.pathname.endsWith('/actions/runs/'+v.run)),ref+' run')
   else if(name==='远程运行')check(!one('a[href*="/actions/runs/"]',row),ref+' unassigned run')
   if(name==='队列')check(text(cells[1])===num(v.rank)&&text(cells[2])===String(v.phase??''),ref+' queue')
   if(name==='反例')check(text(cells[2])===v.summary,ref+' counterexample')
   if(name==='回归')check(text(cells[1])===v.disposition&&text(cells[2])===v.regression,ref+' regression')
   if(name==='验收')check(text(cells[0])===v.kind,ref+' control')
  }
 }
 const go=async(element,hash)=>{
  check(element,'missing navigation '+hash)
  if(location.hash!==hash){
   const changed=new Promise(resolve=>window.addEventListener('hashchange',resolve,{once:true}))
   element.dispatchEvent(new MouseEvent('click',{bubbles:true,cancelable:true,view:window}))
   await changed
  }
  check(location.hash===hash,'navigation '+hash)
 }
 const rowText=(key)=>{
  const row=all('#node .row').find(r=>text(r.firstElementChild)===key)
  return row?.lastElementChild
 }
 const claimCheck=n=>{
  const investigation=d.exploration?.find(x=>x.id===n.id)
  if(investigation){
   const box=one('#exploration'),links=all('a',box).map(href)
   check(!box.hidden&&text(one('#researchQuestion'))===investigation.question&&
    investigation.steps.every(s=>text(box).includes(s.statement))&&links.includes(investigation.source)&&
    links.some(s=>s.endsWith('/actions/runs/'+investigation.run))&&
    links.some(s=>s.endsWith('/blob/'+d.baseline+'/'+investigation.model)),'exploration '+n.id)
  }
  check(text(one('#node>a>code'))===n.id&&text(one('#node h3'))===n.title&&text(one('#node>p'))===n.question,'claim '+n.id)
  check(text(one('#nodebadge'))===(enhanced&&isLead(n)?'线索待独立准入':label(stage(n))),'badge '+n.id)
  check(text(rowText('机制依据'))===String(n.anchor??'')&&text(rowText('适用范围'))===String(n.scope??''),'claim scope '+n.id)
  const c=d.catalog.find(c=>c.live&&c.id===n.id&&c.spec_digest===n.spec_digest)
  const draft=one('#node .draftScope')
  if(c&&(n.stage==='READY'||(n.stage==='OPEN'&&n.reason==='BUDGET_CLOSED'))&&!n.admitted&&!n.result_id){
   const links=draft?all('a',draft).map(href):[]
   check(text(draft).includes('尚未准入')&&['spec/'+n.id+'.json','bindings/'+n.id+'.json','obligations.json']
     .every(path=>links.some(url=>url.endsWith('/blob/'+d.baseline+'/control/'+path))),'draft inputs '+n.id)
  }else check(!draft,'unexpected draft '+n.id)
  const related=all('#node .relations a').map(href)
  check(d.links.filter(l=>l.child===n.id||l.parent===n.id).every(l=>related.includes('#claim='+(l.parent===n.id?l.child:l.parent))),'detail relations '+n.id)
 }
 const routes=Array.isArray(d.decompositions)?d.decompositions:[]
 const checkedRoutes=new Set()
 function checkRoute(n,r){
  const base=r?.baseline??d.baseline,historical=base!==d.baseline
  const row=(historical?d.historicalDecompositions||[]:routes).find(x=>x.claim===n.id&&x.baseline===base),box=one('#composition')
  if(!row||r&&(r.active!==1||r.polarity==='REPLAYED'||historical&&!r.archive_commit)){
   check(!box,'out-of-scope decomposition '+n.id)
   return
  }
  const stage=r?.polarity||n.stage,expected={OPEN:'未决 · 预算已关闭',READY:'待核销',ADMITTED:'已准入',PROVED:'已证明',REFUTED:'已证伪'}
  check(box?.dataset.stage===stage&&text(one('.verdict',box)).startsWith(expected[stage]),'route status '+n.id)
  if(stage==='ADMITTED')check(text(one('.verdict',box)).includes('未核销目标结论'),'admission scope '+n.id)
  if(historical)check(text(box).includes('历史拆分')&&text(box).includes(base)&&
   all('a',box).some(a=>a.pathname.endsWith('/blob/'+base+'/control/plans/'+n.id+'.json')),'historical baseline '+r.id)
  const groups=all('[data-branch]',box)
  check(groups.length===row.branches.length&&groups.every((e,i)=>{
   const b=row.branches[i]
   return b.back==='ROUTE_ONLY'&&e.dataset.branch===b.id&&text(one('strong',e))===b.label&&
    JSON.stringify(all('code',e).map(text))===JSON.stringify(b.lemmas)
  }),'lemma groups '+n.id)
  check(all('.bridge code',box).map(text).join()===row.compose+','+row.target&&
   text(one('.limit',box)).includes('不能据此判定')&&text(box).includes(row.route_digest),'bridge '+n.id)
  const sources=all('ul li',box)
  check(sources.length===row.basis.length&&sources.every((e,i)=>{
   const b=row.basis[i],a=one('a',e)
   return a?.protocol==='https:'&&href(a)===b.url&&text(a)===b.title&&text(one('p',e))===b.usage&&a.relList.contains('noopener')
  }),'community sources '+n.id)
  checkedRoutes.add(n.id)
 }
 const leads=d.nodes.filter(n=>n.stage==='LEAD'||isLead(n))
 const unrated=d.nodes.filter(n=>!n.result_id&&!n.admitted)
 const selected=new Set([d.nodes[0],leads[0],unrated[0],d.nodes.find(n=>stage(n)==='RUNNING'),d.nodes.find(n=>d.links.some(l=>l.child===n.id))].filter(Boolean))
 if(!d.proofs.length&&d.nodes.length<=32)for(const n of unrated)selected.add(n)
 const visitedStages=new Set()
 for(const route of routes){
  const n=ns.get(route.claim)
  if(n&&!visitedStages.has(n.stage)){selected.add(n);visitedStages.add(n.stage)}
 }
 for(const n of selected){
  await go(all('#map .node').find(e=>e.dataset.pick===n.id),'#claim='+n.id)
  claimCheck(n)
  checkRoute(n,active.get(n.result_id)||active.get(n.admitted))
 }
 const results=[...d.proofs,...d.withdrawn],paths=[]
 const filter=one('#evidenceFilter')
 let filterChecks=0
 if(filter){
  const rows=clickTab('有效核销')
  check(filter.labels?.length&&filter.getAttribute('aria-controls')==='records'&&!one('#evidenceTools').hidden&&one('#evidenceCount').getAttribute('role')==='status','filter accessibility')
  const catalog=new Map(d.catalog.map(c=>[c.id,c]))
  const goal=r=>catalog.get(r.claim)?.goal||(['PROVE','REFUTE'].includes(r.phase)?r.phase:'UNKNOWN')
  const root=r=>ns.get(r.claim).root
  const values=new Set(Array.from(filter.options,o=>o.value))
  for(const [i,r] of d.proofs.entries()){
   const row=rows[i],targets=all('.sourceLink',row).map(href)
   if(r.parent_result)check(targets.includes('#result='+r.parent_result),'pinned parent '+r.claim)
   const lead=catalog.get(r.claim)?.formalizes
   if(lead)check(targets.includes('#claim='+lead),'original lead '+r.claim)
   for(const value of [root(r)+'/', '/'+goal(r),root(r)+'/'+goal(r)])check(values.has(value),'filter option '+value)
  }
  const sample=d.proofs.find(r=>r.parent_result)||d.proofs[0]
  if(sample){
   filter.focus({preventScroll:true})
   for(const value of [root(sample)+'/', '/'+goal(sample),root(sample)+'/'+goal(sample),'']){
    filter.value=value
    filter.dispatchEvent(new Event('change',{bubbles:true}))
    const [family,target]=value.split('/')
    const expected=d.proofs.filter(r=>(!family||root(r)===family)&&(!target||goal(r)===target))
    const current=all('#records tbody tr')
    check(current.length===expected.length&&current.every((row,i)=>href(one('a[href^="#result="]',row))==='#result='+expected[i].id),'filter rows '+value)
    check(document.activeElement===filter&&text(one('#evidenceCount')).includes(num(expected.length)+' / '+num(d.proofs.length)),'filter focus and count')
    filterChecks++
   }
  }
 }
 for(const id of detailIds){
  const r=results.find(p=>p.id===id)
  const rows=clickTab(r.active?'有效核销':'已撤回')
  const a=rows.map(row=>one('a[href^="#result="]',row)).find(a=>a?.hash==='#result='+id)
  await go(a,'#result='+id)
  claimCheck(ns.get(r.claim))
  checkRoute(ns.get(r.claim),r)
  const anchors=all('#node a')
  if(enhanced&&r.links.archive)check(anchors.some(a=>href(a)===r.links.archive),'permanent archive '+id)
  check(anchors.some(a=>href(a)==='#result='+id&&text(a)==='结果固定链接'),'permalink '+id)
  check(text(one('#node')).includes('此记录已撤回')===(r.active===0),'historical status '+id)
  if(single(r))check(text(rowText('单内核编译'))==='Lean '+r.lean_version+' · lake build'&&text(rowText('占位证明'))==='未发现 sorry 或 admit','build evidence '+id)
  else check(text(rowText('核销审核'))===r.roles+' / 7'&&text(rowText('差分与变异'))===r.cases+' 轨迹 · '+r.mutants+' 变异 · '+r.mismatch+' 差异','evidence values '+id)
  if(r.summary)check(text(one('#node .fact'))===r.summary,'evidence summary '+id)
  const hashes=one('#node #hashes')
  check(hashes,'evidence digests '+id)
  one('summary',hashes).click()
  const codes=all('code',hashes).map(text)
  const modeHashes=single(r)?['environment','log']:['core_hash','run_hash','inputs','trace_hash','comparator_hash','check_hash']
  for(const key of ['id','subject_hash','report_hash','kernel_hash',...modeHashes])check(codes.includes(r[key]),'digest '+key+' '+id)
  if(!single(r))check(text(rowText('角色'))===r.reviews.map(w=>w.role).join(' · '),'roles '+id)
  if(r.parent_result)check(href(one('a',rowText('本次上游核销')))==='#result='+r.parent_result,'parent result '+id)
  if(r.prior){
   const prior=results.find(p=>p.subject_hash===r.prior&&p.claim===r.claim&&p.polarity==='ADMITTED')
   check(prior&&href(one('a',rowText('本次准入核销')))==='#result='+prior.id,'admission result '+id)
  }
  for(const key of ['run','candidate','baseline','spec','bindings','sources','obligations','admission','model',...(single(r)?[]:['vectors']),'evidence',...(r.polarity==='ADMITTED'?[]:['proof'])]){
   const link=anchors.find(a=>href(a)===r.links[key])
   check(link&&link.target==='_blank'&&link.relList.contains('noopener'),'link '+key+' '+id)
   if(key==='evidence')paths.push(href(link))
  }
 }
 return {tableIds,paths,filterChecks,decompositionChecks:checkedRoutes.size,graph:nodes.length,links:edges.length,tabs:tabs.length,leads:leads.length,strategyCards:published.length,leadCards:leadRows.length,claimDetails:selected.size,resultDetails:detailIds.length}
}
// Compare both viewport layouts with the public assessment rows. No form submission or extra requests.
async function inspectAssessments(d){
 const one=(s,e=document)=>e.querySelector(s),all=(s,e=document)=>Array.from(e.querySelectorAll(s))
 const text=e=>e?.textContent??''
 const check=(ok,where)=>{if(!ok)throw new Error('Assessment mismatch '+where)}
 const names={KEEP:'通过机器筛选',MERGE:'合并为引理',REDESIGN:'需补机制',DROP:'停止扩展'}
 const rows=Array.isArray(d.assessments)?d.assessments:[],panel=one('#decisionPanel')
 if(!panel&&!rows.length)return {assessed:0,shortlist:0,detailChecks:0}
 check(panel,'panel')
 const valid=new Map(),samples=new Map(),byResult=new Map(d.proofs.map(r=>[r.id,r]))
 const byClaim=new Map()
 for(const q of rows){
  if(!byClaim.has(q?.claim))byClaim.set(q?.claim,[])
  byClaim.get(q?.claim).push(q)
 }
 const expected=new Map()
 for(const n of d.nodes){
  const candidates=byClaim.get(n.id)||[],exact=candidates.filter(a=>a.spec_digest===n.spec_digest)
  const q=exact[0]
  const ok=q&&/^[a-f0-9]{64}$/.test(n.spec_digest)&&Object.hasOwn(names,q.grade)&&typeof q.reason==='string'&&q.reason.trim()&&
   exact.every(a=>['grade','question','reason','group'].every(k=>a[k]===q[k]&&(a[k]==null||typeof a[k]==='string')))
  if(ok){
   const pins=d.catalog.filter(c=>c.live&&c.id===n.id&&c.root===n.root&&c.spec_digest===q.spec_digest)
   check(pins.length===1&&/^[a-f0-9]{64}$/.test(pins[0].formation_digest),'formation binding '+n.id)
   valid.set(n.id,{...q,formation:pins[0].formation_digest})
  }
  const key=ok?q.grade:candidates.length?'stale':'missing'
  if(!samples.has(key))samples.set(key,n)
  if(!ok||q.grade!=='KEEP'||!['PROVED','REFUTED'].includes(n.stage))continue
  const r=byResult.get(n.result_id),a=byResult.get(n.admitted)
  if(![r,a].every(v=>v?.claim===n.id&&v.spec_digest===n.spec_digest&&v.active===1&&v.state==='CERTIFIED'&&
     !v.issues?.length&&(v.mode==='lake-build'?v.build===0&&v.no_sorry===1:v.roles===7&&v.mismatch===0)&&v.verified_at<=d.asof))continue
  const keyName=r.mode==='lake-build'?'environment':'core_hash'
  if(r.polarity!==n.stage||a.polarity!=='ADMITTED'||r.prior!==a.subject_hash||r[keyName]!==a[keyName]||r.baseline!==a.baseline)continue
  if(r.polarity==='REFUTED'&&r.mode!=='lake-build'&&!d.counterexamples.some(g=>g.origin===r.id&&g.claim===n.id&&g.trace_hash===r.trace_hash))continue
  expected.set(n.id,{r,q,n})
 }
 const cards=all('#decisionList article')
 check(panel.hidden===(expected.size===0)&&cards.length===expected.size&&text(one('#decisionCount'))===expected.size.toLocaleString('zh-CN')+' 项','count')
 for(const card of cards){
  const id=card.dataset.claim,v=expected.get(id)
  check(v&&expected.delete(id),'unexpected or duplicate result '+id)
  const {q,n,r}=v,a=one('h3 a',card)
  check(a?.hash==='#result='+r.id&&text(a)===(q.question||n.title)&&text(one('p',card))===q.reason&&
   text(one('.decisionMeta small',card))===(q.group??'')&&text(one('.label',card))===(r.polarity==='PROVED'?'已证明':'已证伪'),'shortlist '+id)
  check(card.scrollWidth<=card.clientWidth+1,'shortlist width '+id)
 }
 for(const n of samples.values()){
  const hash='#claim='+n.id
  if(location.hash!==hash){
   const done=new Promise(resolve=>window.addEventListener('hashchange',resolve,{once:true}))
   all('#map .node').find(e=>e.dataset.pick===n.id).dispatchEvent(new MouseEvent('click',{bubbles:true}))
   await done
  }
  const q=valid.get(n.id),boxes=all('#node #assessment'),e=boxes[0]
  check(location.hash===hash&&boxes.length===Number(!!q),'detail count '+n.id)
  if(q){
   const details=one('details',e)
   check(text(one('#assessmentTitle',e))==='命题形成依据'&&text(one('details code',e))===q.formation,'formation digest '+n.id)
   details.open=true
   check(e.dataset.grade===q.grade&&text(one('strong',e))===names[q.grade]&&text(one('.reason',e))===q.reason&&
    text(one('.question',e))===(q.question??'')&&text(one('.group',e))===(q.group??'')&&e.scrollWidth<=e.clientWidth+1,'detail '+n.id)
  }
  if(['PROVED','REFUTED'].includes(n.stage))check(text(one('#nodebadge'))===(n.stage==='PROVED'?'已证明':'已证伪'),'formal status '+n.id)
 }
 return {assessed:valid.size,shortlist:cards.length,detailChecks:samples.size}
}
function inspectWidth(expected,baseline){
 const map=document.querySelector('#map'),cards=Array.from(map.querySelectorAll('.node'))
 if(document.documentElement.scrollWidth>document.documentElement.clientWidth+1||cards.length!==expected)throw new Error('Viewport overflow or missing graph cards')
 if(innerWidth<=560&&map.scrollWidth>map.clientWidth+1)throw new Error('Phone graph horizontal overflow')
 const idle=document.querySelector('#emptyCatalog'),shown=e=>!!e?.getClientRects().length
 if(!expected){
  const link=document.querySelector('#formationGuide'),tabs=document.querySelector('#tabs')
  if(!shown(idle)||idle.querySelector('h3')?.textContent!=='多 Agent 自主研究目录已就绪'||
    !['没有活跃命题','研究建模','提出命题','敌对核验','受保护环境中重算证据'].every(k=>idle.textContent.includes(k))||
    !idle.textContent.includes(baseline.slice(0,10))||!shown(link)||!link.relList.contains('noopener')||
    link.href!=='https://github.com/lianyu19664/mechanism-research-workbench/blob/'+baseline+'/ops/FORMATION.md'||
    !document.querySelector('#live').textContent.includes('已就绪')||idle.scrollWidth>idle.clientWidth+1||tabs.scrollWidth>tabs.clientWidth+1||
    [map,document.querySelector('#findClaim'),document.querySelector('#detailPanel')].some(shown))
   throw new Error('Empty catalog readiness or layout mismatch')
 }else if(shown(idle))throw new Error('Unexpected empty catalog notice')
 for(const node of cards){
  const r=node.querySelector('rect').getBBox()
  const id=node.querySelector('.nodeID').getBBox(),state=node.querySelector('.state').getBBox()
  if(id.x+id.width>state.x-2)throw new Error('Overlapping identifier '+node.dataset.pick)
  for(const t of node.querySelectorAll('text')){
   const b=t.getBBox()
   if(b.x<4||b.x+b.width>r.width-4||b.y<0||b.y+b.height>r.height)throw new Error('Clipped label '+node.dataset.pick)
  }
 }
 return innerWidth
}
async function readEvidence(path){
 const response=await fetch(path,{method:'GET',cache:'no-store',credentials:'omit',redirect:'error',signal:AbortSignal.timeout(20000)})
 if(!response.ok)throw new Error('Evidence HTTP '+response.status)
 return response.json()
}

async function accept(allEvidence=false,preview=false){
 return chrome(async({version,evaluate,resize,paths,archive,allowedEvidence})=>{
  const base={target:site,browser:version}
  const initial=preview?await evaluate(readPreview):null
  const state=await bounded(evaluate(requestArchive),25000,'Archive control timeout')
  if(state==='NOT_READY')return {...base,status:'NOT_READY',reason:'No visible graph archive control',requests:paths.length}
  const d=await bounded(archive,5000,'Missing archive network body')
  snapshotCheck(d)
  if(initial){
   base.preview=checkPreview(initial,d)
   if(base.preview.status==='CHANGED')return {...base,status:'CHANGED'}
  }
  const all=[...d.proofs,...d.withdrawn]
  const samples=new Set()
  for(const polarity of new Set(d.proofs.map(p=>p.polarity))){
   const group=d.proofs.filter(r=>r.polarity===polarity)
   samples.add((group.find(r=>r.parent_result)||group[0]).id)
  }
  const past=d.historicalDecompositions?.[0]
  if(past){
   samples.add(past.admission)
   const final=d.proofs.find(r=>r.claim===past.claim&&r.baseline===past.baseline&&['PROVED','REFUTED'].includes(r.polarity))
   if(final)samples.add(final.id)
  }
  if(d.withdrawn.length)samples.add(d.withdrawn[0].id)
  if(initial){
   const old=d.runs.slice(45).find(r=>r.active===1&&r.result_id)
   if(old)samples.add(old.result_id)
  }
  const desktop=await evaluate(inspectWidth,d.nodes.length,d.baseline)
  const info=await bounded(evaluate(inspectDOM,d,[...samples]),25000,'DOM navigation timeout')
  const {tableIds,paths:detailPaths,...counts}=info
  must(isDeepStrictEqual(tableIds,all.map(p=>p.id)),'DOM result inventory disagrees with archive')
  must(isDeepStrictEqual(detailPaths,[...samples].map(id=>'/api/evidence/'+id)),'DOM evidence targets disagree')
  const quality=await bounded(evaluate(inspectAssessments,d),15000,'Assessment desktop timeout')
  await resize(390,844)
  const mobile=await evaluate(inspectWidth,d.nodes.length,d.baseline)
  must(isDeepStrictEqual(quality,await bounded(evaluate(inspectAssessments,d),15000,'Assessment mobile timeout')),'Assessment viewport difference')
  const byId=new Map(all.map(p=>[p.id,p]))
  const checks=allEvidence?tableIds.map(id=>'/api/evidence/'+id):detailPaths
  for(const path of checks)allowedEvidence.add(path)
  // Three simultaneous independent GETs at most. No retries and no polling.
  let next=0
  const transitions=[]
  async function read(){
   while(next<checks.length){
    const path=checks[next++]
    const id=path.split('/').at(-1),expected=byId.get(id)
    const doc=await evaluate(readEvidence,path)
    must(doc.schema==='evidence/1'&&doc.result?.id===id,'Evidence identity '+id)
    const actual=doc.result
    if(!isDeepStrictEqual(actual,expected)){
     const changed=[...new Set([...Object.keys(expected),...Object.keys(actual)])].filter(k=>!isDeepStrictEqual(expected[k],actual[k]))
     if(actual.active!==expected.active&&changed.every(k=>['active','state'].includes(k)))transitions.push(id)
     else throw new Error('Evidence mismatch '+id+' '+changed.join(','))
    }
   }
  }
  await Promise.all(Array.from({length:Math.min(checks.length,3)},()=>read()))
  must(paths.filter(p=>p===archivePath).length===1,'Expected one archive GET')
  must(checks.every(p=>paths.filter(q=>q===p).length===1),'Missing or repeated evidence GET')
  const summary={...base,asof:d.asof,baseline:d.baseline,desktop,mobile,quality,...counts,
   runs:d.runs.length,busy:d.counts.busy,unbound:d.runs.filter(r=>r.state==='QUEUED').length,
   verificationStage:d.runs.filter(r=>r.state==='RUNNING').length,pending:d.counts.pending,leases:d.queue.filter(q=>q.state==='LEASED').length,
   active:d.proofs.length,withdrawn:d.withdrawn.length,evidenceGETs:checks.length,checkedIds:checks.map(p=>p.split('/').at(-1))}
  if(!d.catalog.length){
   must(d.status==='COMPLETE'&&d.alignedClaims===0&&
    [d.errors,d.missing,d.nodes,d.links,d.assessments,d.budgets,d.queue,d.runs,d.tracking,d.digests,
     d.decompositions,d.historicalDecompositions,d.strategy.cards,d.strategy.leads,d.strategy.choices,
     all,d.counterexamples,d.withdrawnCases,d.replays].every(rows=>Array.isArray(rows)&&rows.length===0),
    'Inconsistent empty catalog')
   return {...summary,status:'PASS',coverage:'EMPTY_CATALOG',alignedClaims:0}
  }
  if(!checks.length){
   // A newly frozen catalog is allowed to be empty of evidence. Check all
   // identities and pending admissions; never count these as proof results.
   const claims=d.catalog.filter(c=>c.live),ids=new Set(claims.map(c=>c.id))
   const ready=all.length===0&&claims.length!==0&&d.nodes.length===claims.length&&
    ids.size===claims.length&&d.queue.length===claims.length&&quality.assessed===claims.length&&
    !d.strategy.cards.length&&!d.digests.length&&!d.runs.length&&claims.every(c=>
      d.nodes.some(n=>n.id===c.id&&n.root===c.root&&n.spec_digest===c.spec_digest&&
        !n.result_id&&!n.admitted&&d.queue.some(q=>q.claim===c.id&&q.phase==='ADMIT'&&
          ((n.stage==='READY'&&['QUEUED','DEPENDENCY'].includes(q.state))||
           (n.stage==='OPEN'&&n.reason==='BUDGET_CLOSED'&&q.state==='OPEN'&&
            d.budgets.some(b=>b.root===c.root&&!b.token_hold&&!b.cpu_hold&&
              (b.blocked||b.no_gain>=2||b.token_limit-b.tokens_spent<6000||
               b.cpu_limit-b.cpu_spent<7200||(b.hard_end!=null&&b.hard_end<d.asof+9600)))))))&&
      d.assessments.some(q=>q.claim===c.id&&q.spec_digest===c.spec_digest&&q.grade==='KEEP'))
   if(ready)return {...summary,status:'PASS',coverage:'UNADMITTED_CATALOG_ONLY',budgetClosed:d.nodes.filter(n=>n.reason==='BUDGET_CLOSED').length}
   return {...summary,status:'NOT_READY',reason:'The archive has no evidence records yet'}
  }
  if(transitions.length)return {...summary,status:'CHANGED',transitions}
  return {...summary,status:'PASS'}
 })
}

async function main(args){
 if(args.includes('--help')){
  console.log('node check-ui.mjs [--all-evidence] [--preview] [--local-empty]')
  return
 }
 must(args.every(a=>['--all-evidence','--preview','--local-empty'].includes(a)),'Unknown option. Run node check-ui.mjs --help')
 const report=await accept(args.includes('--all-evidence'),localEmpty||args.includes('--preview'))
 console.log(JSON.stringify(report))
 process.exitCode=report.status==='PASS'?0:2
}
main(process.argv.slice(2)).catch(e=>{
 console.log(JSON.stringify({status:'FAIL',reason:String(e.message).slice(0,280)}))
 process.exitCode=1
})
