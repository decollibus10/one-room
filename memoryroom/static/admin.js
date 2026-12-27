const status = document.getElementById('admin-status');
const body = document.getElementById('admin-body');
let token = '';

function say(text, kind) {
  status.hidden = !text;
  status.textContent = text || '';
  status.className = 'banner' + (kind ? ' ' + kind : '');
  status.setAttribute('role', kind === 'error' ? 'alert' : 'status');
}

async function api(path, options = {}) {
  let response;
  try {
    response = await fetch(path, {
      ...options,
      headers: {
        'X-Admin-Token': token,
        ...(options.body ? {'Content-Type': 'application/json'} : {}),
        ...(options.headers || {}),
      },
    });
  } catch {
    throw new Error('Admin could not reach the server. Try again.');
  }
  let data = {};
  try { data = await response.json(); } catch { data = {}; }
  if (!response.ok) throw new Error(data.error || 'Admin could not finish that request. Try again.');
  return data;
}

function drawInvites(invites) {
  const list = document.getElementById('invites');
  list.replaceChildren(...invites.map(invite => {
    const item = document.createElement('li');
    item.textContent = `${invite.name} · ${invite.token_id} · ${invite.revoked ? 'revoked' : 'active'} `;
    if (!invite.revoked) {
      const button = document.createElement('button');
      button.type = 'button';
      button.className = 'secondary';
      button.textContent = 'Revoke';
      button.onclick = async () => {
        try {
          const data = await api('/api/admin/revoke', {method: 'POST', body: JSON.stringify({token_id: invite.token_id})});
          say(data.message, 'ok');
          await refresh();
        } catch (error) { say(error.message, 'error'); }
      };
      item.append(button);
    }
    return item;
  }));
}

async function refresh() {
  const data = await api('/api/admin/state');
  drawInvites(data.invites || []);
  say(data.kill_switch ? 'Kill switch is on. Shared Memory is locked for every pilot.' : 'Kill switch is off. Valid invites can open Shared Memory.', data.kill_switch ? 'error' : 'ok');
}

document.getElementById('unlock').onclick = async () => {
  token = document.getElementById('admin-token').value.trim();
  try {
    await refresh();
    body.hidden = false;
  } catch (error) {
    body.hidden = true;
    say(error.message, 'error');
  }
};

document.getElementById('create').onclick = async () => {
  try {
    const data = await api('/api/admin/invites', {
      method: 'POST',
      body: JSON.stringify({name: document.getElementById('pilot-name').value}),
    });
    document.getElementById('new-invite').innerHTML = '';
    const p = document.getElementById('new-invite');
    p.textContent = 'Invite link (copy now): ' + data.invite_url;
    say('Invite created for ' + data.name + '.', 'ok');
    await refresh();
  } catch (error) { say(error.message, 'error'); }
};

document.getElementById('kill-on').onclick = async () => {
  try {
    const data = await api('/api/admin/kill', {method: 'POST', body: JSON.stringify({on: true})});
    say(data.message, 'error');
  } catch (error) { say(error.message, 'error'); }
};

document.getElementById('kill-off').onclick = async () => {
  try {
    const data = await api('/api/admin/kill', {method: 'POST', body: JSON.stringify({on: false})});
    say(data.message, 'ok');
  } catch (error) { say(error.message, 'error'); }
};
