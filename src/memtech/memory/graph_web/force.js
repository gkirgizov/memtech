'use strict';

// Heavy-edge matching collapses strongly related pairs into a smaller graph.
// Refine from coarse to fine, with a tether to each record's original place.
// Only the initial solve moves existing points. Live insertions use fixed peers.
class ForceLayout {
  constructor(module) {
    this.module = module;
  }

  solve(projection, positions, added) {
    const ids = projection.ids;
    const fresh = added.size === ids.length;
    const candidates = projection.edges(projection.ids, {
      layout: true,
      incident: fresh ? null : added,
    });
    if (!candidates.length) return;
    const points = ids.map((id) => positions.get(id));
    const length = ({ i, j }) => (points[i].u - points[j].u) ** 2 + (points[i].v - points[j].v) ** 2;
    // A direct edge is explicit evidence. Otherwise use relative Jaccard
    // weights so a level with sparse overlap still has a useful scale.
    let max = 0;
    for (const e of candidates) if (!e.direct) max = Math.max(max, e.weight);
    const degree = new Uint32Array(ids.length);
    const links = [];
    for (const e of candidates) e.strength = e.direct ? 1 : (e.weight / max) ** 2;
    candidates.sort((a, b) => b.strength - a.strength || length(a) - length(b));
    for (const { i, j, strength } of candidates) {
      if (degree[i] >= 4 && degree[j] >= 4) continue;
      degree[i]++;
      degree[j]++;
      links.push({ i, j, strength });
    }
    const vertices = points.map(({ u, v }, i) => ({ u, v, x: u, y: v, fixed: !added.has(ids[i]) }));
    this.refine(vertices, links, fresh);
    for (let i = 0; i < points.length; i++) {
      if (vertices[i].fixed) continue;
      points[i].u = vertices[i].x;
      points[i].v = vertices[i].y;
    }
  }

  refine(vertices, links, coarsen) {
    const n = vertices.length;
    if (coarsen && n >= 8) {
      const parent = new Int32Array(n).fill(-1);
      const groups = [];
      // Links arrive strongest first. Unmatched records remain singletons.
      for (const { i, j } of links) {
        if (parent[i] >= 0 || parent[j] >= 0) continue;
        const u = (vertices[i].u + vertices[j].u) / 2;
        const v = (vertices[i].v + vertices[j].v) / 2;
        parent[i] = parent[j] = groups.length;
        groups.push({ u, v, x: u, y: v });
      }
      for (let i = 0; i < n; i++)
        if (parent[i] < 0) {
          parent[i] = groups.length;
          groups.push({ ...vertices[i] });
        }
      if (groups.length <= n * 0.85) {
        const merged = new Map();
        for (const link of links) {
          const a = parent[link.i],
            b = parent[link.j];
          if (a === b) continue;
          const i = Math.min(a, b),
            j = Math.max(a, b);
          const key = i * groups.length + j;
          if (!merged.has(key)) merged.set(key, { i, j, strength: link.strength });
        }
        this.refine(groups, [...merged.values()], true);
        for (let i = 0; i < n; i++) {
          const p = vertices[i],
            q = groups[parent[i]];
          p.x = mix(p.u, q.x, 0.55);
          p.y = mix(p.v, q.y, 0.55);
        }
      }
    }
    this.settle(vertices, links);
  }

  settle(vertices, links) {
    // Allocate once on the first nonempty solve. A separate instance of
    // the compiled module lets scratch grow without detaching canvas views.
    if (!this.kernel) {
      this.kernel = new WebAssembly.Instance(this.module).exports;
      this.base = this.kernel.memory.buffer.byteLength;
    }
    // Each vertex occupies eight 32-bit fields and each spring three.
    // Use the same f32 reciprocal as Rust to size the cell grid.
    const n = vertices.length;
    const gap = Math.fround(Math.min(0.54, (n <= 7 ? 1.2 : n <= 60 ? 0.94 : 0.68) / Math.sqrt(n)));
    const side = Math.floor(Math.fround(1 / gap)) + 1;
    const linkOffset = 8 * n;
    const gridOffset = linkOffset + 3 * links.length;
    const { memory, relax } = this.kernel;
    const bytes = this.base + 4 * (gridOffset + side * side);
    if (bytes > memory.buffer.byteLength)
      memory.grow(Math.ceil((bytes - memory.buffer.byteLength) / 65536));
    const data = new Float32Array(memory.buffer, this.base, gridOffset);
    const ints = new Uint32Array(memory.buffer, this.base, gridOffset);
    for (let i = 0; i < n; i++) {
      const p = vertices[i],
        k = i * 8;
      data[k] = p.x;
      data[k + 1] = p.y;
      data[k + 2] = p.u;
      data[k + 3] = p.v;
      data[k + 6] = 0;
    }
    let k = linkOffset;
    for (const { i, j, strength } of links) {
      ints[k++] = i;
      ints[k++] = j;
      data[k++] = strength;
      data[i * 8 + 6] += strength;
      data[j * 8 + 6] += strength;
    }
    // Normalize by incident spring strength so hubs remain stable.
    for (let i = 0; i < n; i++)
      data[i * 8 + 6] = vertices[i].fixed ? -1 : 1 / Math.max(1, data[i * 8 + 6]);
    relax(this.base, n, this.base + linkOffset * 4, links.length, this.base + gridOffset * 4, gap);
    for (let i = 0; i < n; i++) {
      vertices[i].x = data[i * 8];
      vertices[i].y = data[i * 8 + 1];
    }
  }
}
