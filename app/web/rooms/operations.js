const states = [
  ['waiting', 'Needs you'],
  ['working', 'Working'],
  ['quiet', 'Gone quiet'],
  ['error', 'Failed'],
  ['done', 'Recently finished'],
];
const seats = ['Roomie', 'Product', 'Engineering', 'Quality and Release', 'Customer Support', 'Growth', 'Fleet Operations'];

export function top({h, act, run, live}) {
  const box = h('div', {'aria-live': 'polite'});
  const time = value => value ? new Date(value).toLocaleString() : 'Unknown';
  const show = (...children) => box.replaceChildren(...children);

  async function load() {
    show(h('p', {}, 'Checking the private fleet feed…'));
    try {
      const data = await run('status');
      if (!live()) return;
      if (data.error) {
        show(h('p', {}, data.error));
        return;
      }
      const rows = data.devices.flatMap(device => device.threads.map(thread => ({...thread, device: device.name})));
      show(
        h('p', {}, 'Fleet snapshot · ' + time(data.at)),
        h('section', {}, h('h3', {}, 'Devices'),
          ...data.devices.map(device => h('p', {}, device.name + ' · ' +
            (device.live ? (device.error ? 'Activity unavailable' : 'Reporting') :
              'No current report · last seen ' + time(device.seen))))),
        ...states.map(([id, label]) => {
          const entries = rows.filter(row => row.state === id);
          return h('section', {}, h('h3', {}, label + ' · ' + entries.length),
            ...entries.map(row => h('article', {}, h('div', {className: 'body'},
              h('b', {}, row.title || 'Untitled task'),
              h('small', {}, [row.device, row.project, row.why, 'Updated ' + time(row.last)].filter(Boolean).join(' · '))))));
        }),
        h('section', {}, h('h3', {}, 'Bot seats'),
          h('p', {}, seats.join(' · ')),
          h('p', {}, 'The fleet feed reports T3 Code threads by device. Seat assignments are unverified.')),
      );
    } catch {
      if (live()) show(h('p', {}, 'Could not load Operations. Try refreshing.'));
    }
  }

  void load();
  return h('div', {}, act('Refresh activity', load), box);
}
