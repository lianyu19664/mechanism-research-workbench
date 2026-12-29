'use strict'
const assert = require('node:assert/strict')
const fs = require('node:fs')
const {execFileSync} = require('node:child_process')
const {Address} = require('@ethereumjs/util')
const context = {selectors: {}, topics: {}}

function registerVault({contracts, files, sha}) {
  assert.equal(process.env.GITHUB_ACTIONS, 'true')
  const source = 'YRD01.vy'
  const hash = sha(fs.readFileSync(source))
  assert.equal(hash, '997806bdc213500dcdb3b92d442cdccaa4f02b311e09b04429f3411a18d69a72')
  files[source] = hash
  for (const file of ['yearn.cjs', 'YRD.sol', 'LICENSE.Yearn', 'package-lock.json',
                      '../toolchain/yrd/lock.json', '../toolchain/yrd/requirements.txt',
                      '../toolchain/yrd/bootstrap.txt', '../toolchain/yrd/install.sh']) {
    files[file] = sha(fs.readFileSync(file))
  }
  const config = fs.readFileSync(source, 'utf8').split('\n').slice(0, 3)
  assert.deepEqual(config, ['# @version 0.3.10', '#pragma evm-version paris', '#pragma optimize codesize'])
  const compiler = (...args) => execFileSync('vyper', args, {
    encoding: 'utf8', maxBuffer: 4194304, timeout: 120000
  }).trim()
  const version = compiler('--version')
  assert.match(version, /^0\.3\.10(?:\+|$)/)
  const abi = JSON.parse(compiler('-f', 'abi', source))
  files['VaultV3.abi'] = sha(JSON.stringify(abi))
  const code = compiler('-f', 'bytecode', source)
  assert.match(code, /^0x(?:[a-fA-F0-9]{2})+$/)
  contracts.contracts[source] = {
    VaultV3: {abi, evm: {bytecode: {object: code.slice(2)}}}
  }
  return version
}

async function yearn({deploy, call, why, tag, A, B, C}) {
  assert.equal(process.env.GITHUB_ACTIONS, 'true')
  const owner = tag(A)
  const unit = 1000000n
  const total = 2200n * unit
  const impl = await deploy('VaultV3', [], 'YRD01.vy')
  const factory = await deploy('YrdFactory')
  const token = await deploy('YrdAsset', [owner])
  const created = await call(factory,C,0,'create',[tag(impl.address),tag(token.address)])
  const vault = {address: Address.fromString(created.out[0]), iface: impl.iface}
  const v = tag(vault.address)
  const a = await deploy('YrdLeg',[tag(token.address),v])
  const b = await deploy('YrdLeg',[tag(token.address),v])
  const legA = tag(a.address), legB = tag(b.address)
  Object.assign(context, {implementation:tag(impl.address),factory:tag(factory.address),
                          token:tag(token.address),vault:v,legA,legB})
  for (const c of [impl,factory,token,a]) {
    c.iface.forEachFunction(f => { context.selectors[f.format('sighash')] = f.selector })
    c.iface.forEachEvent(e => { context.topics[e.format('sighash')] = e.topicHash })
  }
  const manage = async (name,args) => call(vault,C,0,name,args)
  await manage('set_role',[tag(C),1 + 64 + 128 + 256])
  await manage('set_deposit_limit(uint256,bool)',[total,false])
  await call(token,A,0,'approve',[v,total])
  const minted = await call(vault,A,0,'deposit',[total,owner])
  assert.equal(minted.out[0],total)
  for (const strategy of [legA,legB]) {
    await manage('add_strategy(address,bool)',[strategy,true])
    await manage('update_max_debt_for_strategy',[strategy,1000n * unit])
    const debt = await manage('update_debt(address,uint256,uint256)',[strategy,1000n * unit,0])
    assert.equal(debt.out[0],1000n * unit)
  }
  await call(a,C,0,'applyLoss',[tag(B)])
  const read = async (c,name,args=[]) => (await call(c,C,0,name,args)).out[0]
  const debt = async strategy => {
    const r = await call(vault,C,0,'strategies',[strategy])
    assert.equal(r.ret.length,258)
    return BigInt('0x' + r.ret.slice(130,194))
  }
  async function observe() {
    const shares = await read(vault,'balanceOf',[owner])
    const balance = await read(token,'balanceOf',[owner])
    const idle = await read(vault,'totalIdle')
    const da = await debt(legA)
    const db = await debt(legB)
    assert.equal(await read(token,'balanceOf',[v]),idle)
    assert.equal(await read(vault,'totalDebt'),da+db)
    assert.equal(await read(vault,'totalSupply'),shares)
    const cashA = await read(token,'balanceOf',[legA])
    const cashB = await read(token,'balanceOf',[legB])
    assert.equal(cashA * 10n, da * 9n)
    assert.equal(cashB,db)
    assert.equal(shares,idle + da + db)
    assert.equal(balance + idle + cashA + cashB,2100n * unit)
    return [total - shares,balance,idle,da,db]
  }
  for (const c of [token,vault,a,b]) assert.equal(await read(c,'decimals'),6n)
  assert.equal(await read(token,'totalSupply'),total)
  assert.equal(await read(token,'balanceOf',[tag(B)]),100n * unit)
  for (const c of [a,b]) assert.equal(await read(c,'balanceOf',[v]),1000n * unit)
  assert.equal(await read(vault,'use_default_queue'),false)
  assert.equal(await read(vault,'auto_allocate'),false)
  for (const hook of ['deposit_hook','withdraw_hook']) assert.equal(BigInt(await read(vault,hook)),0n)
  assert.equal(await read(vault,'profitMaxUnlockTime'),0n)
  assert.equal(await read(vault,'totalAssets'),total)
  assert.equal((await read(vault,'asset')).toLowerCase(),tag(token.address))
  assert.equal((await read(vault,'role_manager')).toLowerCase(),tag(C))
  assert.deepEqual(await observe(),[0n,0n,200n * unit,1000n * unit,1000n * unit])
  return async ([q,o]) => {
    assert.ok(Number.isSafeInteger(q) && q >= 0 && q <= 2201 && (o === 0 || o === 1))
    const shares = BigInt(q) * unit
    const queue = o ? [legB,legA] : [legA,legB]
    const r = await call(vault,A,0,'redeem(uint256,address,address,uint256,address[])',
                         [shares,owner,owner,500,queue],true)
    const state = await observe()
    let guard = 0
    if (r.ok) {
      assert.equal(state[0],shares)
      assert.equal(state[1],r.out[0])
      const events = r.logs.filter(([src]) => src.toLowerCase() === v)
        .map(([,topics,data]) => vault.iface.parseLog({topics,data}))
        .filter(e => e && e.name === 'Withdraw')
      assert.equal(events.length,1)
      const args = events[0].args
      for (let i=0; i<3; ++i) assert.equal(args[i].toLowerCase(),owner)
      assert.equal(args[3],state[1])
      assert.equal(args[4],state[0])
    } else {
      const reasons = ['too much loss','no shares to redeem','insufficient shares to redeem']
      guard = reasons.indexOf(why(r)) + 1
      assert.ok(guard > 0)
      assert.equal(r.logs.length,0)
      assert.deepEqual(state,[0n,0n,200n * unit,1000n * unit,1000n * unit])
    }
    return [guard,...state.map(Number)]
  }
}
module.exports = {registerVault,yearn,context}
