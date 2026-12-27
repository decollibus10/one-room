const status = document.getElementById('room-status');
const body = document.getElementById('room-body');
const notesEl = document.getElementById('notes');

function say(text, kind) {
  status.hidden = !text;
  status.textContent = text || '';
  status.className = 'banner' + (kind ? ' ' + kind : '');
  status.setAttribute('role', kind === 'error' ? 'alert' : 'status');
}

async function api(path, options) {
  let response;
  try {
    response = await fetch(path, {credentials: 'same-origin', ...options});
  } catch {
    throw new Error('Shared Memory could not reach the server. Try again.');
  }
  let data = {};
  try { data = await response.json(); } catch { data = {}; }
  if (!response.ok) throw new Error(data.error || 'Shared Memory could not finish that request. Try again.');
  return data;
}

function drawNotes(notes) {
  notesEl.replaceChildren(...(notes.length ? notes.map(note => {
    const item = document.createElement('li');
    item.textContent = note.text;
    return item;
  }) : [Object.assign(document.createElement('li'), {textContent: 'No notes yet.'})]));
}

async function refresh(query) {
  const data = await api('/api/notes?q=' + encodeURIComponent(query || ''));
  drawNotes(data.notes || []);
}

async function start() {
  try {
    const state = await api('/api/status');
    if (!state.open) {
      body.hidden = true;
      say(state.message || 'Shared Memory is locked. It is not ready for the public yet.', 'error');
      return;
    }
    body.hidden = false;
    document.getElementById('pilot-name').textContent = 'Open for ' + state.pilot + '. Notes stay in this invite only.';
    document.getElementById('mcp-url').textContent = location.origin + '/mcp';
    say(state.message, 'ok');
    await refresh('');
  } catch (error) {
    body.hidden = true;
    say(error.message, 'error');
  }
}

document.getElementById('search-go').onclick = async () => {
  try {
    await refresh(document.getElementById('search').value);
    say('Search finished.', 'ok');
  } catch (error) { say(error.message, 'error'); }
};

document.getElementById('save-go').onclick = async () => {
  try {
    const text = document.getElementById('note').value;
    const data = await api('/api/notes', {
      method: 'POST',
      headers: {'Content-Type': 'application/json'},
      body: JSON.stringify({text, source: 'room'}),
    });
    document.getElementById('note').value = '';
    document.getElementById('search').value = '';
    say(data.message || 'Saved.', 'ok');
    await refresh('');
  } catch (error) { say(error.message, 'error'); }
};

await start();
