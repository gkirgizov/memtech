const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const read = (file) => fs.readFileSync(path.join(__dirname, '../../src/memtech/memory/graph_web', file));
const { Memory, Atlas, Renderer, edgePoint, linkAt, evidenceLabel, stride } = vm.runInNewContext(
  ['model.js', 'render.js', 'force.js', 'atlas.js'].map(read).join('\n') +
    '\n({Memory,Atlas,Renderer,edgePoint,linkAt,evidenceLabel,stride})',
);
const wasm = new WebAssembly.Module(read('space.wasm'));
const camera = { x: 0, y: 0, zoom: 1 };
const node = (kind) => ({ kind, title: kind });
function fixture() {
  const graph = new Memory();
  graph.apply({
    nodes: {
      a: node('shelf'),
      b: node('shelf'),
      orphan: node('shelf'),
      x: node('book'),
      y: node('book'),
      z: node('page'),
    },
    links: [
      ['a', 'x', 'contains'],
      ['b', 'y', 'contains'],
      ['x', 'z', 'cites'],
      ['y', 'z', 'cites'],
    ],
    schema: { anchor: 'page', levels: { shelf: { plural: 'Shelves' } } },
  });
  return graph;
}
const sceneAt = (atlas, kind, cam = camera) => atlas.scene(kind, cam, 1250, 800);
const position = (scene, id) => {
  const p = scene.nodes.find((n) => n.id === id);
  return [p.u, p.v];
};

test('surviving locations are stable across projections, insertion, reparenting and removal', () => {
  const graph = fixture(),
    atlas = new Atlas(graph, wasm);
  const first = sceneAt(atlas, 'shelf');
  assert.equal(first.count, 3);
  assert.equal(first.edges.length, 1);
  assert.equal(evidenceLabel(first.projection, first.edges[0]), '1 shared page · 100% overlap');
  const books = sceneAt(atlas, 'book');
  assert.deepEqual(position(first, 'x'), position(books, 'x'));
  assert.deepEqual(position(first, 'a'), position(books, 'a'));
  graph.apply({
    nodes: { c: node('section') },
    unlinked: [['a', 'x']],
    links: [
      ['a', 'c', 'contains'],
      ['c', 'x', 'contains'],
    ],
  });
  const inserted = sceneAt(atlas, 'section');
  assert.deepEqual(position(inserted, 'x'), position(first, 'x'));
  assert.equal(sceneAt(atlas, 'shelf').edges[0].count, 1);
  graph.apply({ nodes: {}, removed: ['c', 'orphan'], links: [['b', 'x', 'contains']] });
  assert.equal(sceneAt(atlas, 'shelf').edges.length, 0);
  assert.deepEqual(position(sceneAt(atlas, 'book'), 'x'), position(first, 'x'));
  assert.equal(atlas.positions.has('c'), false);
  assert.equal(graph.links, 4);
});

function renderer(w = 1250, h = 800) {
  const k = new WebAssembly.Instance(wasm).exports;
  const base = k.memory.grow(2) * 65536;
  return Object.assign(Object.create(Renderer.prototype), {
    w,
    h,
    mobile: w <= 760,
    hover: -1,
    base,
    k,
    points: new Float32Array(k.memory.buffer, base, 1700 * stride),
    tags: new Map(),
    measure: () => {},
  });
}

test('the same picker and keyboard traversal reach every visible depth in focus and level scenes', () => {
  const graph = fixture(),
    atlas = new Atlas(graph, wasm);
  for (const [w, h] of [
    [390, 844],
    [1250, 800],
  ]) {
    const r = renderer(w, h);
    for (const scene of [
      graph.scene('a'),
      ...graph.levels.map((kind) => atlas.scene(kind, camera, w, h)),
    ]) {
      r.scene = scene;
      r.place();
      r.k.project(r.base, scene.nodes.length, w, h, 0, 0, 1, 0, 0);
      const visible = [];
      for (const [i, n] of scene.nodes.entries()) {
        const x = r.points[i * stride + 8],
          y = r.points[i * stride + 9];
        if (x < 0 || y < 0 || x >= w || y >= h) continue;
        visible.push(i);
        for (const touch of [false, true]) assert.equal(r.hit(x, y, touch), i, n.id);
      }
      if (scene.level) {
        assert.ok(visible.some((i) => i >= scene.count));
        for (const { i, j } of scene.context) assert.ok(r.adjacent[j].has(i));
      }
      for (const step of [1, -1]) {
        r.hover = -1;
        const sequence = step === 1 ? visible : visible.slice().reverse();
        for (const i of sequence) {
          r.hover = r.nextVisible(step);
          assert.equal(r.hover, i);
        }
        assert.equal(r.nextVisible(step), sequence[0]);
      }
      r.k.project(r.base, scene.nodes.length, w, h, 5000, 5000, 1, 0, 0);
      assert.equal(r.nextVisible(1), -1);
    }
  }
});

test('interpolate by identity across reordered arrays, and hit the actual curved edge after Wasm projection', () => {
  const graph = fixture(),
    atlas = new Atlas(graph, wasm);
  const r = renderer();
  const draw = (kind) => {
    r.scene = sceneAt(atlas, kind);
    r.place();
    r.k.project(r.base, r.scene.nodes.length, r.w, r.h, 30, 12, 1.25, 0, 0);
  };
  draw('shelf');
  const edge = r.scene.edges[0];
  for (const t of [0.2, 0.5, 0.8]) {
    const { x, y } = edgePoint(r.points, edge, t);
    assert.equal(linkAt(r, x, y, false), edge);
    assert.equal(linkAt(r, x + 4, y + 4, true), edge);
  }
  assert.equal(linkAt(r, 0, 0, true), null);
  assert.equal(r.hit(r.points[8], r.points[9], false), 0);
  const old = r.capture();
  draw('book');
  const dest = r.capture();
  assert.notDeepEqual(old.get('x'), dest.get('x'));
  r.interpolate({ old, direction: 1, t: 0 });
  assert.deepEqual(r.capture().get('x'), old.get('x'));
  draw('book');
  r.interpolate({ old, direction: 1, t: 1 });
  assert.deepEqual(r.capture().get('x'), dest.get('x'));
});

test('large levels subdivide on zoom and bound the rendered window, including a high fan-out witness', () => {
  const graph = new Memory(),
    atlas = new Atlas(graph, wasm);
  const nodes = { root: node('collection') },
    links = [];
  for (let i = 0; i < 5000; i++) {
    nodes['a' + i] = node('item');
    links.push(['root', 'a' + i, 'member']);
  }
  graph.apply({ nodes, links });
  const a = sceneAt(atlas, 'item');
  assert.equal(a.projection.ids.length, 5000);
  assert.ok(a.count > 50 && a.count < 500);
  const b = sceneAt(atlas, 'item', { ...camera, zoom: 2 });
  assert.ok(b.count > a.count);
  const visible = new Set(b.nodes.map((n) => n.id));
  assert.ok(a.nodes.every((n) => visible.has(n.id)));
  for (const zoom of [0.5, 1, 1.99, 4, 7.99, 16, 32]) {
    const view = sceneAt(atlas, 'item', { x: zoom * 165, y: -zoom * 73, zoom });
    assert.ok(view.nodes.length <= 1700);
    assert.ok(view.edges.length <= view.count * 2);
    assert.ok(view.edges.every((e) => e.count === 1 && e.weight === 1));
  }
});

function separation(atlas, kind, pairs) {
  atlas.layout(kind);
  const points = atlas.graph.project(kind).ids.map((id) => atlas.positions.get(id));
  const distance = (i, j) => Math.hypot(points[i].u - points[j].u, points[i].v - points[j].v);
  let total = 0;
  for (let i = 0; i < points.length; i++) for (let j = 0; j < i; j++) total += distance(i, j);
  const overall = (2 * total) / (points.length * (points.length - 1));
  const strong = pairs.reduce((sum, { i, j }) => sum + distance(i, j), 0) / pairs.length;
  return { strong, overall, ratio: strong / overall };
}

test('coarse matching brings linked peers closer while preserving shared coordinates and live pins', () => {
  const graph = new Memory(),
    nodes = {},
    links = [];
  for (let i = 0; i < 40; i++) nodes['n' + i] = node('peer');
  for (let i = 0; i < 20; i++) links.push(['n' + i, 'n' + (i + 20), 'related']);
  graph.apply({ nodes, links });
  const grouped = new Atlas(graph, wasm);
  const plain = new Atlas(graph);
  const pairs = graph.project('peer').edges();
  const a = separation(plain, 'peer', pairs),
    b = separation(grouped, 'peer', pairs);
  assert.ok(b.ratio < a.ratio * 0.8);
  assert.ok(b.overall > a.overall * 0.7);
  const first = sceneAt(grouped, 'peer');
  const fresh = sceneAt(new Atlas(graph, wasm), 'peer');
  assert.deepEqual(first.nodes, fresh.nodes);
  graph.apply({ nodes: { next: node('peer') }, links: [['n0', 'next', 'related']] });
  const after = sceneAt(grouped, 'peer');
  for (const { id } of first.nodes) assert.deepEqual(position(first, id), position(after, id));
  assert.ok(position(after, 'next').every((x) => Math.abs(x) <= 0.5));
  assert.equal(graph.links, 21);
});

test('strongest real overlaps contract relative to the rest of the map', (t) => {
  const file = path.join(__dirname, '../snapshots/beam-1m-c6.json.gz');
  if (!fs.existsSync(file)) return t.skip('Generate the public snapshot first');
  const graph = new Memory();
  graph.apply(JSON.parse(require('node:zlib').gunzipSync(fs.readFileSync(file))));
  const a = new Atlas(graph),
    b = new Atlas(graph, wasm);
  sceneAt(b, 'theme');
  assert.equal(b.positions.has(graph.first('message')), false);
  for (const kind of ['theme', 'thread', 'session', 'block']) {
    const edges = graph
      .project(kind)
      .edges()
      .sort((x, y) => y.weight - x.weight);
    const cut = edges[Math.max(3, Math.ceil(edges.length * 0.1)) - 1].weight;
    const top = edges.filter((e) => e.weight >= cut);
    const before = separation(a, kind, top),
      after = separation(b, kind, top);
    t.diagnostic(
      kind +
        ' · ' +
        top.length +
        ' strongest links · relative length ' +
        before.ratio.toFixed(3) +
        ' → ' +
        after.ratio.toFixed(3),
    );
    assert.ok(after.ratio < before.ratio, kind);
    assert.ok(after.overall > 0.8 * before.overall, kind);
  }
});
