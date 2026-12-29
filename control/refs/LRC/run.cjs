'use strict'
const assert = require('node:assert/strict')
const eventSignatures = [
  'FrontEndSnapshotUpdated(address,uint256,uint256)',
  'FrontEndStakeChanged(address,uint256,address)',
  'StabilityPoolLUSDBalanceUpdated(uint256)',
  'DepositSnapshotUpdated(address,uint256,uint256,uint256)',
  'UserDepositChanged(address,uint256)',
  'ETHGainWithdrawn(address,uint256,uint256)',
  'TroveIndexUpdated(address,uint256)',
  'TroveLiquidated(address,uint256,uint256,uint8)',
  'TroveUpdated(address,uint256,uint256,uint256,uint8)',
  'S_Updated(uint256,uint256)',
  'P_Updated(uint256)',
  'Liquidation(uint256,uint256,uint256,uint256)',
  'StabilityPoolETHBalanceUpdated(uint256)'
]
const config = {
  family:'LRC',folder:__dirname,entry:'RecoveryOrderRef',signature:'batch(uint256,uint256)',
  metadata:require('./sources.json'),compileSource:require('./reference.cjs').compileSource,
  timestamp:1700000000,width:19,eventSignatures,
  validate([i,h]) {
    assert.ok((i===1 || i===2) && h>=13500 && h<15900)
  },
  events(op,out,iface) {
    const events=op.logs.map(([addr,topics,data])=>{
      assert.equal(addr,op.to)
      const event=iface.parseLog({topics,data})
      assert.ok(event && eventSignatures.includes(event.signature))
      const encoded=iface.encodeEventLog(event.fragment,Array.from(event.args))
      assert.deepEqual(Array.from(encoded.topics),topics)
      assert.equal(encoded.data,data)
      return [event.name,...Array.from(event.args,x=>BigInt(x))]
    })
    const U=10n**18n, M=10n**15n
    const [first,second]=out[0]===1?[0x2001n,0x2002n]:[0x2002n,0x2001n]
    const obs=0x3001n, other=0x3002n
    const balance=BigInt(out[11])*U
    const ret=BigInt(out[15])*10n**9n+BigInt(out[16])
    const reward=BigInt(out[17])*M
    const product=BigInt(out[13])*10n**9n+BigInt(out[14])
    const expected=[]
    for (const [who,deposit,total] of [[obs,4000n,4000n],[other,8000n,12000n]]) {
      expected.push(
        ['FrontEndSnapshotUpdated',0n,U,0n],
        ['FrontEndStakeChanged',0n,total*U,who],
        ['StabilityPoolLUSDBalanceUpdated',total*U],
        ['DepositSnapshotUpdated',who,U,0n,0n],
        ['UserDepositChanged',who,deposit*U],
        ['ETHGainWithdrawn',who,0n,0n])
    }
    const liquidated=out[6]===1?[first,second]:[first]
    for (const [k,who] of liquidated.entries()) {
      const debt=who===0x2001n?3000n:6000n
      const index=k===0?BigInt(out[0]):1n
      expected.push(
        ['TroveIndexUpdated',k===0?0x2002n:second,index],
        ['TroveLiquidated',who,debt*U,(debt/3000n)*32835n*M,2n],
        ['TroveUpdated',who,0n,0n,0n,2n])
    }
    expected.push(
      ['S_Updated',BigInt(out[12])*U,0n],
      ['P_Updated',product],
      ['StabilityPoolLUSDBalanceUpdated',balance],
      ['Liquidation',BigInt(out[7])*U,BigInt(out[8])*M,BigInt(out[9])*M,BigInt(liquidated.length)*200n*U],
      ['FrontEndSnapshotUpdated',0n,product,0n],
      ['FrontEndStakeChanged',0n,8000n*product,obs],
      ['StabilityPoolLUSDBalanceUpdated',balance-ret],
      ['DepositSnapshotUpdated',obs,0n,0n,0n],
      ['UserDepositChanged',obs,0n],
      ['ETHGainWithdrawn',obs,reward,4000n*U-ret],
      ['StabilityPoolETHBalanceUpdated',BigInt(out[8])*M-reward])
    assert.deepEqual(events,expected)
  }
}
require('./engine.cjs').run(config).catch(e => {
  console.error(String(e.stack).slice(0,1650))
  process.exitCode = 1
})
