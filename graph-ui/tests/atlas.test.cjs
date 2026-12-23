const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const test = require('node:test');
const vm = require('node:vm');

const read = (file) => fs.readFileSync(path.join(__dirname, '../web', file));
const { Memory, Atlas, Renderer, edgePoint, linkAt, evidenceLabel, stride } = vm.runInNewContext(
  ['model.js', 'render.js', 'atlas.js'].map(read).join('\n') +
    '\n({Memory,Atlas,Renderer,edgePoint,linkAt,evidenceLabel,stride})',
);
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
    atlas = new Atlas(graph);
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
  const k = new WebAssembly.Instance(new WebAssembly.Module(read('space.wasm'))).exports;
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
    atlas = new Atlas(graph);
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
    atlas = new Atlas(graph);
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
    atlas = new Atlas(graph);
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
