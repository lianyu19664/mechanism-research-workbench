'use strict'
// The parent runner owns compilation, calls, gas records and per-row checkpoints.
const assert = require('node:assert/strict')
const fs = require('node:fs')
const path = require('node:path')
const {createHash} = require('node:crypto')
const {Interface, ZeroAddress, getCreateAddress} = require('ethers')
const {Address, bytesToHex} = require('@ethereumjs/util')
const sha = data => createHash('sha256').update(data).digest('hex')
const file = name => fs.readFileSync(path.join(__dirname, name))
const GA = 'VEST/upstream/contracts/staking/Vester.sol'
const W = 10n ** 18n
const CENT = W / 100n
const D = 365 * 86400
const SLOT = D / 100

function fixture(files, solc) {
  assert.equal(process.env.GITHUB_ACTIONS, 'true')
  assert.ok(solc.version().startsWith('0.6.12+commit.27d51765'))
  const compiler = fs.readFileSync(require.resolve('solc0612/soljson.js'))
  const pin = '3e1956c550ca48e289044c7c0bd892403081b4b5e17e77ce707c815ce6c4228f'
  assert.equal(sha(compiler), pin)
  files['solc0612/soljson.js'] = pin
  for (const name of ['VestFixture.sol', 'vest-run.cjs', 'lead.json']) {
    files['VEST/' + name] = sha(file(name))
  }
  const sources = JSON.parse(file('../../sources.json').toString('utf8'))
  const records = sources.filter(s => /^VEST(0[1-9]|1[01])$/.test(s.id))
  assert.equal(new Set(records.map(s => s.id)).size, 11)
  assert.equal(records.length, 11)
  for (const s of records) {
    assert.match(s.locator, /^(?:contracts|test)\/[A-Za-z0-9_/]+\.(?:sol|js)$/)
    const bytes = file('upstream/' + s.locator)
    assert.equal(bytes.length, s.bytes)
    assert.equal(sha(bytes), s.raw_sha256)
    if (s.id === 'VEST02') files['VEST/upstream/' + s.locator] = sha(bytes)
  }
  // The parent import callback records the ten Solidity hashes on actual import.
  return file('VestFixture.sol').toString('utf8')
}

function scale(n, unit = CENT) {
  assert.ok(n >= 0n && n % unit === 0n && n / unit <= 10000n)
  return Number(n / unit)
}

async function executor({deploy, get, call, why, C, START, vm, log, programs}) {
  const f = await deploy('VestFixture')
  const owner = f.address.toString()
  assert.equal(owner, getCreateAddress({from: C.toString(), nonce: 0}).toLowerCase())
  const v = get('Vester', GA)
  const iface = new Interface(v.abi)
  const source = (await call(f, C, 0, 'v')).out[0].toLowerCase()
  assert.equal(source, getCreateAddress({from: owner, nonce: 4}).toLowerCase())
  const actual = bytesToHex(await vm.stateManager.getContractCode(Address.fromString(source)))
  assert.equal(actual, '0x' + v.evm.deployedBytecode.object)
  assert.equal(log[0].ret, '0x' + get('VestFixture').evm.deployedBytecode.object)
  programs.VesterRuntime = sha(actual.slice(2))
  programs.VestFixtureRuntime = sha(log[0].ret.slice(2))
  log[0].nested = {address: source, init: '0x' + v.evm.bytecode.object, runtime: actual}

  const event = (name, ...args) => {
    const e = iface.encodeEventLog(iface.getEvent(name), args)
    return [source, e.topics, e.data]
  }
  const deposits = (amount, locked) => [
    event('Transfer', ZeroAddress, owner, amount),
    event('PairTransfer', ZeroAddress, owner, locked),
    event('Deposit', owner, amount)
  ]
  const claims = amount => [
    event('Transfer', owner, ZeroAddress, amount),
    event('Claim', owner, amount)
  ]
  const exits = (amount, prior, balance, locked) => [
    ...claims(amount),
    event('PairTransfer', owner, ZeroAddress, locked),
    event('Transfer', owner, ZeroAddress, balance),
    event('Withdraw', owner, prior + amount, balance)
  ]
  async function state(at, acted, done) {
    const r = await call(f, C, at, 'readState')
    assert.deepEqual(r.logs, [])
    assert.equal(r.ret.length, 2 + 64 * 22)
    const a = Array.from(r.out[0])
    assert.equal(a.length, 22)
    assert.equal(a[1], a[2] + a[3])
    assert.equal(a[3], a[4])
    assert.equal(a[5] + a[6], 1000n * W)
    assert.equal(a[5], a[9])
    assert.equal(a[5], a[10])
    assert.equal(a[2], a[11])
    assert.equal(a[2], a[12])
    assert.equal(a[0] + a[13], 100n * W)
    assert.equal(a[0] + a[2] + a[7], 100n * W)
    assert.deepEqual(a.slice(14, 21), [
      BigInt(D), START, START + BigInt(at), BigInt(acted), BigInt(done), 100n * W, 1000n * W
    ])
    assert.equal(a[21] * a[19], a[2] * a[20])
    return a
  }

  const opened = await call(f, C, 0, 'start')
  assert.deepEqual(opened.logs, deposits(100n * W, 1000n * W))
  const start = await state(0, 0, 0)
  assert.deepEqual(start.slice(0, 9), [0n,100n*W,100n*W,0n,0n,1000n*W,0n,0n,START])

  return async ([t,z]) => {
    assert.ok(Number.isInteger(t) && 1 <= t && t <= 50)
    assert.ok(Number.isInteger(z) && 0 <= z && z <= 100)
    const at = t * SLOT
    const action = await call(f, C, at, 'checkpoint', [t,z], true)
    const m = await state(at, Number(action.ok), 0)
    if (!action.ok) {
      assert.equal(why(action), 'BALANCE')
      assert.deepEqual(action.logs, [])
      const restored = start.slice()
      restored[16] = START + BigInt(at)
      assert.deepEqual(m, restored)
    } else {
      assert.equal(action.ret, '0x')
      assert.equal(m[8], z === 100 ? 0n : START + BigInt(at))
      if (z === 0) {
        assert.deepEqual(action.logs, claims(m[0]))
        assert.equal(m[5], start[5])
        assert.ok(m[5] > m[21])
      } else {
        const events = exits(m[0], 0n, start[2]-m[0], start[5])
        if (z < 100) events.push(...deposits(m[2],m[5]))
        assert.deepEqual(action.logs, events)
        assert.equal(m[5], m[21])
        assert.equal(m[2], BigInt(100-z) * W)
      }
    }
    const closed = await call(f, C, D, 'finish')
    const n = await state(D, Number(action.ok), 1)
    const last = n[0] - m[0]
    assert.equal(closed.ret, '0x')
    assert.deepEqual(closed.logs, m[1] === 0n ? [] : exits(last, m[3], n[7]-m[7], m[5]))
    assert.deepEqual(n.slice(1,6), [0n,0n,0n,0n,0n])
    assert.equal(n[6], 1000n*W)
    assert.equal(n[8], 0n)
    return [
      Number(!action.ok), ...m.slice(0,5).map(n => scale(n)),
      scale(m[5], W), scale(m[6], W), scale(m[7]),
      scale(last), scale(n[0]), scale(n[7]), scale(n[6], W)
    ]
  }
}
module.exports = {fixture, executor}
