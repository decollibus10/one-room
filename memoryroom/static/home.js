import {LOCKED} from './locked.js';

const status = document.getElementById('home-status');
const grid = document.getElementById('locked-rooms');

function say(text, kind) {
  status.hidden = !text;
  status.textContent = text || '';
  status.className = 'banner' + (kind ? ' ' + kind : '');
  status.setAttribute('role', kind === 'error' ? 'alert' : 'status');
}

async function loadStatus() {
  try {
    const response = await fetch('/api/status', {credentials: 'same-origin'});
    const data = await response.json();
    if (!response.ok) throw new Error(data.error || 'Shared Memory could not check access. Try again.');
    return data;
  } catch (error) {
    say(error.message || 'Shared Memory could not check access. Try again.', 'error');
    return {open: false, message: error.message};
  }
}

function draw(state) {
  grid.replaceChildren(...LOCKED.map(room => {
    if (room.id === 'memoryroom' && state.open) {
      const link = document.createElement('a');
      link.href = '/room';
      link.className = 'open';
      link.dataset.locked = room.id;
      link.textContent = room.title;
      return link;
    }
    const tile = document.createElement('span');
    tile.dataset.locked = room.id;
    tile.textContent = '🔒 ' + room.title;
    tile.tabIndex = 0;
    tile.addEventListener('click', () => openLocked(room, state));
    tile.addEventListener('keydown', event => {
      if (event.key === 'Enter' || event.key === ' ') {
        event.preventDefault();
        openLocked(room, state);
      }
    });
    return tile;
  }));
}

function openLocked(room, state) {
  if (room.id === 'memoryroom' && state.kill_switch) {
    say(state.message || 'Shared Memory is locked. Pilot access is turned off.', 'error');
    return;
  }
  say(`${room.title} is locked. It is not ready for the public yet.`, 'error');
}

const params = new URLSearchParams(location.search);
if (params.get('locked') === 'memoryroom') {
  say('Shared Memory is locked. It is not ready for the public yet.', 'error');
}

const state = await loadStatus();
draw(state);
if (location.hash === '#r/memoryroom') {
  if (state.open) location.replace('/room');
  else say(state.message || 'Shared Memory is locked. It is not ready for the public yet.', 'error');
}
