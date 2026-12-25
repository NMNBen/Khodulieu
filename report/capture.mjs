// Chụp hình báo cáo từ dashboard đã dựng: node report/capture.mjs  (cần Node 22+ và Chrome hoặc Edge)
import { spawn } from 'node:child_process';
import { existsSync, mkdirSync, mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import path from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url)), out = path.join(here, 'figures');
const index = pathToFileURL(path.join(here, '..', 'dashboard', 'dist', 'index.html')).href;
const browser = ['C:/Program Files/Google/Chrome/Application/chrome.exe', 'C:/Program Files (x86)/Microsoft/Edge/Application/msedge.exe'].find(existsSync);
if (!browser) throw new Error('Không tìm thấy Chrome hoặc Edge');
const press = text => `[...document.querySelectorAll('main button')].find(b => b.textContent.startsWith('${text}')).click();`;
// [tên hình, trang, thao tác trước khi chụp, tiêu đề thẻ cần cắt (bỏ trống = cả trang), tiêu đề thẻ bắt đầu phần bỏ đi]
const SHOTS = [
  ['dash_overview', 'tong-quan', ''], ['dash_cash', 'dong-tien', ''], ['dash_customers', 'khach-hang', ''], ['dash_credit', 'tin-dung', ''], ['dash_ml', 'hoc-may', '', '', 'Tỷ lệ nợ xấu thực tế'],
  ['dash_olap', 'olap', press('Bắc Moravia')], ['star_transaction', 'kho-du-lieu', '', 'Lược đồ chòm sao'],
  ['star_month', 'kho-du-lieu', press('Snapshot tháng'), 'Lược đồ chòm sao'], ['star_journey', 'kho-du-lieu', press('Vòng đời'), 'Lược đồ chòm sao'],
  ['chart_monthly', 'tong-quan', '', 'Dòng tiền theo tháng'], ['chart_segments', 'khach-hang', '', 'Sở hữu sản phẩm'], ['chart_size', 'tin-dung', '', 'Tỷ lệ nợ xấu theo quy mô']
];
mkdirSync(out, { recursive: true });
const profile = mkdtempSync(path.join(tmpdir(), 'dw-shot-'));
const child = spawn(browser, ['--headless=new', '--remote-debugging-port=0', '--no-first-run', '--disable-gpu', `--user-data-dir=${profile}`, 'about:blank'], { stdio: ['ignore', 'ignore', 'pipe'] });
const address = await new Promise(done => { let text = ''; child.stderr.on('data', d => { text += d; const m = text.match(/ws:\/\/\S+/); if (m) done(m[0]); }); });
const socket = new WebSocket(address);
await new Promise(done => { socket.onopen = done; });
let id = 0; const waiting = new Map();
socket.onmessage = e => { const m = JSON.parse(e.data); if (m.id) { const [ok, fail] = waiting.get(m.id); waiting.delete(m.id); m.error ? fail(new Error(m.error.message)) : ok(m.result); } };
const send = (method, params = {}, sessionId) => new Promise((ok, fail) => { waiting.set(++id, [ok, fail]); socket.send(JSON.stringify({ id, method, params, sessionId })); });
const sleep = ms => new Promise(done => setTimeout(done, ms));

async function shoot([name, page, action, title, until]) {
  const { targetId } = await send('Target.createTarget', { url: 'about:blank' });
  const { sessionId: s } = await send('Target.attachToTarget', { targetId, flatten: true });
  const run = async expression => { const r = await send('Runtime.evaluate', { expression, returnByValue: true }, s); if (r.exceptionDetails) throw new Error(`${name}: ${r.exceptionDetails.exception?.description}`); return r.result.value; };
  await send('Emulation.setDeviceMetricsOverride', { width: 1280, height: 900, deviceScaleFactor: 2, mobile: false }, s);
  await send('Emulation.setEmulatedMedia', { features: [{ name: 'prefers-color-scheme', value: 'light' }] }, s);
  await send('Page.navigate', { url: `${index}#${page}` }, s);
  for (let i = 0; i < 80 && !await run("!!document.querySelector('main')?.children.length"); i++) await sleep(100);
  await run(`document.head.append(Object.assign(document.createElement('style'),{textContent:'.toggle{visibility:hidden}.card,.tile{box-shadow:none!important}.side{height:auto!important}'}));${action}`);
  await send('Page.captureScreenshot', { format: 'jpeg', quality: 1 }, s); await sleep(400); // buộc tab nền vẽ biểu đồ
  const clip = await run(title ? `(()=>{const r=[...document.querySelectorAll('.card')].find(c=>c.querySelector('h2')?.textContent.startsWith('${title}')).getBoundingClientRect();return{x:r.x+scrollX,y:r.y+scrollY,width:r.width,height:r.height,scale:1}})()`
    : '({x:0,y:0,width:1280,height:' + (until ? `[...document.querySelectorAll('.card')].find(c=>c.querySelector('h2')?.textContent.startsWith('${until}')).getBoundingClientRect().y+scrollY` : 'document.documentElement.scrollHeight') + ',scale:1})');
  const image = await send('Page.captureScreenshot', { format: 'png', captureBeyondViewport: true, clip }, s);
  writeFileSync(path.join(out, name + '.png'), Buffer.from(image.data, 'base64'));
  console.log(name, Math.round(clip.width) + 'x' + Math.round(clip.height));
}
try { await Promise.all(SHOTS.map(shoot)); } finally {
  child.kill(); await sleep(600);
  try { rmSync(profile, { recursive: true, force: true }); } catch { /* trình duyệt còn giữ tệp, bỏ qua */ }
  process.exit(process.exitCode);
}
