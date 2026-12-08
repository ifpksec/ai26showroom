/**
 * 심사용 한 파일 앱 만들기: `vite build --base ./ --outDir dist-single` 결과의 JS·CSS를
 * index.html 안에 넣어 `dist-single/앱_바로보기.html` 하나로 만든다.
 * 서버 없이 더블클릭(file://)으로 열린다. 글꼴(Pretendard)만 인터넷에서 받고, 없으면 기본 글꼴로 보인다.
 */
import { readFileSync, writeFileSync, readdirSync } from 'node:fs'
import { join } from 'node:path'

const dir = 'dist-single'
let html = readFileSync(join(dir, 'index.html'), 'utf8')
const assets = join(dir, 'assets')
const files = readdirSync(assets)

// <script type="module" crossorigin src="./assets/index-xxx.js"></script> → 내용 그대로
html = html.replace(/<script type="module"[^>]*src="\.\/assets\/([^"]+\.js)"[^>]*><\/script>/g, (_, f) => {
  const js = readFileSync(join(assets, f), 'utf8').replace(/<\/script/gi, '<\\/script')
  return `<script type="module">\n${js}\n</script>`
})
// <link rel="stylesheet" crossorigin href="./assets/index-xxx.css"> → <style>
html = html.replace(/<link rel="stylesheet"[^>]*href="\.\/assets\/([^"]+\.css)"[^>]*>/g, (_, f) => {
  return `<style>\n${readFileSync(join(assets, f), 'utf8')}\n</style>`
})
// 파비콘은 data URI로
html = html.replace(/<link rel="icon"[^>]*href="\.\/favicon\.svg"[^>]*>/, () => {
  const svg = readFileSync(join(dir, 'favicon.svg'))
  return `<link rel="icon" type="image/svg+xml" href="data:image/svg+xml;base64,${svg.toString('base64')}" />`
})

const left = html.match(/\.\/assets\/[^"']+/g)
if (left) throw new Error('안에 넣지 못한 파일: ' + left.join(', '))
const out = join(dir, '앱_바로보기.html')
writeFileSync(out, html)
console.log(`${out} (${Math.round(Buffer.byteLength(html) / 1024)}KB, 넣은 파일 ${files.length}개)`)
