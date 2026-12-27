# Live site overlay

The live 1room.dev files `locked.js` and `public.js` are not in this repository. After a deploy is approved, keep the public lock behavior and add one invite check.

Public path, unchanged:

```js
say(`${room.title} is locked. It is not ready for the public yet.`);
```

Invite path for Shared Memory only:

```js
const locked = async () => {
  const room = LOCKED.find(r => location.hash === '#r/' + r.id);
  if (!room) return;
  if (room.id === 'memoryroom') {
    try {
      const response = await fetch('/api/status', {credentials: 'same-origin'});
      const state = await response.json();
      if (state.open) { location.href = '/room'; return; }
      location.hash = 'main';
      say(state.message || `${room.title} is locked. It is not ready for the public yet.`);
      return;
    } catch {
      location.hash = 'main';
      say('Shared Memory could not check access. Try again.');
      return;
    }
  }
  location.hash = 'main';
  say(`${room.title} is locked. It is not ready for the public yet.`);
};
```

The homepage CSP can stay `default-src 'self'; connect-src 'self'` if `/api/status` and `/room` are served on 1room.dev.
