// Extra help for bad signal. Without this script the form still works as plain HTML.
(function () {
  if (!window.fetch || !window.DOMParser || !window.AbortController ||
      !window.URLSearchParams || !window.FormData || !window.crypto) return;
  var DRAFT = 'storm-draft', SENT = 'storm-sent', DAY = 864e5, MAX_TRIES = 15;
  var timer = 0, tries = 0, busy = false, onPhone = false;

  function $(id) { return document.getElementById(id); }
  function read(key) {
    try { return JSON.parse(localStorage.getItem(key)); } catch (e) { return null; }
  }
  function write(key, value) {
    try { localStorage.setItem(key, JSON.stringify(value)); return true; } catch (e) { return false; }
  }
  function forget(key) { try { localStorage.removeItem(key); } catch (e) {} }
  function newId() {
    var a = crypto.getRandomValues(new Uint8Array(16)), s = '';
    for (var i = 0; i < 16; i++) s += (a[i] + 256).toString(16).slice(1);
    return s;
  }
  function say(text, bad) {
    var s = $('status');
    if (!s) return;
    s.hidden = !text; s.textContent = text; s.className = bad ? 'note bad' : 'note';
  }
  function body() { return new URLSearchParams(new FormData($('f'))).toString(); }
  function keep() { if ($('f')) onPhone = write(DRAFT, { at: Date.now(), body: body() }); }
  function kept() {
    return onPhone ? 'Your answers are kept on this phone.' : 'Keep this page open so your answers are not lost.';
  }

  function fill(text) {
    new URLSearchParams(text).forEach(function (value, name) {
      var el = $('f').elements[name];
      if (!el) return;
      if (el.type === 'checkbox') el.checked = el.value === value; else el.value = value;
    });
  }

  function start() {
    var f = $('f'), sent = read(SENT), draft = read(DRAFT);
    if ($('saved')) forget(DRAFT);              // Confirmation page after a plain send.
    if (!f) return;
    if (f.getAttribute('data-filled')) return;  // The server gave the answers back.
    if (draft && Date.now() - draft.at < 3 * DAY) {
      fill(draft.body); onPhone = true;
      $('restored').hidden = false;
    } else {
      forget(DRAFT);
      f.elements.request_id.value = newId();    // Made on the phone, kept for every retry.
    }
    if (sent && Date.now() - sent.at < 2 * DAY) {
      $('sent').hidden = false; $('sentref').textContent = sent.ref;
    }
  }

  function show(html) {
    var next = new DOMParser().parseFromString(html, 'text/html').querySelector('main');
    document.querySelector('main').replaceWith(document.adoptNode(next));
    window.scrollTo(0, 0);
    var top = $('problem') || document.querySelector('h1');
    if (top) top.focus();
  }

  // Say NOT SENT only when we know. If the signal drops, the request may have arrived.
  function later(headline, why, atLeast) {
    tries++;
    if (tries >= MAX_TRIES) {
      tries = 0;
      say(headline + ' ' + why + ' ' + kept() + ' We stopped trying to save your battery. Tap Send to try again.', true);
      return;
    }
    // Wait longer each time, with a random part so phones do not all retry together.
    var wait = Math.max(atLeast || 0, Math.min(60, 3 * Math.pow(2, tries - 1)));
    wait = Math.ceil(wait * (1 + Math.random() / 2));
    say(headline + ' ' + why + ' ' + kept() + ' Trying again in about ' + wait + ' seconds. You can also tap Send.', true);
    timer = setTimeout(send, wait * 1000);
  }

  function send() {
    var f = $('f');
    clearTimeout(timer); timer = 0;
    if (busy || !f) return;
    if (!f.checkValidity()) { say('NOT SENT. Finish the form, then tap Send.', true); return; }
    busy = true; keep(); $('go').disabled = true;
    say('Sending. Please wait. ' + kept());
    var stop = new AbortController(), limit = setTimeout(function () { stop.abort(); }, 30000), reply;
    fetch(f.action, {
      method: 'POST', body: body(), signal: stop.signal, cache: 'no-store',
      headers: { 'Content-Type': 'application/x-www-form-urlencoded', 'X-Storm-Page': '1' }
    }).then(function (r) { reply = r; return r.text(); }).then(function (html) {
      // Wi-Fi sign-in pages can answer "200 OK". Trust only our own marker.
      var state = reply.headers.get('X-Storm-Intake');
      if (state === 'saved') {
        forget(DRAFT); tries = 0;
        write(SENT, { at: Date.now(), ref: reply.headers.get('X-Storm-Ref') });
        show(html);
      } else if (state === 'fix') {
        tries = 0; show(html);
      } else if (state === 'busy') {
        later('NOT SENT YET.', 'Too many people are sending right now.', Number(reply.headers.get('Retry-After')) || 0);
      } else if (state === 'failed') {
        later('NOT SENT YET.', 'Our system could not save it.', Number(reply.headers.get('Retry-After')) || 0);
      } else {
        later('NOT CONFIRMED YET.', 'We did not get a clear answer.');
      }
    }).catch(function () {
      later('NOT CONFIRMED YET.', 'The signal is weak or gone.');
    }).then(function () {
      clearTimeout(limit); busy = false;
      if ($('go')) $('go').disabled = false;
    });
  }

  document.addEventListener('submit', function (e) {
    if (e.target.id !== 'f') return;
    e.preventDefault(); tries = 0; send();
  });
  document.addEventListener('input', keep);
  document.addEventListener('change', keep);
  document.addEventListener('click', function (e) {
    if (e.target.id !== 'over') return;
    clearTimeout(timer); timer = 0; forget(DRAFT); location.assign('./');
  });
  window.addEventListener('online', function () {
    if (!timer) return;
    clearTimeout(timer); timer = setTimeout(send, Math.random() * 3000);
  });
  start();
})();
