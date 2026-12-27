const test = require('node:test');
const assert = require('node:assert/strict');
const vm = require('node:vm');
const {readFileSync} = require('node:fs');
const {IDBFactory} = require('fake-indexeddb');

const html = readFileSync(__dirname + '/index.html', 'utf8');
const script = new vm.Script(html.match(/<script>([\s\S]+?)<\/script>/)[1]);

// Exercise the shipped script with a minimal DOM and independent tab contexts.
async function tab(indexedDB = new IDBFactory(), protocol = 'file:') {
  const el = {};
  for (const [, id] of html.matchAll(/id="(\w+)"/g)) el[id] = {};
  el.intake.reset = () => { el.phone.value = ''; };
  const context = vm.createContext({
    document: {getElementById: id => el[id]}, location: {protocol}, indexedDB,
    confirm: () => true
  });
  function change(action) {
    return new Promise(resolve => {
      Object.defineProperty(el.status, 'textContent', {configurable: true, set: resolve});
      action();
    });
  }
  const status = await change(() => script.runInContext(context));
  function save(phone = '2015550100', trade = 'Tree', zip = '07001') {
    el.phone.value = phone;
    el.trade.value = trade;
    el.zip.value = zip;
    return change(() => el.intake.onsubmit({preventDefault() {}}));
  }
  return {el, status, save, click: id => change(el[id].onclick),
    close: () => vm.runInContext('db.close()', context)};
}

test('single offline file stays below 8 KiB and blocks network and form actions', () => {
  assert.ok(Buffer.byteLength(html) < 8192);
  assert.match(html, /default-src 'none'/);
  assert.match(html, /form-action 'none'/);
  assert.doesNotMatch(html, /\b(src|href|action)\s*=|fetch\(|XMLHttpRequest/i);
  assert.match(html, /pattern="\[0-9\]\{5\}"/);
});

test('hosted page or unavailable storage disables intake', async () => {
  for (const t of [await tab(null), await tab(new IDBFactory(), 'https:')]) {
    assert.match(t.status, /unavailable/);
    assert.equal(t.el.save.disabled, true);
    assert.equal(t.el.review.disabled, true);
  }
});

test('concurrent formatted retries produce exactly one pending record', async () => {
  const storage = new IDBFactory();
  const a = await tab(storage), b = await tab(storage);
  const outcomes = await Promise.all([a.save('+1 (201) 555-0100'), b.save()]);
  assert.deepEqual(outcomes.map(s => s.split(' ')[0]).sort(), ['Already', 'Saved']);
  await a.click('review');
  assert.equal(a.el.details.textContent, 'Tree · 07001 · 2015550100');
  await a.click('done');
  assert.equal(a.el.details.textContent, '');
  assert.match(await b.click('review'), /No pending/);
});

test('different services and ZIPs survive reopen in FIFO order', async () => {
  const storage = new IDBFactory();
  const a = await tab(storage);
  for (const fields of [[], [undefined, 'HVAC'], [undefined, 'Tree', '07002']]) {
    assert.match(await a.save(...fields), /Saved on this device only/);
  }
  a.close();
  const b = await tab(storage);
  for (const expected of ['Tree · 07001', 'HVAC · 07001', 'Tree · 07002']) {
    await b.click('review');
    assert.equal(b.el.details.textContent, expected + ' · 2015550100');
    await b.click('done');
  }
  assert.match(await b.click('review'), /No pending/);
});

test('pending writes disable repeat submissions and preserve newer input', async () => {
  const a = await tab();
  const commit = a.save();
  assert.equal(a.el.save.disabled, true);
  a.el.phone.value = '2015550101';
  await commit;
  assert.equal(a.el.phone.value, '2015550101');
  assert.equal(a.el.save.disabled, false);
});

test('invalid numbers and failed writes never acknowledge a save', async () => {
  const a = await tab();
  a.el.phone.focus = () => {};
  assert.match(await a.save('123'), /10-digit/);
  assert.match(await a.click('review'), /No pending/);
  a.close();
  assert.match(await a.save(), /try again/);
  assert.equal(a.el.phone.value, '2015550100');
});
