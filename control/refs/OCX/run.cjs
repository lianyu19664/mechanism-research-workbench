'use strict'
const assert = require('node:assert/strict')
const folder = require('node:path').resolve(__dirname, '..')
const config = {
  family:'OCX',folder,entry:'OptionBandsRef',signature:'settle(int256,int256)',
  metadata:require('./lock.json'),compileSource:require('./reference.cjs').optionBands,
  timestamp:1700000000,width:13,
  validate([h,l]) {
    const p = 16000000000 + h * 160000 + l
    assert.ok(-80000 <= l && l < 80000 && 100000000 <= p && p <= 30000000000)
    assert.equal(Math.floor((p - 15999920000) / 160000),h)
  }
}
require('./engine.cjs').run(config).catch(e => {
  console.error(String(e.stack).slice(0,1650))
  process.exitCode = 1
})
