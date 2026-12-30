// How big is the finished page? The limits are entry 48 of docs/decisions.md. 1 KB is 1,000 bytes.
import { readdirSync, readFileSync } from 'node:fs'
import { extname, join } from 'node:path'
import { gzipSync } from 'node:zlib'

const LIMIT_JAVASCRIPT = 100
const LIMIT_ALL = 250
const COMPRESSED = ['.html', '.css', '.js', '.svg'] // the host compresses these on the way

let javascript = 0
let all = 0
for (const file of readdirSync('dist', { recursive: true, withFileTypes: true })) {
  if (!file.isFile()) continue
  const content = readFileSync(join(file.parentPath, file.name))
  const kind = extname(file.name)
  const kilobytes = (COMPRESSED.includes(kind) ? gzipSync(content).length : content.length) / 1000
  if (kind === '.js') javascript += kilobytes
  all += kilobytes
  console.log(`${kilobytes.toFixed(1).padStart(7)} KB  ${file.name}`)
}
console.log(`${javascript.toFixed(1).padStart(7)} KB  JavaScript, at most ${LIMIT_JAVASCRIPT}`)
console.log(`${all.toFixed(1).padStart(7)} KB  the whole first visit, at most ${LIMIT_ALL}`)
if (javascript === 0 || javascript > LIMIT_JAVASCRIPT || all > LIMIT_ALL) {
  console.log('The page is too big, or there is no page.')
  process.exit(1)
}
