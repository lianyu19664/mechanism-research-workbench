'use strict'
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const {execFileSync} = require('node:child_process')
const {createHash} = require('node:crypto')
const {VM} = require('@ethereumjs/vm')
const {Common,Chain,Hardfork} = require('@ethereumjs/common')
const {Address,hexToBytes,bytesToHex} = require('@ethereumjs/util')
const {Block} = require('@ethereumjs/block')
const {Interface,ContractFactory,AbiCoder,id} = require('ethers')

assert.equal(process.env.GITHUB_ACTIONS, 'true')
assert.ok(process.getuid() > 0)
assert.equal(process.argv.length, 5)
const [family,input,output] = process.argv.slice(2)
assert.equal(family,'CJX')
const read = file => fs.readFileSync(path.join(__dirname, file))
const digest = b => createHash('sha256').update(b).digest('hex')
const U = 10n**6n, M = 10n**18n, T = 100000n
const MAX = (1n<<256n)-1n
const budget = 1100000n*U, initialCash = 250000n*U, pool = 200000n*U
// Synthetic clock. Only the relative block number feeds Compound.
const START = 1n
const common = new Common({chain:Chain.Mainnet, hardfork:Hardfork.Shanghai})
const address = n => Address.fromString('0x'+n.toString(16).padStart(40,'0'))
const [A,B,C] = [4097,4098,4099].map(address)
const tag = a => a.toString()
const files = {}, programs = {}, sources = {}, raw = []
const signatures = [
  '_setReserveFactor(uint256)','approve(address,uint256)','mint(uint256)','borrow(uint256)',
  'balanceOf(address)','allowance(address,address)','borrowBalanceStored(address)','totalBorrows()',
  'totalReserves()','borrowIndex()','accrualBlockNumber()','getCash()','borrowRatePerBlock()',
  'accrueInterest()','repayBorrow(uint256)','transfer(address,uint256)','reserveFactorMantissa()',
  'baseRatePerBlock()','multiplierPerBlock()','jumpMultiplierPerBlock()','kink()','totalSupply()'
]
const events = [
  'AccrueInterest(uint256,uint256,uint256,uint256)',
  'Transfer(address,address,uint256)','RepayBorrow(address,address,uint256,uint256,uint256)',
  'Borrow(address,uint256,uint256,uint256)','Mint(address,uint256,uint256)',
  'Approval(address,address,uint256)','NewComptroller(address,address)',
  'NewMarketInterestRateModel(address,address)','NewReserveFactor(uint256,uint256)',
  'NewInterestParams(uint256,uint256,uint256,uint256)'
]
const selectors = Object.fromEntries(signatures.map(k => [k, id(k).slice(0,10)]))
const topics = Object.fromEntries(events.map(k => [k, id(k)]))
assert.deepEqual({selectors,topics}, JSON.parse(read('abi.json')))
const lock = JSON.parse(read('solc-lock.json'))
const bin = path.join(process.env.RUNNER_TEMP,'cjx-solc-0.8.10')
// This runner is only selected by the controller's remote CJX job.
if (!fs.existsSync(bin)) {
  execFileSync('bash',[path.join(__dirname,'stage-solc.sh')],{timeout:420000})
}
assert.equal(digest(fs.readFileSync(bin)), 'c7effacf28b9d64495f81b75228fbf4266ac0ec87e8f1adc489ddd8a4dd06d89')
files['solc-linux-amd64'] = digest(fs.readFileSync(bin))
assert.equal(files['solc-linux-amd64'], lock.sha256)
for (const file of ['abi.json','anchors.json','solc-lock.json','cjx_ref.cjs','stage-solc.sh','sources.json']) {
  files[file] = digest(read(file))
}
files['package-lock.json'] = digest(read('../package-lock.json'))
const manifest = JSON.parse(read('sources.json'))
assert.equal(manifest.length, 11)
for (const entry of manifest) {
  const name = entry.filename
  assert.match(name,/^[A-Za-z0-9]+\.sol$/)
  const src = read('upstream/'+name)
  assert.equal(digest(src),entry.raw_sha256)
  assert.equal(src.length,entry.bytes)
  assert.ok(!sources[name])
  files[name] = digest(src)
  sources[name] = {content:src.toString('utf8')}
}
const fixture = read('CJX.sol')
sources['CJX.sol'] = {content:fixture.toString('utf8')}
const version = execFileSync(bin,['--version'],{encoding:'utf8',timeout:30000}).trim()
assert.ok(version.includes('0.8.10+commit.fc410830'))
const settings = {optimizer:{enabled:true,runs:200},evmVersion:'london',
  outputSelection:{'*':{'*':['abi','evm.bytecode.object','evm.deployedBytecode.object','evm.deployedBytecode.immutableReferences']}}}
const contracts = JSON.parse(execFileSync(bin,['--standard-json'],{
  input:JSON.stringify({language:'Solidity',sources,settings}),
  encoding:'utf8',timeout:120000,maxBuffer:16*1024*1024
}))
for (const err of contracts.errors || []) if (err.severity === 'error') throw Error(err.formattedMessage)
let vm, log = []
function block(t) {
  return Block.fromBlockData({header:{number:START+BigInt(t),timestamp:1n+12n*BigInt(t),
                                          gasLimit:30000000n}},{common})
}
async function invoke(target,who,t,data,action,mayFail=false) {
  const ctx = {caller:who,origin:who,block:block(t),gasLimit:18000000n,data:hexToBytes(data),value:0n}
  if (target) ctx.to = target
  const response = await vm.evm.runCall(ctx)
  const r = response.execResult
  const op = {action,who:tag(who),t,to:target ? tag(target) : 'CREATE',data,
    ok:!r.exceptionError,ret:bytesToHex(r.returnValue),gas:String(r.executionGasUsed),
    logs:(r.logs||[]).map(([addr,topics,body]) => [bytesToHex(addr),topics.map(a=>bytesToHex(a)),bytesToHex(body)])}
  if (!target && response.createdAddress) op.created = tag(response.createdAddress)
  log.push(op)
  if (!op.ok && !mayFail) throw Error(action+' '+String(r.exceptionError.error)+' '+op.ret.slice(0,160))
  return op
}
async function deploy(file,name,args) {
  const c = contracts.contracts[file][name]
  const init = c.evm.bytecode.object
  assert.ok(init.length > 0)
  programs[name] = {init:digest(Buffer.from(init,'hex')),runtime:digest(Buffer.from(c.evm.deployedBytecode.object,'hex'))}
  const builder = new ContractFactory(c.abi, '0x'+init)
  const tx = await builder.getDeployTransaction(...args)
  const op = await invoke(null,C,0,tx.data,'CREATE '+name)
  assert.ok(op.created)
  const runtime = Buffer.from(op.ret.slice(2),'hex')
  programs[name].deployed = digest(runtime)
  // Only the fixture policy embeds Solidity immutables. Check the complete
  // deployed code against the compiler template after clearing those words.
  const spans = Object.values(c.evm.deployedBytecode.immutableReferences || {})
  assert.equal(spans.length, name === 'CjxPolicy' ? 2 : 0)
  const addresses = []
  for (const refs of spans) {
    const encoded = new Set()
    for (const {start,length} of refs) {
      assert.ok(length === 32 && start >= 0 && start+length <= runtime.length)
      encoded.add(runtime.subarray(start,start+length).toString('hex'))
      runtime.fill(0,start,start+length)
    }
    assert.equal(encoded.size,1)
    addresses.push(...encoded)
  }
  if (spans.length) assert.deepEqual(addresses.sort(), [A,B].map(a=>tag(a).slice(2).padStart(64,'0')).sort())
  assert.equal(digest(runtime),programs[name].runtime)
  return {address:Address.fromString(op.created), iface:new Interface(c.abi)}
}
async function call(c,who,t,name,args=[],mayFail=false) {
  const data = c.iface.encodeFunctionData(name,args)
  const action = c.iface.getFunction(name).format('sighash')
  assert.equal(data.slice(0,10),selectors[action])
  const op = await invoke(c.address,who,t,data,action,mayFail)
  return {op, value:op.ok ? c.iface.decodeFunctionResult(name,op.ret)[0] : null}
}
function event(c,op,i,name) {
  const [src,topics,data] = op.logs[i]
  assert.equal(src,tag(c.address))
  const parsed = c.iface.parseLog({topics,data})
  assert.equal(parsed.name,name)
  return parsed.args
}
function rejection(op) {
  assert.equal(op.ok,false)
  assert.equal(op.logs.length,0)
  assert.equal(op.ret.slice(0,10),'0x08c379a0')
  const [why] = AbiCoder.defaultAbiCoder().decode(['string'],'0x'+op.ret.slice(10))
  assert.equal(why,'BUDGET')
}
function scaled(q, s=T) {
  assert.ok(q >= 0n && q%s === 0n && q/s < (1n<<53n))
  return Number(q/s)
}
async function initialize() {
  const token = await deploy('CJX.sol','CjxCash',[tag(A),tag(B)])
  const policy = await deploy('CJX.sol','CjxPolicy',[tag(A),tag(B)])
  const factor = 2102400n
  const irm = await deploy('JumpRateModel.sol','JumpRateModel',
    [20000000000n*factor,100000000000n*factor,8000000000000n*factor,8n*M/10n])
  const ct = await deploy('CErc20Immutable.sol','CErc20Immutable',
    [tag(token.address),tag(policy.address),tag(irm.address),M,'Checkpoint Cash','cCJX',6,tag(C)])
  const vault = tag(ct.address), user = tag(B)
  const read = async (c,t,name,args=[]) => (await call(c,C,t,name,args)).value
  assert.equal((await call(ct,C,0,'_setReserveFactor',[M/4n])).value,0n)
  assert.equal((await call(token,A,0,'approve',[vault,1250000n*U])).value,true)
  assert.equal((await call(ct,A,0,'mint',[1250000n*U])).value,0n)
  assert.equal((await call(ct,B,0,'borrow',[1000000n*U])).value,0n)
  assert.equal((await call(token,B,0,'approve',[vault,MAX])).value,true)
  for (const [contract,field,args,expected] of [
    [irm,'baseRatePerBlock',[],20000000000n],[irm,'multiplierPerBlock',[],100000000000n],
    [irm,'jumpMultiplierPerBlock',[],8000000000000n],[irm,'kink',[],8n*M/10n],
    [ct,'reserveFactorMantissa',[],M/4n],[ct,'borrowRatePerBlock',[],100000000000n],
    [ct,'balanceOf',[tag(A)],1250000n*U],[token,'balanceOf',[tag(A)],0n],
    [token,'totalSupply',[],1550000n*U]
  ]) assert.equal(await read(contract,0,field,args),expected)
  async function state(t) {
    const debt = await read(ct,t,'borrowBalanceStored',[user])
    const total = await read(ct,t,'totalBorrows')
    const reserve = await read(ct,t,'totalReserves')
    const index = await read(ct,t,'borrowIndex')
    const blockNo = await read(ct,t,'accrualBlockNumber')
    const wallet = await read(token,t,'balanceOf',[user])
    const cash = await read(token,t,'balanceOf',[vault])
    const cashView = await read(ct,t,'getCash')
    const outside = await read(token,t,'balanceOf',[tag(C)])
    const allowed = await read(token,t,'allowance',[user,vault])
    assert.equal(total,debt)
    assert.equal(cash,cashView)
    assert.equal(cash+outside+wallet,1550000n*U)
    assert.equal(allowed,MAX)
    assert.equal(blockNo,START+BigInt(t))
    if (debt !== 0n) assert.equal(debt*M,index*1000000n*U)
    return {debt,reserve,index,wallet,cash,outside}
  }
  assert.deepEqual(await state(0),{debt:1000000n*U,reserve:0n,index:M,wallet:budget,cash:initialCash,outside:pool})
  async function accrue(t,changed) {
    const {op,value} = await call(ct,C,t,'accrueInterest')
    assert.equal(value,0n)
    assert.equal(op.logs.length,Number(changed))
    if (changed) assert.equal(event(ct,op,0,'AccrueInterest')[0],initialCash)
  }
  async function repay(t,due) {
    const {op,value} = await call(ct,B,t,'repayBorrow',[MAX],true)
    if (!op.ok) {
      rejection(op)
      return false
    }
    assert.equal(value,0n)
    assert.equal(op.logs.length,2)
    const transfer = event(token,op,0,'Transfer')
    const record = event(ct,op,1,'RepayBorrow')
    assert.deepEqual([transfer[0].toLowerCase(),transfer[1].toLowerCase(),transfer[2]],[user,vault,due])
    assert.deepEqual([record[0].toLowerCase(),record[1].toLowerCase(),...record.slice(2)],[user,user,due,0n,0n])
    return true
  }
  async function topup(t,amount) {
    const {op,value} = await call(token,C,t,'transfer',[user,amount])
    assert.equal(value,true)
    assert.equal(op.logs.length,1)
    assert.equal(event(token,op,0,'Transfer')[2],amount)
  }
  return async pair => {
    assert.ok(Array.isArray(pair) && pair.length === 2 && pair.every(Number.isSafeInteger))
    const [n,m] = pair
    assert.ok(n >= 0 && n <= 10000 && (m === 0 || m === 1))
    const t = 400000+100*n
    if (m === 1) {
      await accrue(400000,true)
      assert.deepEqual(await state(400000),{debt:1040000n*U,reserve:10000n*U,index:104n*M/100n,
                                             wallet:budget,cash:initialCash,outside:pool})
    }
    const rate = await read(ct,t,'borrowRatePerBlock')
    await accrue(t,m === 0 || n > 0)
    await accrue(t,false)
    const before = await state(t)
    assert.equal(before.wallet,budget)
    const due = before.debt
    const ok = await repay(t,due)
    const first = await state(t)
    let last = first
    if (!ok) {
      assert.deepEqual(before,first)
      const gap = due-before.wallet
      assert.ok(gap > 1n && gap <= pool)
      await topup(t,gap-1n)
      assert.equal(await repay(t,due),false)
      assert.deepEqual(await state(t),{...before,wallet:due-1n,outside:pool-gap+1n})
      await topup(t,1n)
      assert.equal(await repay(t,due),true)
      last = await state(t)
    }
    assert.equal(last.debt,0n)
    assert.equal(last.reserve,before.reserve)
    assert.equal(last.index,before.index)
    assert.equal(last.cash,before.cash+due)
    return [scaled(rate,100000000000n),scaled(due),scaled(before.reserve),Number(!ok),
            scaled(before.wallet-first.wallet),scaled(first.debt),scaled(pool-last.outside),scaled(last.wallet)]
  }
}
async function main() {
  vm = await VM.create({common})
  const run = await initialize()
  const setup = log
  const rows = JSON.parse(fs.readFileSync(input,'utf8'))
  for (const row of rows) {
    log = []
    await vm.stateManager.checkpoint()
    try {
      raw.push({row,result:await run(row),log})
    } finally {
      await vm.stateManager.revert()
    }
  }
  fs.writeFileSync(output,JSON.stringify({compiler:version,fork:'shanghai',programs,files,
    source:digest(fixture),setup,selectors,topics,raw}))
}
main().catch(e=>{console.error(String(e.stack).slice(0,1800));process.exitCode=1})
