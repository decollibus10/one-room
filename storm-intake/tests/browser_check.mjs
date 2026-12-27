// Checks the phone script in one headless browser. Needs Node 22+ and Chrome or Chromium.
// Run: node tests/browser_check.mjs <path to chrome or chrome-headless-shell> [folder for pictures]
import { spawn, spawnSync } from 'node:child_process';
import { mkdtempSync, rmSync, writeFileSync } from 'node:fs';
import { tmpdir } from 'node:os';
import { dirname, join } from 'node:path';
import { fileURLToPath } from 'node:url';

const [chromePath, pictures] = process.argv.slice(2);
if (!chromePath) { console.error('Give the path to Chrome.'); process.exit(2); }
const root = join(dirname(fileURLToPath(import.meta.url)), '..');
const folder = mkdtempSync(join(tmpdir(), 'intake-browser-'));
const db = join(folder, 'intake.db');
const started = [];
const sleep = ms => new Promise(r => setTimeout(r, ms));
let passed = 0, failed = 0;
function check(name, ok, detail = '') {
  ok ? passed++ : failed++;
  console.log(`${ok ? 'PASS' : 'FAIL'}  ${name}${ok ? '' : '  ' + detail}`);
}
function start(cmd, args, stream, pattern) {
  const p = spawn(cmd, args, { stdio: ['ignore', 'pipe', 'pipe'] });
  started.push(p);
  return new Promise((resolve, reject) => {
    let text = '';
    p[stream].on('data', d => { text += d; const m = text.match(pattern); if (m) resolve(m[1]); });
    p.on('error', reject);
    p.on('exit', c => reject(new Error(`${cmd} stopped early (${c}) ${text}`)));
  });
}
const rows = () => {
  const out = spawnSync('python', [join(root, 'intake.py'), 'list', '--json', '--db', db], { encoding: 'utf8' });
  if (out.status) throw new Error(out.stderr);
  return out.stdout.trim().split('\n').filter(Boolean).map(l => JSON.parse(l));
};
const giveUp = setTimeout(() => { console.error('FAIL  took longer than 90 seconds'); stop(); process.exit(1); }, 90000);
function stop() { for (const p of started) { p.removeAllListeners('exit'); p.kill(); } }

try {
  const port = await start('python', [join(root, 'intake.py'), 'serve', '--port', '0', '--db', db],
    'stdout', /127\.0\.0\.1:(\d+)/);
  const ws = await start(chromePath, ['--headless', '--remote-debugging-port=0', '--no-first-run', '--disable-gpu',
    `--user-data-dir=${join(folder, 'profile')}`, 'about:blank'], 'stderr', /listening on (ws:\S+)/);
  const debug = new URL(ws).host;
  const tab = (await (await fetch(`http://${debug}/json/list`)).json()).find(t => t.type === 'page');
  const socket = new WebSocket(tab.webSocketDebuggerUrl);
  await new Promise(r => { socket.onopen = r; });
  let id = 0;
  const calls = new Map(), handlers = {}, problems = [];
  socket.onmessage = ({ data }) => {
    const m = JSON.parse(data);
    if (m.id) { const c = calls.get(m.id); calls.delete(m.id); m.error ? c[1](new Error(m.error.message)) : c[0](m.result); }
    else handlers[m.method]?.(m.params);
  };
  const cdp = (method, params = {}) => new Promise((a, b) => {
    calls.set(++id, [a, b]); socket.send(JSON.stringify({ id, method, params }));
  });
  const js = async code => {
    const r = await cdp('Runtime.evaluate', { expression: code, awaitPromise: true, returnByValue: true });
    if (r.exceptionDetails) throw new Error(r.exceptionDetails.exception?.description || r.exceptionDetails.text);
    return r.result.value;
  };
  const until = async (code, ms = 15000) => {
    for (const end = Date.now() + ms; Date.now() < end; await sleep(50)) {
      try { if (await js(code)) return true; } catch { /* the page is changing */ }
    }
    return false;
  };
  const open = async () => {
    await js('window.oldPage = 1');
    await cdp('Page.navigate', { url: `http://127.0.0.1:${port}/` });
    await until('!window.oldPage && document.readyState === "complete"');
  };
  const network = (offline, latency = 0, bytes = -1) => cdp('Network.emulateNetworkConditions',
    { offline, latency, downloadThroughput: bytes, uploadThroughput: bytes });
  const type = (name, phone) => js(`(() => { const f = document.getElementById('f').elements;
    f.urgency.value = 'urgent'; f.service.value = 'roof'; f.name.value = ${JSON.stringify(name)};
    f.phone.value = ${JSON.stringify(phone)}; f.address.value = '1 Example St, Marlboro'; f.consent.checked = true;
    document.getElementById('name').dispatchEvent(new Event('input', { bubbles: true })); })()`);
  const tap = () => js(`document.getElementById('go').click()`);
  const status = () => js(`document.getElementById('status')?.textContent || ''`);
  const picture = async name => {
    if (!pictures) return;
    const { data } = await cdp('Page.captureScreenshot', { captureBeyondViewport: true });
    writeFileSync(join(pictures, name + '.png'), Buffer.from(data, 'base64'));
  };

  handlers['Runtime.exceptionThrown'] = p => problems.push(p.exceptionDetails.text);
  handlers['Log.entryAdded'] = p => { if (/Content Security Policy/.test(p.entry.text)) problems.push(p.entry.text); };
  for (const domain of ['Page', 'Runtime', 'Network', 'Log']) await cdp(domain + '.enable');
  await cdp('Emulation.setDeviceMetricsOverride', { width: 360, height: 740, deviceScaleFactor: 1, mobile: true });

  await open();
  check('no sideways scrolling at 360 px', await js('document.documentElement.scrollWidth <= innerWidth'));
  const small = await js(`[...document.querySelectorAll('.pick, input[type=text], input[type=tel], textarea, #go, .sos a')]
    .filter(e => e.getBoundingClientRect().height < 44).map(e => e.id || e.className)`);
  check('tap targets are at least 44 px tall', small.length === 0, small.join());
  await picture('form');

  await type('Signal Lost', '732 555 0111');
  await network(true);
  await tap();
  await until(`document.getElementById('status').textContent.includes('NOT CONFIRMED YET')`);
  check('no signal: says NOT CONFIRMED YET and kept on this phone',
    /NOT CONFIRMED YET.*kept on this phone/.test(await status()), await status());
  await picture('no-signal');
  await network(false);
  check('signal back: sends by itself and shows the confirmation', await until(`!!document.getElementById('saved')`));
  await picture('saved');
  check('stored once', rows().filter(r => r.phone === '7325550111').length === 1);
  check('personal details are cleared from the phone', await js(`localStorage.getItem('storm-draft') === null`));

  await open();
  check('coming back later shows it was already sent', await js(`!document.getElementById('sent').hidden
    && document.getElementById('sentref').textContent.length === 9 && document.getElementById('name').value === ''`));

  let fake = true;
  handlers['Fetch.requestPaused'] = p => fake
    ? cdp('Fetch.fulfillRequest', { requestId: p.requestId, responseCode: 200, body: btoa('<main>Sign in to Wi-Fi</main>') })
    : cdp('Fetch.continueRequest', { requestId: p.requestId });
  await cdp('Fetch.enable', { patterns: [{ urlPattern: '*/request' }] });
  await type('Wifi Page', '732 555 0122');
  await tap();
  await until(`document.getElementById('status')?.textContent.includes('NOT CONFIRMED YET')`);
  check('a Wi-Fi sign-in page is not mistaken for success', /NOT CONFIRMED YET. We did not get a clear answer/.test(await status()));
  const before = await js(`document.getElementById('f').elements.request_id.value`);
  fake = false;
  await cdp('Fetch.disable');
  await open();
  check('reload brings back unsent answers with the same ID, and says so', await js(`document.getElementById('name').value === 'Wifi Page'
    && document.getElementById('f').elements.request_id.value === '${before}' && !document.getElementById('restored').hidden`));
  await tap();
  check('sending the kept answers works', await until(`!!document.getElementById('saved')`));

  await open();
  await type('Bad Phone', '123');
  await tap();
  check('a mistake is explained and gets focus', await until(`document.activeElement?.id === 'problem'
    && document.getElementById('problem').textContent.includes('10-digit')`));
  await js(`document.getElementById('phone').value = '732 555 0133'`);
  await tap();
  check('the fixed form sends', await until(`!!document.getElementById('saved')`));

  await open();
  await network(false, 400, 400 * 1024 / 8);
  let began = Date.now();
  await open();
  const load = Date.now() - began;
  await type('Slow Three G', '732 555 0144');
  began = Date.now();
  await tap();
  const sent = await until(`!!document.getElementById('saved')`);
  console.log(`      slow 3G (400 kbit/s, 400 ms delay, simulated): page ${load} ms, send ${Date.now() - began} ms`);
  check('works on simulated slow 3G in under 5 seconds each', sent && load < 5000 && Date.now() - began < 5000);
  await network(false);

  await cdp('Emulation.setScriptExecutionDisabled', { value: true });
  await open();
  await type('No Script', '732 555 0155');
  await tap();
  check('works with JavaScript off', await until(`!!document.getElementById('saved')`));

  const all = rows();
  check('every person is stored exactly once', all.length === 5 && new Set(all.map(r => r.phone)).size === 5,
    all.map(r => r.name).join());
  check('no script errors or blocked content', problems.length === 0, problems.join(' | '));
} catch (e) {
  check('the check ran to the end', false, e.stack);
} finally {
  clearTimeout(giveUp);
  stop();
  await sleep(500);
  try { rmSync(folder, { recursive: true, force: true, maxRetries: 5, retryDelay: 300 }); }
  catch (e) { console.log('Could not remove the temporary folder: ' + folder); }
}
console.log(`\n${passed} passed, ${failed} failed`);
process.exit(failed ? 1 : 0);
