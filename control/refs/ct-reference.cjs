'use strict'
const assert = require('node:assert/strict')
const {id} = require('ethers')
const WAD = 10n ** 18n
const YEAR = 2102400n
const END = 1000000
const str = x => x.toString()
const units = x => {
  const n = Number(x)
  assert.ok(Number.isSafeInteger(n) && BigInt(n) === x)
  return n
}
const event = (contract, op, name) => {
  const found = op.logs.filter(l => l[0].toLowerCase() === str(contract.address).toLowerCase())
    .map(l => contract.iface.parseLog({topics:l[1],data:l[2]}))
    .filter(log => log && log.name === name)
  assert.equal(found.length,1)
  return found[0].args
}
async function init({A,B,C,deploy,call}) {
  assert.equal(process.env.GITHUB_ACTIONS,'true')
  const token = await deploy('AssetFixture',[str(A),str(B)])
  const ctrl = await deploy('ControllerFixture')
  const irm = await deploy('JumpRateModel',[0,50000000000n*YEAR,500000000000n*YEAR,8n*WAD/10n],'ct/JumpRateModel.sol')
  const ct = await deploy('CErc20Immutable',[str(token.address),str(ctrl.address),str(irm.address),WAD,'Fixture supply','cF',8,str(C)],'ct/CErc20Immutable.sol')
  const read = async (contract,t,f,args=[]) => (await call(contract,C,t,f,args)).out[0]
  const market = (t,f,args=[]) => read(ct,t,f,args)
  assert.equal(await market(0,'_setReserveFactor',[WAD/4n]),0n)
  for (const [who,n] of [[A,190000n],[B,810000n]]) {
    assert.equal((await call(token,who,0,'approve',[str(ct.address),n])).out[0],true)
    const mint = await call(ct,who,0,'mint',[n])
    assert.equal(mint.out[0],0n)
    assert.equal(event(ct,mint,'Mint')[2],n)
    assert.equal(await market(0,'balanceOf',[str(who)]),n)
    assert.equal(await read(token,0,'balanceOf',[str(who)]),0n)
  }
  assert.equal(await market(0,'totalSupply'),1000000n)
  assert.equal(await market(0,'getCash'),1000000n)
  assert.equal(await market(0,'reserveFactorMantissa'),WAD/4n)
  assert.equal(await market(0,'exchangeRateStored'),WAD)
  return async ([d,r]) => {
    assert.ok(Number.isInteger(d) && d >= 0 && d <= 810000)
    assert.ok(Number.isInteger(r) && r >= 0 && r < 190000)
    const b = BigInt(810000-d), q = BigInt(190000-r)
    const bor = await call(ct,C,0,'borrow',[b])
    assert.equal(bor.out[0],0n)
    assert.equal(bor.logs.length,2)
    const borrowed=event(ct,bor,'Borrow'),cashOut=event(token,bor,'Transfer')
    assert.equal(borrowed[0].toLowerCase(),str(C).toLowerCase())
    assert.deepEqual(Array.from(borrowed).slice(1),[b,b,b])
    assert.equal(cashOut[0].toLowerCase(),str(ct.address).toLowerCase())
    assert.equal(cashOut[1].toLowerCase(),str(C).toLowerCase())
    assert.equal(cashOut[2],b)
    const cash = await market(0,'getCash')
    assert.equal(cash,1000000n-b)
    assert.equal(await market(0,'totalBorrows'),b)
    assert.equal(await market(0,'totalReserves'),0n)
    const rate = await market(0,'borrowRatePerBlock')
    const quote = await market(0,'supplyRatePerBlock')
    const accrued = await call(ct,C,END,'accrueInterest')
    assert.equal(accrued.out[0],0n)
    const ev = event(ct,accrued,'AccrueInterest')
    const debt = await market(END,'totalBorrows')
    const reserves = await market(END,'totalReserves')
    const exchange = await market(END,'exchangeRateStored')
    const book = await market(END,'balanceOfUnderlying',[str(A)])
    assert.equal(ev[0],cash)
    assert.equal(ev[1],debt-b)
    assert.equal(ev[2],WAD+rate*BigInt(END))
    assert.equal(ev[3],debt)
    assert.equal(exchange,(cash+debt-reserves)*WAD/1000000n)
    assert.equal(reserves,(debt-b)/4n)
    assert.equal(exchange % (10n**12n),0n)
    assert.equal(book,exchange*190000n/WAD)
    const amount = exchange*q/WAD
    const red = await call(ct,A,END,'redeem',[q],true)
    const received = await read(token,END,'balanceOf',[str(A)])
    const shares = await market(END,'balanceOf',[str(A)])
    assert.equal(await market(END,'getCash'),cash-received)
    assert.equal(await market(END,'totalSupply'),810000n+shares)
    assert.equal(await read(token,END,'balanceOf',[str(C)]),b)
    assert.equal(await market(END,'balanceOf',[str(B)]),810000n)
    assert.equal(await market(END,'totalBorrows'),debt)
    assert.equal(await market(END,'totalReserves'),reserves)
    if (red.ok) {
      assert.ok(cash>=amount)
      assert.equal(red.out[0],0n)
      assert.equal(red.logs.length,3)
      const e = event(ct,red,'Redeem'), transfer = event(token,red,'Transfer')
      assert.equal(e[0].toLowerCase(),str(A).toLowerCase())
      assert.equal(e[1],received)
      assert.equal(e[2],q)
      assert.equal(transfer[0].toLowerCase(),str(ct.address).toLowerCase())
      assert.equal(transfer[1].toLowerCase(),str(A).toLowerCase())
      assert.equal(transfer[2],received)
      assert.equal(shares,190000n-q)
      assert.equal(received,amount)
    } else {
      assert.ok(cash<amount)
      assert.equal(red.ret,id('RedeemTransferOutNotPossible()').slice(0,10))
      assert.equal(red.logs.length,0)
      assert.equal(received,0n)
      assert.equal(shares,190000n)
    }
    return [cash,rate,quote,debt-b,reserves,exchange/(10n**12n),amount,BigInt(red.ok),received,shares].map(units)
  }
}
module.exports = {init}
