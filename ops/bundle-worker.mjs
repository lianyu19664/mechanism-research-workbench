/** Single ES module for the named local imports in this Worker. No dependency resolution or network. */
import {readFileSync} from 'node:fs'
import {join,resolve} from 'node:path'
import {pathToFileURL} from 'node:url'

const marker = "/*HTML_BUNDLE*/''"
const read = path => readFileSync(path, 'utf8')
const imports = /^import\s*\{([\w,\s]+)\}\s*from\s*['"]\.\/(directions|strategy|archive-ack|value)\.mjs['"];?[ \t]*$/gm
const declarations = /^export ((?:async )?function|const) (\w+)/gm
const otherModuleSyntax = /^\s*(?:import\b|export\s+(?!default\b))/m
export function bundleWorker(dir,{deferHTML=false}={}) {
  const root = join(dir,'registry')
  const seen = new Set()
  let source = read(join(root,'worker.mjs')).replace(imports, (_,names,name) => {
    if (seen.has(name)) throw new Error('duplicate module ' + name)
    seen.add(name)
    const exports = new Set()
    const file = read(join(root, name+'.mjs')).replace(declarations,(_,kind,key) => {
      exports.add(key)
      return kind+' '+key
    })
    const keys = names.split(',').map(k=>k.trim()).filter(Boolean)
    if (!keys.length || keys.some(k=>!exports.has(k)) || otherModuleSyntax.test(file) || /^\s*export\b/m.test(file))
      throw new Error('unsupported local module ' + name)
    // Module-private helpers stay private, e.g. strategy.one and Worker.one.
    const pattern='{'+keys.join(',')+'}'
    return 'const '+pattern+' = (()=>{\n'+file+'\nreturn '+pattern+'\n})()'
  })
  if (seen.size !== 4 || otherModuleSyntax.test(source) ||
      source.split(marker).length !== 2 || source.split('export default ').length !== 2)
    throw new Error('expected exactly three local imports, a default Worker and one shell marker')
  if (deferHTML) return source
  const html = read(join(dir,'ui','index.html'))
  if (html.split('@@DATA@@').length !== 2 || !html.includes('@@NONCE@@'))
    throw new Error('missing or duplicate shell placeholders')
  // Callback replacement preserves literal dollar sequences in the browser script.
  return source.replace(marker,()=>JSON.stringify(html))
}
if(process.argv[1] && import.meta.url===pathToFileURL(resolve(process.argv[1])).href) {
  const [, ,dir,mode,...extra]=process.argv
  if (!dir || (mode && mode!=='--defer-html') || extra.length)
    throw new Error('usage: node bundle-worker.mjs source-directory [--defer-html] > out.mjs')
  process.stdout.write(bundleWorker(dir,{deferHTML:mode==='--defer-html'}))
}
