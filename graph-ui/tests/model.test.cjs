const assert = require('node:assert/strict');
const fs = require('node:fs');
const path = require('node:path');
const vm = require('node:vm');
const test = require('node:test');
const zlib = require('node:zlib');

const read = (file) => fs.readFileSync(path.join(__dirname, '..', file));
const Memory = vm.runInNewContext(read('web/model.js') + '\nMemory');
const k = new WebAssembly.Instance(new WebAssembly.Module(read('web/space.wasm'))).exports;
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
