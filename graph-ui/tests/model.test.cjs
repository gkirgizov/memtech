const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const zlib = require('node:zlib');

const read = (file) => fs.readFileSync(path.join(__dirname, '..', file));
const Memory = vm.runInNewContext(read('../src/memtech/memory/graph_web/model.js') + '\nMemory');
const k = new WebAssembly.Instance(new WebAssembly.Module(read('../src/memtech/memory/graph_web/space.wasm'))).exports;
const ptr = k.memory.grow(2) * 65536;
const points = new Float32Array(k.memory.buffer, ptr, 1700 * 12);

test('bounded branching, deletion and membership', () => {
  const graph = new Memory();
  const nodes = { root: { kind: 'theme', title: 'Calculus' } },
    links = [];
  for (let i = 0; i < 20000; i++) {
    nodes['t' + i] = { kind: 'thread', title: 'Topic ' + i };
    links.push(['root', 't' + i, 'member']);
  }
  graph.apply({ nodes, links });
  assert.equal(graph.scene('root').nodes.length, 13);
  assert.equal(graph.scene('root', 6).nodes.length, 7);
  graph.apply({ nodes: {}, removed: ['t0'], links: [], unlinked: [links[0]] });
  assert.equal(graph.links, 19999);
  assert.equal(graph.scene('root').nodes[1].id, 't1');
  assert.equal(graph.counts.thread, 19999);
});

test('actual scene and Rust ABI', async (t) => {
  if (!fs.existsSync(path.join(__dirname, '../snapshots/beam-1m-c6.json.gz'))) {
    return t.skip('Generate the public snapshot first');
  }
  const m = new Memory();
  m.apply(JSON.parse(zlib.gunzipSync(read('snapshots/beam-1m-c6.json.gz'))));
  assert.equal((await m.search('Jacobian Matrix', '', true))[0].kind, 'thread');
  const s = m.scene(m.home);
  assert.equal(s.nodes[0].kind, 'theme');
  assert.equal(s.nodes.filter((n) => n.hop === 1).length, 6);
  assert.ok(s.edges.some((e) => e.kind === 'provenance' && !e.branch));
  assert.ok(s.nodes.length < m.nodes.size);
  for (let i = 0; i < s.nodes.length; i++) {
    const n = s.nodes[i];
    assert.ok(n.parent < i);
    points.set([n.parent, n.hop, i, 0.6], 12 * i);
  }
  for (const [w, h] of [
    [390, 844],
    [1440, 900],
  ]) {
    const count = s.nodes.length;
    k.layout(ptr, count, w, h);
    k.project(ptr, count, w, h, 0, 0, 1, 0, 0);
    for (let i = 0; i < 7; i++) {
      const x = points[i * 12 + 8],
        y = points[i * 12 + 9];
      assert.ok(x > 0 && x < w && y > 0 && y < h);
      assert.equal(k.pick(ptr, count, x, y, 19), i);
    }
    k.project(ptr, count, w, h, 9000, 0, 1, 0, 0);
    assert.equal(k.pick(ptr, count, w / 2, h / 2, 20), -1);
    assert.ok(s.nodes.every((_, i) => points[12 * i + 11] === 0));
  }
});

function pathFixture(names, pairs) {
  const g = new Memory();
  g.apply({
    nodes: Object.fromEntries([...names].map((id) => [id, { kind: 'thread', title: id }])),
    links: pairs.map(([a, b]) => [a, b, 'provenance']),
  });
  return g;
}

test('only indirect paths are accented, even if a direct edge was sampled out of the first ring', () => {
  // c is placed under b by sampling but has a direct edge to a.
  const g = pathFixture('abcde', ['ab', 'bc', 'ac', 'cd']);
  const { nodes, paths } = g.scene('a', 1);
  assert.equal(nodes[2].hop, 2);
  for (const id of ['a', 'b', 'c', 'e', 'missing']) assert.equal(paths.to(id), null);
  assert.deepEqual(Array.from(paths.to('d')), [0, 2, 3]);
  assert.equal(paths.to('d'), paths.to('d'));
});

test('prefer drawable shortest paths and accept a strictly shorter off-scene shortcut', () => {
  const g = pathFixture('abcdex', ['ab', 'ax', 'bc', 'cd', 'de', 'xe']);
  const s = g.scene('a', 1);
  assert.deepEqual(Array.from(s.paths.to('e')), [0, -1, 4]);
  assert.deepEqual(Array.from(s.paths.to('c')), [0, 1, 2]);
  g.apply({ nodes: {}, links: [], unlinked: [['x', 'e', 'provenance']] });
  assert.deepEqual(Array.from(g.scene('a', 1).paths.to('e')), [0, 1, 2, 3, 4]);
  // a-x-y-e is discovered first without the visibility tie-break. Only
  // a-b-c-d-e fits in the scene, so choose the visible route a-c-d-e.
  const tie = pathFixture('abcdexy', ['ab', 'ax', 'ac', 'bc', 'cd', 'de', 'xy', 'ye']);
  assert.deepEqual(Array.from(tie.scene('a', 1).paths.to('e')), [0, 2, 3, 4]);
});

test('trace distances agree with a full BFS including reverse links and capped branches', (t) => {
  if (!fs.existsSync(path.join(__dirname, '../snapshots/beam-1m-c6.json.gz')))
    return t.skip('Generate the snapshot first');
  const g = new Memory();
  g.apply(JSON.parse(zlib.gunzipSync(read('snapshots/beam-1m-c6.json.gz'))));
  for (const root of [
    g.home,
    'c6/Gradients',
    g.first('block'),
    g.first('session'),
    g.first('message'),
  ]) {
    const distance = new Map([[root, 0]]);
    for (const [a, d] of distance)
      for (const b of g.adj.get(a).keys()) {
        if (!distance.has(b)) distance.set(b, d + 1);
      }
    for (const limit of [6, 12]) {
      const scene = g.scene(root, limit);
      for (const [i, n] of scene.nodes.entries()) {
        const route = scene.paths.to(n.id);
        if (distance.get(n.id) <= 1) {
          assert.equal(route, null);
          continue;
        }
        assert.equal(route.length - 1, distance.get(n.id));
        assert.equal(route[0], 0);
        assert.equal(route.at(-1), i);
        for (let j = 1; j < route.length; j++) {
          const a = scene.nodes[route[j - 1]],
            b = scene.nodes[route[j]];
          if (a && b) assert.ok(g.adj.get(a.id).has(b.id));
        }
      }
    }
  }
});

test('projections deduplicate evidence, preserve direct links, and survive inserting or removing levels', () => {
  const graph = new Memory();
  const add = (id, kind) => [id, { kind, title: id }];
  graph.apply({
    schema: { anchor: 'note', crossLinks: ['seeAlso'] },
    nodes: Object.fromEntries([
      add('A', 'domain'),
      add('B', 'domain'),
      add('C', 'domain'),
      add('x', 'cluster'),
      add('y', 'cluster'),
      add('1', 'note'),
      add('2', 'note'),
      add('3', 'note'),
    ]),
    links: [
      ['A', 'x'],
      ['A', 'y'],
      ['B', 'x'],
      ['x', '1'],
      ['y', '1'],
      ['y', '2'],
      ['B', '3'],
    ]
      .map(([a, b]) => [a, b, 'part'])
      .concat([
        ['A', 'C', 'sibling'],
        ['C', '1', 'seeAlso'],
      ]),
  });
  assert.deepEqual(Array.from(graph.levels), ['domain', 'cluster', 'note']);
  const first = graph.project('domain');
  assert.equal(first.ids.length, 3);
  assert.deepEqual(Array.from(first.between('A', 'B').evidence), ['1']);
  assert.equal(first.between('A', 'B').weight, 1 / 3);
  assert.equal(first.between('A', 'C').direct, 'sibling');
  assert.equal(first.between('C', 'B'), null);
  assert.equal(first.edges().length, 2);
  assert.ok(/^#[0-9a-f]{6}$/i.test(graph.style('cluster').color));
  graph.apply({
    nodes: { z: { kind: 'shelf', title: 'Shelf' } },
    links: [
      ['A', 'z', 'part'],
      ['z', 'x', 'part'],
    ],
    unlinked: [['A', 'x', 'part']],
  });
  assert.deepEqual(Array.from(graph.levels), ['domain', 'shelf', 'cluster', 'note']);
  assert.equal(graph.project('domain').between('A', 'B').weight, 1 / 3);
  graph.apply({ nodes: {}, removed: ['z'], links: [['A', 'x', 'part']] });
  assert.equal(graph.style('shelf'), undefined);
  assert.equal(graph.project('domain').between('A', 'B').weight, 1 / 3);
  graph.apply({ nodes: {}, removed: ['1', '2', '3'], links: [] });
  assert.equal(graph.project('domain').between('A', 'B').weight, 1 / 2);
  assert.equal(graph.project('note'), null);
});

test('plain graphs allow cycles, isolated levels, sibling overlap and live retyping', () => {
  const g = new Memory();
  g.apply({
    nodes: {
      a: { kind: 'box', title: 'A' },
      b: { kind: 'page', title: 'B' },
      c: { kind: 'page', title: 'C' },
    },
    links: [
      ['a', 'b', 'owns'],
      ['a', 'c', 'owns'],
    ],
  });
  assert.equal(g.project('page').between('b', 'c').weight, 1);
  g.apply({
    nodes: { d: { kind: 'topic', title: 'D' } },
    links: [
      ['b', 'd', 'tags'],
      ['d', 'a', 'cycle'],
    ],
  });
  for (const kind of g.levels) assert.ok(g.project(kind));
  g.apply({
    nodes: { d: { kind: 'tag', title: 'D' } },
    links: [],
    unlinked: [
      ['b', 'd', 'tags'],
      ['d', 'a', 'cycle'],
    ],
  });
  assert.equal(g.project('tag').ids.length, 1);
  assert.equal(g.project('topic'), null);
});

test('real theme similarities use distinct provenance blocks, including the weakest overlap', (t) => {
  if (!fs.existsSync(path.join(__dirname, '../snapshots/beam-1m-c6.json.gz')))
    return t.skip('Generate the snapshot first');
  const g = new Memory();
  g.apply(JSON.parse(zlib.gunzipSync(read('snapshots/beam-1m-c6.json.gz'))));
  const themes = g.project('theme');
  assert.equal(themes.edges().length, 10);
  assert.equal(themes.basis, 'block');
  const weak = themes.between('c6/theme/Coordinate Systems', 'c6/theme/Vector Calculus');
  assert.equal(weak.evidence.length, 2);
  assert.equal(weak.weight, 2 / 40);
  assert.equal(themes.between(g.home, 'c6/theme/Theorems and Applications').evidence.length, 29);
  assert.equal(g.project('thread').ids.length, 27);
  assert.equal(g.project('session').basis, 'thread');
  assert.equal(g.project('message').basis, 'block');
  assert.equal(g.links, 1309);
});
