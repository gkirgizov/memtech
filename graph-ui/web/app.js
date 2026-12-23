'use strict';
const $ = (id) => document.getElementById(id);
const offline = document.documentElement.dataset.source === 'snapshot';
const memory = new Memory();
const world = $('world');
const panel = $('panel');
const content = $('content');
const camera = () => ({ x: 0, y: 0, zoom: 1, dx: 0, dy: 0 });
let cam = camera(),
  target = camera();
let renderer, focusId, stream, frame, lastTime, canvasKey;
let pendingRefresh = false;
let panelView = '',
  selectedKind = '',
  navigation = [],
  traveling = false,
  reduce = matchMedia('(prefers-reduced-motion: reduce)').matches;
let velocity = { x: 0, y: 0 },
  queryVersion = 0;
const pointers = new Map();
const button = (text, fn, cls = '') => {
  const b = document.createElement('button');
  b.className = cls;
  b.textContent = text;
  b.onclick = fn;
  return b;
};
function add(tag, text, cls = '', parent = content) {
  const el = document.createElement(tag);
  el.textContent = text;
  el.className = cls;
  parent.append(el);
  return el;
}
function tell(message = '') {
  $('notice').hidden = !message;
  $('notice').textContent = message;
}
function setStatus(message, cls = '') {
  $('status').textContent = message;
  $('status').className = cls;
}
function requestPaint() {
  if (!frame && !document.hidden && renderer) frame = requestAnimationFrame(paint);
}
function stopGlide() {
  velocity.x = velocity.y = 0;
}
function paint(now) {
  frame = 0;
  const dt = clamp(now - (lastTime || now - 16), 1, 40);
  lastTime = now;
  if (!pointers.size && !reduce) {
    target.x += velocity.x * dt;
    target.y += velocity.y * dt;
    velocity.x *= Math.exp(-dt / 215);
    velocity.y *= Math.exp(-dt / 215);
  }
  if (Math.hypot(velocity.x, velocity.y) < 0.012) stopGlide();
  let moving = !!(velocity.x || velocity.y);
  for (const prop in target) {
    const drift = prop === 'dx' || prop === 'dy';
    const a = reduce || (pointers.size && !drift) ? 1 : 1 - Math.exp(-dt / (drift ? 110 : 72));
    cam[prop] = mix(cam[prop], target[prop], a);
    const epsilon = prop === 'zoom' ? 0.0004 : 0.07;
    if (Math.abs(cam[prop] - target[prop]) < epsilon) cam[prop] = target[prop];
    else moving = true;
  }
  renderer.draw(cam);
  const pct = Math.round(cam.zoom * 100) + '%';
  if ($('percent').textContent !== pct) $('percent').textContent = pct;
  if (moving) requestPaint();
  else lastTime = 0;
}
function center() {
  stopGlide();
  target = camera();
  requestPaint();
}
function zoomAt(scale, x = innerWidth / 2, y = innerHeight * 0.458) {
  stopGlide();
  const z = clamp(target.zoom * scale, 0.45, 3.75);
  target.x = ((target.x - x + innerWidth * 0.5) * z) / target.zoom + x - innerWidth * 0.5;
  target.y = ((target.y - y + innerHeight * 0.458) * z) / target.zoom + y - innerHeight * 0.458;
  target.zoom = z;
  requestPaint();
}
function updateChrome() {
  $('totals').textContent = plural(memory.nodes.size, 'node') + '  ·  ' + plural(memory.links, 'link');
  const active = memory.nodes.get(focusId);
  const path = navigation.at(-1);
  $('path').hidden = !path;
  $('ancestor').textContent = path?.title || '';
  $('depth').replaceChildren();
  for (const kind of levels) {
    if (!memory.counts[kind]) continue;
    const level = button(capitalize(kind), () => browse(kind), 'level');
    level.style.setProperty('--tone', colors[kind]);
    level.classList.toggle('active', kind === active?.kind);
    if (active?.kind === kind) level.setAttribute('aria-current', 'true');
    level.title = 'Browse ' + plural(memory.counts[kind], kind);
    $('depth').append(level);
  }
  document.title = active ? active.title + ' · memtech' : 'memtech · Memory graph';
}
function install(key, refresh = false, restore = null) {
  const scene = memory.scene(key, renderer.mobile ? 6 : 12);
  focusId = scene.nodes[0]?.id;
  updateChrome();
  tell(
    focusId ? '' : 'No stored exchanges yet. This view will update when the service saves a session.',
  );
  // A live change outside the current neighborhood only changes the counters.
  const signature = JSON.stringify([
    scene.nodes.map((n) => [n.id, n.degree, n.title, n.preview, n.parent]),
    scene.edges,
  ]);
  if (refresh && signature === canvasKey) {
    // A shortcut outside this projection can change the highlighted path.
    renderer.scene.paths = scene.paths;
    if (renderer.hover > 0) requestPaint();
    return;
  }
  canvasKey = signature;
  renderer.setScene(scene);
  if (!refresh) {
    cam = restore || camera();
    target = { ...cam };
    stopGlide();
    renderer.draw(cam);
    $('percent').textContent = Math.round(cam.zoom * 100) + '%';
  } else requestPaint();
}
function ingest(delta) {
  memory.apply(delta);
  navigation = navigation.filter((n) => memory.nodes.has(n.id));
  if (traveling) {
    pendingRefresh = true;
    return;
  }
  const visibleChange =
    delta.reset ||
    !focusId ||
    renderer.scene.nodes.some(
      (n) => delta.nodes[n.id] || !memory.nodes.has(n.id) || memory.adj.get(n.id).size !== n.degree,
    );
  if (visibleChange || delta.unlinked?.length || delta.links.length) install(focusId, !!focusId);
  else updateChrome();
  if (
    panelView === 'detail' &&
    (delta.reset ||
      !focusId ||
      delta.nodes[focusId] ||
      Object.keys(delta.nodes).some((id) => memory.adj.get(focusId)?.has(id)) ||
      [...delta.links, ...delta.unlinked].some(([a, b]) => a === focusId || b === focusId))
  )
    detail();
  if (panelView === 'browse') results();
}

// The chosen point stays under the eye as the old plane dissolves. Reverse the
// camera move on return. Only the transient compositor layers have blur filters.
async function go(id, mode = 'push', restore = null) {
  if (traveling || !memory.nodes.has(id)) return;
  if (id === focusId && mode === 'push') {
    detail();
    return;
  }
  traveling = true;
  const old = focusId;
  closePanel();
  clearHover();
  stopGlide();
  cancelHold();
  pointers.clear();
  if (mode === 'push' && old)
    navigation.push({ id: old, title: memory.nodes.get(old).title, cam: { ...cam } });
  if (navigation.length > 120) navigation.shift();
  if (mode === 'home') navigation = [];
  const was = renderer.scene.nodes.findIndex((n) => n.id === id);
  const k = was * stride;
  const x = innerWidth / 2,
    y = innerHeight * 0.458;
  const vx = was < 0 ? 0 : renderer.points[k + 8] - x;
  const vy = was < 0 ? 0 : renderer.points[k + 9] - y;
  const previous = levels.indexOf(memory.nodes.get(old)?.kind);
  const incoming = levels.indexOf(memory.nodes.get(id)?.kind);
  const back = previous > incoming || (previous === incoming && mode !== 'push');
  const scale = back ? 0.71 : 1.72;
  const from = { transform: 'translate(0px,0px) scale(1)', opacity: 1, filter: 'blur(0px)' };
  const layer = $('world');
  layer.style.transformOrigin = '50% 45.8%';
  try {
    if (!reduce) {
      // The point and cloud bridge the two projections without simulating unseen nodes.
      const dx = clamp(vx, -x, x),
        dy = clamp(vy, -y, y);
      const duration = 575;
      const beacon = $('beacon');
      beacon.style.color = colors[memory.nodes.get(id).kind];
      beacon.animate(
        [
          { opacity: 0.8, transform: 'translate(' + dx + 'px,' + dy + 'px) scale(.62)' },
          { opacity: 0.58, transform: 'translate(0,0) scale(2.9)', filter: 'blur(12px)', offset: 0.43 },
          { opacity: 0, transform: 'translate(0,0) scale(1)', filter: 'blur(0px)' },
        ],
        { duration, easing: 'cubic-bezier(.31,.04,.23,1)' },
      );
      $('veil').animate(
        [
          { opacity: 0, transform: 'scale(' + (back ? 1.65 : 1) + ')' },
          { opacity: 0.91 * renderer.mist, offset: 0.37 },
          { opacity: 0, transform: 'scale(' + (back ? 1 : 1.65) + ')' },
        ],
        { duration },
      );
      await layer.animate(
        [
          from,
          {
            transform: 'translate(' + -vx * 0.6 + 'px,' + -vy * 0.6 + 'px) scale(' + scale + ')',
            opacity: 0.09,
            filter: 'blur(9px)',
          },
        ],
        { duration: 215, easing: 'cubic-bezier(.48,.02,.96,.6)' },
      ).finished;
    }
    install(id, false, restore);
    if (!reduce) {
      await layer.animate(
        [
          {
            transform:
              'translate(' + vx * 0.12 + 'px,' + vy * 0.12 + 'px) scale(' + (back ? 1.38 : 0.7) + ')',
            opacity: 0.12,
            filter: 'blur(9px)',
          },
          from,
        ],
        { duration: 360, easing: 'cubic-bezier(.1,.72,.23,1)' },
      ).finished;
    }
  } finally {
    traveling = false;
    // An SSE patch can arrive during either half of the flight.
    if (pendingRefresh) {
      pendingRefresh = false;
      install(focusId, true);
    }
  }
  if (memory.nodes.get(focusId)?.kind === 'message') detail();
}
function back() {
  if (traveling) return;
  if (panelView) closePanel();
  else if (navigation.length) {
    const prev = navigation.pop();
    go(prev.id, 'back', prev.cam);
  } else center();
}

function closePanel() {
  panel.hidden = true;
  panelView = '';
  content.replaceChildren();
  queryVersion++;
}
function openPanel(view) {
  clearHover();
  panelView = view;
  panel.hidden = false;
  content.replaceChildren();
  panel.scrollTop = 0;
  queryVersion++;
}
function row(n, hint = '') {
  const b = button('', () => go(n.id), 'row');
  const dot = add('i', '', 'dot', b);
  dot.style.setProperty('--tone', colors[n.kind]);
  add('span', n.kind === 'block' && n.preview ? n.preview : n.title, '', b);
  if (n.kind === 'block' && n.preview) hint = n.title;
  add('small', hint || capitalize(n.kind), '', b);
  return b;
}
function browse(kind = '') {
  openPanel('browse');
  selectedKind = kind;
  add('h2', kind ? capitalize(kind) + 's' : 'Search graph');
  const field = add('input', '');
  field.id = 'filter';
  field.type = 'search';
  field.placeholder = kind ? 'Filter ' + kind + 's' : 'Search titles and text';
  field.setAttribute('aria-label', field.placeholder);
  let timer;
  field.oninput = () => {
    queryVersion++;
    clearTimeout(timer);
    timer = setTimeout(results, offline ? 0 : 110);
  };
  field.onkeydown = (e) => {
    if (e.key === 'Enter') $('results')?.querySelector('.row')?.click();
    if (e.key === 'ArrowDown') $('results')?.querySelector('.row')?.focus();
  };
  add('div', '').id = 'results';
  results();
  if (!kind) field.focus();
}
async function results() {
  if (panelView !== 'browse') return;
  const id = ++queryVersion;
  const list = $('results');
  const q = $('filter').value.trim();
  try {
    const matches = await memory.search(q, selectedKind, offline);
    if (id !== queryVersion) return;
    list.replaceChildren();
    add(
      'h3',
      matches.length
        ? plural(matches.length, q ? 'match' : 'node').replace('matchs', 'matches')
        : 'No matches',
      '',
      list,
    );
    let offset = 0;
    function more() {
      list.querySelector('.more')?.remove();
      for (const n of matches.slice(offset, offset + 40)) list.append(row(n));
      offset += 40;
      if (offset < matches.length) list.append(button('Show more', more, 'more'));
    }
    more();
  } catch {
    if (id === queryVersion) add('p', 'Unable to load results. Check the connection.', '', list);
  }
}
async function detail() {
  if (!focusId) {
    closePanel();
    return;
  }
  const current = memory.nodes.get(focusId);
  const scroll = panelView === 'detail' ? panel.scrollTop : 0;
  openPanel('detail');
  const version = queryVersion;
  const meta = add(
    'div',
    capitalize(current.kind) + (current.date ? '  ·  ' + current.date : ''),
    'meta',
  );
  meta.style.setProperty('--tone', colors[current.kind]);
  add('h2', current.kind === 'message' ? 'Exchange' : current.preview || current.title);
  try {
    const info = offline ? current : await api('detail', { id: current.id });
    if (version !== queryVersion) return;
    const message = info.kind === 'message';
    if (message) {
      add('h3', 'Prompt');
      add('p', info.text);
      if (info.reply) {
        add('h3', 'Reply');
        add('p', info.reply);
      }
    }
    const adj = memory.adj.get(current.id);
    const buckets = new Map();
    for (const [id, rel] of adj) {
      const n = memory.nodes.get(id);
      const title =
        rel === 'provenance'
          ? n.kind === 'thread'
            ? 'Linked threads'
            : 'Source blocks'
          : rel === 'member'
            ? n.kind === 'theme'
              ? 'Themes'
              : 'Threads'
            : n.kind === 'block'
              ? 'Blocks'
              : n.kind === 'session'
                ? 'Session'
                : 'Messages';
      if (!buckets.has(title)) buckets.set(title, []);
      buckets.get(title).push(n);
    }
    for (const [title, items] of buckets) {
      add('h3', title + '  ·  ' + items.length);
      const section = add('div', '');
      let offset = 0;
      function more() {
        section.querySelector('.more')?.remove();
        for (const n of items.slice(offset, offset + 30)) section.append(row(n));
        offset += 30;
        if (items.length > offset) section.append(button('Show more', more, 'more'));
      }
      more();
    }
    if (info.text && info.kind === 'thread') {
      add('h3', 'Topic notes');
      add('p', info.text);
    }
    panel.scrollTop = scroll;
  } catch {
    if (version === queryVersion) add('p', 'Unable to load this node.');
  }
}
function settings() {
  if (panelView === 'settings') return closePanel();
  openPanel('settings');
  add('h2', 'View settings');
  function setting(text, type, value, apply) {
    const label = add('label', text),
      control = add('input', '', '', label);
    control.type = type;
    if (type === 'range') {
      control.min = 0;
      control.max = 100;
      control.value = value;
    } else control.checked = value;
    control.oninput = () => {
      apply(control);
      requestPaint();
    };
  }
  setting('Mist', 'range', renderer.mist * 100, (c) => (renderer.mist = c.value / 100));
  setting('Distant labels', 'checkbox', renderer.distant, (c) => (renderer.distant = c.checked));
  setting('Reduce motion', 'checkbox', reduce, (c) => {
    reduce = c.checked;
    target.dx = target.dy = 0;
    stopGlide();
  });
  add('h3', 'Navigation');
  add(
    'p',
    'Select a node to move into it. Select the center to read it and see every link. Use the level names to browse the whole graph.',
  );
  add(
    'p',
    'Hover or press and hold a distant node to trace a shortest path in coral. A hollow dot marks a step outside the current view.',
  );
  add('p', 'Drag to pan. Pinch or scroll to zoom. Use / to search, 0 to recenter, and Esc to go back.');
}

let gesture = null;
function cancelHold() {
  if (!gesture) return;
  clearTimeout(gesture.timer);
  if (gesture.preview) clearHover();
}
function clearHover() {
  if (!renderer) return;
  if (renderer.hover !== -1) {
    renderer.hover = -1;
    requestPaint();
  }
  world.classList.remove('pointing');
}
function hit(e) {
  const label = e.target.closest('[data-i]');
  return label ? Number(label.dataset.i) : renderer.hit(e.clientX, e.clientY, e.pointerType === 'touch');
}
function pinch() {
  const [a, b] = pointers.values();
  return { d: Math.max(5, Math.hypot(a.x - b.x, a.y - b.y)), x: (a.x + b.x) / 2, y: (a.y + b.y) / 2 };
}
world.onpointerdown = (e) => {
  if (!renderer || traveling || e.button !== 0 || pointers.size >= 2) return;
  if (panelView) {
    closePanel();
    return;
  }
  const i = hit(e);
  cancelHold();
  clearHover();
  stopGlide();
  world.setPointerCapture(e.pointerId);
  pointers.set(e.pointerId, { x: e.clientX, y: e.clientY });
  gesture = {
    id: renderer.scene.nodes[i]?.id,
    startX: e.clientX,
    startY: e.clientY,
    t: e.timeStamp,
    drag: pointers.size === 2,
  };
  if (gesture.drag) gesture.pinch = pinch();
  else if (i >= 0 && e.pointerType === 'touch') {
    gesture.timer = setTimeout(() => {
      if (renderer.scene.nodes[i]?.id !== gesture.id) return;
      gesture.preview = true;
      renderer.hover = i;
      requestPaint();
    }, 300);
  }
};
world.onpointermove = (e) => {
  if (!renderer || traveling) return;
  const x = e.clientX,
    y = e.clientY;
  if (!pointers.has(e.pointerId)) {
    if (e.pointerType === 'touch' || pointers.size || panelView) return;
    const next = hit(e);
    if (renderer.hover !== next) {
      renderer.hover = next;
      world.classList.toggle('pointing', next >= 0);
      requestPaint();
    }
    if (!reduce) {
      target.dx = (x / innerWidth - 0.5) * -26;
      target.dy = (y / innerHeight - 0.5) * -23;
      requestPaint();
    }
    return;
  }
  const prev = pointers.get(e.pointerId);
  if (!gesture.drag && Math.hypot(x - gesture.startX, y - gesture.startY) < 5) return;
  if (!gesture.drag) cancelHold();
  gesture.drag = true;
  world.classList.add('moving');
  pointers.set(e.pointerId, { x, y });
  if (pointers.size === 2) {
    const old = gesture.pinch,
      p = pinch();
    zoomAt(p.d / old.d, old.x, old.y);
    target.x += p.x - old.x;
    target.y += p.y - old.y;
    gesture.pinch = p;
  } else {
    const dt = Math.max(8, e.timeStamp - gesture.t);
    target.x += x - prev.x;
    target.y += y - prev.y;
    velocity.x = mix(velocity.x, clamp((x - prev.x) / dt, -2, 2), 0.55);
    velocity.y = mix(velocity.y, clamp((y - prev.y) / dt, -2, 2), 0.55);
  }
  gesture.t = e.timeStamp;
  requestPaint();
};
function finish(e) {
  if (!pointers.delete(e.pointerId)) return;
  if (pointers.size) return;
  world.classList.remove('moving');
  cancelHold();
  const tap = !gesture.drag && !gesture.preview && e.type === 'pointerup';
  if (e.timeStamp - gesture.t > 85 || e.type !== 'pointerup' || reduce) stopGlide();
  if (tap) {
    if (gesture.id) go(gesture.id);
  }
  gesture = null;
  requestPaint();
}
world.onpointerup = world.onpointercancel = world.onlostpointercapture = finish;
world.onpointerleave = () => {
  clearHover();
  target.dx = target.dy = 0;
  requestPaint();
};
world.onwheel = (e) => {
  e.preventDefault();
  if (traveling || !renderer) return;
  clearHover();
  const delta = e.deltaY * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? innerHeight : 1);
  zoomAt(Math.exp(-clamp(delta * (e.ctrlKey ? 0.011 : 0.00165), -0.52, 0.52)), e.clientX, e.clientY);
};
$('labels').onclick = (e) => {
  if (!e.detail && e.target.closest('[data-i]')) go(renderer.scene.nodes[hit(e)].id);
};
$('labels').onfocusin = (e) => {
  if (e.target.matches('button:focus-visible') && !pointers.size) {
    renderer.hover = Number(e.target.dataset.i);
    requestPaint();
  }
};
$('labels').onfocusout = clearHover;
$('options').onclick = () => renderer && settings();
$('dismiss').onclick = closePanel;
$('source').onclick = () => browse();
$('open-search').onclick = () => browse();
$('home').onclick = () => {
  if (focusId === memory.home) {
    navigation = [];
    closePanel();
    center();
    updateChrome();
  } else go(memory.home, 'home');
};
$('previous').onclick = back;
$('in').onclick = () => zoomAt(1.25);
$('out').onclick = () => zoomAt(0.8);
$('percent').onclick = () => zoomAt(1 / target.zoom);
$('center').onclick = center;
$('full').hidden = !document.fullscreenEnabled;
$('full').onclick = () =>
  document.fullscreenElement ? document.exitFullscreen() : document.documentElement.requestFullscreen();
window.onkeydown = (e) => {
  if (e.metaKey || e.ctrlKey || e.altKey || !renderer) return;
  if (e.key === 'Escape') {
    e.preventDefault();
    back();
    return;
  }
  if (e.target.tagName === 'INPUT') return;
  if (e.key === '/') {
    e.preventDefault();
    browse();
  }
  if (e.key === 'Backspace') {
    e.preventDefault();
    back();
  }
  if (e.key === '0') center();
  if (e.key === '+' || e.key === '=') zoomAt(1.25);
  if (e.key === '-') zoomAt(0.8);
  if (e.key === 'Enter' && e.target === document.body) detail();
  if (!panelView && ['ArrowLeft', 'ArrowRight', 'ArrowUp', 'ArrowDown'].includes(e.key)) {
    e.preventDefault();
    stopGlide();
    if (e.key === 'ArrowLeft') target.x += 88;
    if (e.key === 'ArrowRight') target.x -= 88;
    if (e.key === 'ArrowUp') target.y += 88;
    if (e.key === 'ArrowDown') target.y -= 88;
    requestPaint();
  }
};
window.onresize = () => {
  if (!renderer) return;
  const wasMobile = renderer.mobile;
  renderer.resize();
  if (wasMobile !== renderer.mobile) install(focusId, true);
  requestPaint();
};
function connect() {
  stream = new EventSource('/api/events');
  stream.onmessage = (e) => ingest(JSON.parse(e.data));
  stream.addEventListener('status', (e) =>
    e.data === 'live' ? setStatus('Live', 'live') : setStatus('Retrying', 'stale'),
  );
  stream.onerror = () => setStatus('Reconnecting', 'stale');
}
document.onvisibilitychange = () => {
  if (document.hidden) {
    stream?.close();
    cancelAnimationFrame(frame);
    frame = 0;
  } else {
    if (stream) connect();
    requestPaint();
  }
};
async function start() {
  const bytes = offline ? decode('wasm') : await (await fetch('/space.wasm')).arrayBuffer();
  const { instance } = await WebAssembly.instantiate(bytes);
  renderer = new Renderer(instance.exports);
  const info = offline ? { name: 'BEAM 1M' } : await api('info');
  $('dataset').textContent = info.name;
  if (info.live) {
    setStatus('Connecting');
    connect();
  } else {
    ingest(await (offline ? loadDemo() : api('index')));
    setStatus('Snapshot');
  }
}
start().catch((error) => {
  setStatus('Unavailable', 'stale');
  tell('The graph could not be loaded. ' + error.message);
});
