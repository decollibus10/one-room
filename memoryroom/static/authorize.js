const params = new URLSearchParams(location.search);
for (const key of ['redirect_uri', 'state', 'code_challenge', 'code_challenge_method']) {
  document.getElementById(key).value = params.get(key) || (key === 'code_challenge_method' ? 'S256' : '');
}
if (!params.get('redirect_uri') || !params.get('code_challenge')) {
  const box = document.getElementById('oauth-status');
  box.hidden = false;
  box.textContent = 'This connection request is missing required OAuth fields. Start the connector again.';
}
