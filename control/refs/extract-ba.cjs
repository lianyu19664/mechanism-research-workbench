'use strict'
// Reads only the five pinned public sources or their caller-provided snapshots.
// With --fetch or --dir, stdout is the byte-for-byte reconstructed lock.
const fs = require('node:fs')
const path = require('node:path')
const crypto = require('node:crypto')
const assert = require('node:assert/strict')
const hash = value => crypto.createHash('sha256').update(value).digest('hex')
const read = name => fs.readFileSync(path.join(__dirname, name))
const document = read('BA.lock.json')
const digest = '2e780597d82580786f7e5b58c78ae071275baf30fe3494bc578406e4dd82055a'
assert.equal(hash(document), digest, 'BA source lock changed')
const lock = JSON.parse(document.toString('utf8'))
assert.deepEqual(lock.sources.map(s => s.id), ['BA03', 'BA04', 'BA05', 'BA06', 'BA07'])
const clause = (id, name) => lock.sources.find(s => s.id === id).excerpts.find(e => e[0] === name)[2]

// Called by the offline VM runner. No network or external environment input.
function fixture(files) {
  const bytes = read('BA.sol')
  assert.equal(hash(bytes), lock.fixture_sha256, 'BA fixture changed')
  const code = bytes.toString('utf8')
  assert.ok(code.includes('pragma solidity =' + lock.solc + ';'))
  const test = 'return ' + clause('BA05', 'floor') + ';'
  assert.equal(code.split(test).length, 2, 'BA comparison drift')
  files['BA.lock.json'] = digest
  files['BA.sol'] = hash(bytes)
  files['extract-ba.cjs'] = hash(read('extract-ba.cjs'))
  return code
}

async function reextract(mode, directory) {
  assert.ok((mode === '--fetch' && !directory) || (mode === '--dir' && directory),
            'usage: node extract-ba.cjs --fetch | --dir SOURCE_DIRECTORY')
  fixture({})
  const rebuilt = []
  for (const source of lock.sources) {
    let body
    if (mode === '--fetch') {
      const response = await fetch(source.url, {
        redirect: 'error',
        headers: { 'accept-encoding': 'identity' },
        signal: AbortSignal.timeout(30000)
      })
      assert.equal(response.status, 200, source.id + ' HTTP status')
      body = Buffer.from(await response.arrayBuffer())
    } else {
      const suffix = source.id === 'BA03' || source.id === 'BA04' ? '.html' : '.rs'
      body = fs.readFileSync(path.join(directory, source.id + suffix))
    }
    assert.equal(body.length, source.bytes, source.id + ' source size')
    assert.equal(hash(body), source.raw_sha256, source.id + ' source drift')
    const excerpts = source.excerpts.map(([name, offset, text]) => {
      const expected = Buffer.from(text, 'utf8')
      const raw = body.subarray(offset, offset + expected.length)
      assert.ok(raw.equals(expected), source.id + ' ' + name + ' extraction mismatch')
      return [name, offset, raw.toString('utf8')]
    })
    rebuilt.push({ ...source, bytes: body.length, raw_sha256: hash(body), excerpts })
  }
  assert.deepEqual(rebuilt, lock.sources)
  process.stdout.write(document)
}
module.exports = { fixture }
if (require.main === module) {
  reextract(...process.argv.slice(2)).catch(error => {
    console.error(error.message)
    process.exitCode = 1
  })
}
