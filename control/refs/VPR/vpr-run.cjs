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
const D = 365 * 86400
const Q = D / 4

function fixture(files, solc) {
  assert.equal(process.env.GITHUB_ACTIONS, 'true')
  assert.ok(solc.version().startsWith('0.6.12+commit.27d51765'))
  const compiler = fs.readFileSync(require.resolve('solc0612/soljson.js'))
  const pin = '3e1956c550ca48e289044c7c0bd892403081b4b5e17e77ce707c815ce6c4228f'
  assert.equal(sha(compiler), pin)
  files['solc0612/soljson.js'] = pin
  for (const name of ['VestFixture.sol', 'vpr-run.cjs', 'lead.json']) {
    files['VPR/' + name] = sha(file(name))
  }
  const sources = JSON.parse(file('../../sources.json').toString('utf8'))
  const records = sources.filter(s => /^VEST(0[1-9]|1[01])$/.test(s.id))
  assert.equal(new Set(records.map(s => s.id)).size, 11)
  assert.equal(records.length, 11)
  for (const s of records) {
    assert.match(s.locator, /^(?:contracts|test)\/[A-Za-z0-9_/]+\.(?:sol|js)$/)
    const bytes = file('../VEST/upstream/' + s.locator)
    assert.equal(bytes.length, s.bytes)
    assert.equal(sha(bytes), s.raw_sha256)
    if (s.id === 'VEST02') files['VEST/upstream/' + s.locator] = sha(bytes)
  }
  // The parent import callback records the ten Solidity hashes on actual import.
  return file('VestFixture.sol').toString('utf8')
}

function digits(x) {
  assert.ok(x >= 0n && x <= 100n * W)
  return [Number(x / 1000000000n), Number(x % 1000000000n)]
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

  return async ([tag, L]) => {
    assert.ok(Number.isInteger(tag) && tag >= 1 && tag <= 16)
    assert.ok(Number.isInteger(L) && L >= 200 && L <= 360)
    const size = BigInt(L) * (W / 10n)
    const n = 1 + (tag - 1) % 4
    const mode = Math.floor((tag - 1) / 4)
    let last = start
    async function act(t, kind) {
      const response = await call(f, C, t, 'checkpoint', [size, kind])
      assert.equal(response.ret, '0x')
      const after = await state(t, 1, 0)
      const amt = after[0] - last[0]
      assert.ok(amt > 0n && amt <= last[2])
      const left = last[2] - amt
      const logs = (kind === 0 || kind === 3)
        ? exits(amt, last[3], left, last[5]) : claims(amt)
      if (kind === 0) logs.push(...deposits(size, size * 10n))
      if (kind === 1) {
        const put = size - left
        assert.ok(put > 0n && last[5] === 10n * size)
        logs.push(event('Transfer', ZeroAddress, owner, put), event('Deposit', owner, put))
      }
      assert.deepEqual(response.logs, logs)
      assert.equal(after[8], kind === 3 ? 0n : START + BigInt(t))
      assert.equal(after[5], kind === 3 ? 0n : 10n * size)
      assert.equal(after[2], kind < 2 ? size : kind === 3 ? 0n : left)
      assert.equal(after[3], kind === 0 || kind === 3 ? 0n : last[3] + amt)
      last = after
      return after
    }
    const first = await act(Q, 0)
    assert.equal(first[0], 25n * W)
    const span = (D - Q) / n
    let at = Q
    for (let j = 1; j <= n; j++) {
      if (mode === 1) await act(at + 1, 2)
      at = Q + span * j - Number(j === n && mode !== 3)
      await act(at, mode === 2 ? (j === n ? 3 : 0) : j === n ? 2 : 1)
    }
    return [at, Number(first[6] / W), Number(last[5] / W), Number(last[0] >= 49n * W),
      ...digits(last[0]), ...digits(last[2]), ...digits(last[3]), ...digits(last[7])]
  }
}
module.exports = {fixture, executor}
