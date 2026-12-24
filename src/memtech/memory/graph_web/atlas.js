'use strict';

// Coordinates belong to a record, not to a view. Keep surviving landmarks
// pinned across live patches. Grow each finer layer around its actual parents.
class Atlas {
  constructor(graph, module = null) {
    this.force = module ? new ForceLayout(module) : null;
    this.graph = graph;
    this.positions = new Map();
    this.grids = new Map();
  }

  layout(kind) {
    const { nodes, levels } = this.graph;
    if (this.revision !== levels) {
      this.revision = levels;
      this.grids.clear();
      this.groups = new Map(levels.map((k) => [k, []]));
      for (const [id, n] of nodes) this.groups.get(n.kind).push(id);
      for (const [id, p] of this.positions)
        if (nodes.get(id)?.kind !== p.kind) this.positions.delete(id);
      this.nextLevel = 0;
    }
    // Place coarser levels before their children and defer the rest until
    // they enter the scene, even as faint context in another projection.
    const last = kind === undefined ? levels.length - 1 : levels.indexOf(kind);
    while (this.nextLevel <= last) {
      const k = levels[this.nextLevel++];
      this.place(k, this.groups.get(k));
    }
  }
  place(kind, ids) {
    if (ids.every((id) => this.positions.has(id))) return;
    const { adj, out, schema } = this.graph;
    const added = new Set();
    const ranks = new Map();
    // A spatial hash makes spacing local even for dense, irregular tiers.
    const gap = Math.min(0.22, (ids.length > 60 ? 0.61 : 0.82) / Math.sqrt(ids.length));
    const bins = new Map();
    const cell = (x, y) => Math.floor(x / gap) + 100000 * Math.floor(y / gap);
    const pin = (p) => {
      const key = cell(p.u, p.v);
      if (!bins.has(key)) bins.set(key, []);
      bins.get(key).push(p);
    };
    for (const id of ids) if (this.positions.has(id)) pin(this.positions.get(id));
    for (const [i, id] of ids.entries()) {
      if (this.positions.has(id)) continue;
      let u = 0,
        v = 0,
        count = 0,
        parentId,
        siblings = 0;
      for (const [other, rel] of adj.get(id)) {
        const parent = this.positions.get(other);
        if (
          !parent ||
          parent.kind === kind ||
          !out.get(other).has(id) ||
          schema.crossLinks?.includes(rel)
        )
          continue;
        parentId = other;
        siblings = Math.max(siblings, out.get(other).size);
        u += parent.u;
        v += parent.v;
        count++;
      }
      const rand = rng(seed(id));
      // A large sibling group needs room before relaxation. Distribute
      // its seeds over a disk to avoid repeated attempts near its center.
      const disk = count === 1 && siblings > 64;
      if (disk) {
        const rank = ranks.get(parentId) || 0;
        ranks.set(parentId, rank + 1);
        const extent = 0.5 * Math.sqrt(Math.min(1, siblings / ids.length));
        const radius = 0.5 * Math.sqrt((rank + 0.5) / ids.length);
        u = clamp(u, extent - 0.5, 0.5 - extent) + radius * Math.cos(rank * 2.39996);
        v = clamp(v, extent - 0.5, 0.5 - extent) + radius * Math.sin(rank * 2.39996);
      } else if (count) {
        u /= count;
        v /= count;
      } else if (ids.length > 1) {
        const ring = ids.length <= 7;
        const angle = -2.25 + (ring ? (i * Math.PI * 2) / ids.length : i * 2.39996);
        const radius = ring ? 0.45 : 0.51 * Math.sqrt((i + 0.5) / ids.length);
        u = radius * Math.cos(angle);
        v = radius * Math.sin(angle);
      }
      let best = -1,
        point;
      const start = rand() * Math.PI * 2;
      const spread = Math.sqrt(Math.min(ids.length, siblings) / 32);
      for (let j = 0; j < 32; j++) {
        const a = start + j * 2.39996;
        const r =
          !j && (!count || disk || ids.length === 1)
            ? 0
            : gap * (0.59 + 0.43 * Math.sqrt(j)) * Math.max(1, spread);
        // Fall back to a global candidate if a crowded parent has no
        // local room. Clipping to a boundary would stack siblings there.
        if (j === 24 && best > gap * gap * 0.22) break;
        const x = j < 24 ? u + Math.cos(a) * r : rand() - 0.5;
        const y = j < 24 ? v + Math.sin(a) * r : rand() - 0.5;
        if (Math.abs(x) > 0.5 || Math.abs(y) > 0.5) continue;
        let space = gap * gap;
        const key = cell(x, y);
        for (let dy = -1; dy <= 1; dy++)
          for (let dx = -1; dx <= 1; dx++) {
            const near = bins.get(key + dx + dy * 100000);
            if (near) for (const p of near) space = Math.min(space, (x - p.u) ** 2 + (y - p.v) ** 2);
          }
        if (space > best) {
          best = space;
          point = { u: x, v: y, kind };
        }
        if (best >= gap * gap) break;
      }
      added.add(id);
      this.positions.set(id, point);
      pin(point);
    }
    if (ids.length > 1) this.force?.solve(this.graph.project(kind), this.positions, added);
  }

  // Large layers use one stable representative per cell, subdivided on
  // zoom. The extra margin lets a gesture pan without rebuilding every frame.
  window(kind, cam, w, h) {
    const total = this.graph.counts[kind];
    if (total <= 1100) return null;
    const scale = 2 ** Math.floor(Math.log2(Math.max(1, cam.zoom)));
    const x = Math.round(((cam.x * scale) / cam.zoom / w) * 3),
      y = Math.round(((cam.y * scale) / cam.zoom / h) * 3);
    return { scale, x, y, key: [scale, x, y, w, h].join('/') };
  }

  sample(projection, view, w, h) {
    if (!view) return projection.ids;
    const { scale, x, y } = view;
    const resolution = 20;
    const side = scale * resolution;
    const { left, top, width, height } = atlasBounds(w, h);
    let grid = this.grids.get(projection.kind);
    if (grid?.side !== side || grid.w !== w || grid.h !== h) {
      const cells = new Map();
      for (const id of projection.ids) {
        const p = this.positions.get(id);
        const col = Math.floor(((left + width * p.u) * side) / w);
        const row = Math.floor(((top + height * p.v) * side) / h);
        if (!cells.has(row)) cells.set(row, new Map());
        const line = cells.get(row);
        if (!line.has(col)) line.set(col, id);
      }
      grid = { side, w, h, cells };
      this.grids.set(projection.kind, grid);
    }
    const ids = [];
    const range = (offset) => {
      const a = resolution * (-0.8 - offset / 3),
        b = resolution * (0.8 - offset / 3);
      return [Math.floor(a), Math.ceil(b)];
    };
    const [x0, x1] = range(x),
      [y0, y1] = range(y);
    for (let row = y0; row <= y1; row++) {
      const line = grid.cells.get(row);
      if (!line) continue;
      for (const [col, id] of line) if (col >= x0 && col <= x1) ids.push(id);
    }
    return ids;
  }

  scene(kind, cam, w, h) {
    this.layout(kind);
    const { styles, adj, nodes: records } = this.graph;
    const projection = this.graph.project(kind);
    const view = this.window(kind, cam, w, h);
    const ids = this.sample(projection, view, w, h);
    const count = ids.length;
    const nodes = [];
    const seen = new Map();
    const insert = (id, hop) => {
      seen.set(id, nodes.length);
      const n = records.get(id);
      if (!this.positions.has(id)) this.layout(n.kind);
      nodes.push({ ...n, ...this.positions.get(id), degree: adj.get(id).size, hop });
    };
    for (const id of ids) insert(id, 1);
    // Retain the strongest incident ties of each node in crowded projections.
    const degree = new Uint32Array(count);
    const limit = count <= 10 ? count : count <= 40 ? 3 : 2;
    const length = ({ i, j }) => (nodes[i].u - nodes[j].u) ** 2 + (nodes[i].v - nodes[j].v) ** 2;
    const edges = projection
      .edges(ids)
      .sort((a, b) => b.weight - a.weight || length(a) - length(b))
      .filter(({ i, j, direct }) => {
        if (!direct && degree[i] >= limit && degree[j] >= limit) return false;
        degree[i]++;
        degree[j]++;
        return true;
      });
    // The neighboring planes are real records, so a thread seen through the
    // haze will be in exactly that place when the user brings it forward.
    const context = [];
    for (let i = 0; i < nodes.length && nodes.length < count + 360; i++) {
      const n = nodes[i];
      if (n.hop > 2) break;
      let added = 0;
      for (const id of adj.get(n.id).keys()) {
        if (records.get(id).kind === kind || seen.has(id)) continue;
        insert(id, n.hop + 1);
        context.push({ i, j: seen.get(id) });
        if (++added >= Math.max(4, Math.ceil(300 / count)) || nodes.length >= count + 360) break;
      }
    }
    return { level: kind, styles, nodes, count, edges, context, projection, windowKey: view?.key };
  }
}

function atlasBounds(w, h) {
  const compact = w <= 760 || h <= 570;
  return {
    left: compact ? 0 : Math.min(65, w * 0.05),
    top: h * (compact ? -0.027 : 0.014),
    width: w * (compact ? 0.69 : 0.7),
    height: h * (h <= 570 ? 0.46 : compact ? 0.57 : 0.6),
  };
}

// Every aggregate link is a quadratic arc. Its control point is offset
// perpendicular to the chord, so projection along the chord gives t exactly.
function edgePoint(p, edge, t) {
  const a = edge.i * stride,
    b = edge.j * stride;
  const x = p[a + 8],
    y = p[a + 9],
    dx = p[b + 8] - x,
    dy = p[b + 9] - y;
  const offset = 2 * t * (1 - t) * edge.bend;
  return { x: x + t * dx - dy * offset, y: y + t * dy + dx * offset };
}

function linkAt(renderer, x, y, touch) {
  const { scene, points: p } = renderer;
  if (!scene.level) return null;
  let closest = null,
    best = touch ? 14 : 7;
  for (const e of scene.edges) {
    const i = e.i * stride,
      j = e.j * stride;
    const dx = p[j + 8] - p[i + 8],
      dy = p[j + 9] - p[i + 9];
    const t = ((x - p[i + 8]) * dx + (y - p[i + 9]) * dy) / (dx * dx + dy * dy);
    if (!(t > 0 && t < 1)) continue;
    const q = edgePoint(p, e, t);
    const dist = Math.hypot(q.x - x, q.y - y);
    if (dist < best) {
      best = dist;
      closest = e;
    }
  }
  return closest;
}

function evidenceLabel(projection, edge) {
  if (!edge.count) return 'Direct link';
  const spec = projection.graph.style(projection.basis);
  const noun = spec
    ? (edge.count === 1 ? spec.label : spec.plural).toLowerCase()
    : edge.count === 1
      ? 'record'
      : 'records';
  const pct = edge.weight < 0.005 ? '<1' : Math.round(edge.weight * 100);
  return edge.count + ' shared ' + noun + ' · ' + pct + '% overlap';
}

function drawAtlasLinks(renderer) {
  const { ctx: c, points: p, scene, hover, link, w, h } = renderer;
  const color = scene.styles.get(scene.level).color;
  const spacious = scene.projection.ids.length <= 10;
  const draw = (e, shift = 0) => {
    const a = e.i * stride,
      b = e.j * stride;
    const x = p[a + 8],
      y = p[a + 9],
      tx = p[b + 8],
      ty = p[b + 9];
    const bend = e.bend + shift;
    c.moveTo(x, y);
    c.quadraticCurveTo((x + tx) / 2 - (ty - y) * bend, (y + ty) / 2 + (tx - x) * bend, tx, ty);
  };
  c.globalCompositeOperation = 'lighter';
  c.strokeStyle = '#96c8eb';
  c.lineWidth = 0.68;
  c.globalAlpha = spacious ? 0.13 : 0.065;
  c.beginPath();
  for (const e of scene.context) if (p[e.i * stride + 11] || p[e.j * stride + 11]) draw(e);
  c.stroke();
  if (hover >= scene.count) {
    // Trace the actual branch of a distant point through the mist.
    c.globalAlpha = 0.8;
    c.lineWidth = 1.2;
    c.strokeStyle = scene.styles.get(scene.nodes[hover].kind).color;
    c.beginPath();
    for (const e of scene.context) if (e.i === hover || e.j === hover) draw(e);
    c.stroke();
  }
  for (const e of scene.edges) {
    const a = e.i * stride,
      b = e.j * stride;
    const margin = Math.max(Math.abs(p[a + 8] - p[b + 8]), Math.abs(p[a + 9] - p[b + 9])) * 0.12;
    if (
      Math.max(p[a + 8], p[b + 8]) < -margin ||
      Math.min(p[a + 8], p[b + 8]) > w + margin ||
      Math.max(p[a + 9], p[b + 9]) < -margin ||
      Math.min(p[a + 9], p[b + 9]) > h + margin
    )
      continue;
    const hot = e === link || e.i === hover || e.j === hover;
    const strength = e.direct ? 1 : Math.sqrt(e.weight);
    c.strokeStyle = hot ? color : '#a0d6fb';
    c.globalAlpha = hot
      ? 0.97
      : (hover >= 0 || link ? 0.26 : 1) *
        (spacious
          ? 0.24 + 0.57 * strength
          : scene.count > 180
            ? 0.042 + 0.055 * strength
            : scene.count > 80
              ? 0.065 + 0.12 * strength
              : 0.13 + 0.29 * strength);
    c.lineWidth = (hot ? 1.25 : spacious ? 0.72 : 0.48) + strength * (spacious ? 1.2 : 0.48);
    c.beginPath();
    draw(e);
    c.stroke();
    if (spacious || hot) {
      c.globalAlpha *= 0.31;
      c.lineWidth = 0.55;
      c.beginPath();
      draw(e, 0.026);
      draw(e, -0.038);
      if (strength > 0.55) draw(e, 0.062);
      c.stroke();
    }
  }
  if (link) {
    const { x, y } = edgePoint(p, link, 0.5);
    const tip = renderer.tooltip;
    tip.hidden = false;
    const { projection } = scene;
    const example = projection.graph.nodes.get(link.example)?.name;
    if (renderer.tipLink !== link || renderer.tipExample !== example) {
      renderer.tipLink = link;
      renderer.tipExample = example;
      tip.textContent = evidenceLabel(projection, link);
      if (example) {
        const sample = document.createElement('span');
        sample.textContent = example;
        tip.append(sample);
      }
    }
    tip.style.left = clamp(x, 125, w - 125) + 'px';
    tip.style.top = clamp(y - 14, 140, h - 60) + 'px';
  }
}
