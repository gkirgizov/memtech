'use strict';

// Keep the full topology and short labels, only materialize the camera neighborhood.
// Message bodies are fetched on inspection in server mode.
const capitalize = (s) => s[0].toUpperCase() + s.slice(1);
const plural = (n, name) => n.toLocaleString('en-US') + ' ' + name + (n === 1 ? '' : 's');

// The layout's parent links are sampled. A shorter route can cross an unsampled
// neighbor. Expand the full, undirected graph one BFS layer at a time on demand.
class FocusPaths {
  constructor(adj, root, indices) {
    this.adj = adj;
    this.root = root;
    this.indices = indices;
    this.parent = new Map([[root, null]]);
    this.frontier = [[root], []];
  }

  to(id) {
    if (id === this.root || this.adj.get(this.root).has(id) || !this.indices.has(id)) return null;
    if (this.last === id) return this.route;
    while (!this.parent.has(id)) {
      const next = [[], []];
      // Within the same distance visit fully drawn routes before hidden ones.
      for (const [hidden, layer] of this.frontier.entries()) {
        for (const src of layer) {
          for (const dst of this.adj.get(src).keys()) {
            if (this.parent.has(dst)) continue;
            this.parent.set(dst, src);
            next[hidden || !this.indices.has(dst) ? 1 : 0].push(dst);
          }
        }
      }
      this.frontier = next;
      if (!next[0].length && !next[1].length) return null;
    }
    const route = [];
    for (let k = id; k !== null; k = this.parent.get(k)) route.push(this.indices.get(k) ?? -1);
    this.last = id;
    this.route = route.reverse();
    return this.route;
  }
}

// Structural links are stored parent first. Plain data needs no schema. Hints
// choose evidence and presentation, never a required chain of level names.
function describeLevels(graph) {
  const { nodes, out, schema } = graph;
  const styles = new Map();
  for (const { kind } of nodes.values()) {
    if (styles.has(kind)) continue;
    const hints = schema.levels?.[kind] || {};
    const title = hints.label || capitalize(kind.replace(/[_-]/g, ' '));
    let hash = 0;
    for (const ch of kind) hash = (31 * hash + ch.charCodeAt(0)) >>> 0;
    const palette = ['#9eead6', '#a0d8ff', '#dda7ff', '#ffcf84', '#ffadbe', '#b6c3ff'];
    styles.set(kind, {
      label: title,
      plural: hints.plural || title + 's',
      color: palette[hash % palette.length],
      ...hints,
      parents: new Set(),
      children: new Set(),
      depth: 0,
    });
  }
  for (const [id, links] of out) {
    const kind = nodes.get(id).kind;
    for (const [to, rel] of links) {
      const other = nodes.get(to).kind;
      if (kind === other || schema.crossLinks?.includes(rel)) continue;
      styles.get(kind).children.add(other);
      styles.get(other).parents.add(kind);
    }
  }
  // Topological order with stable ties. A cyclic component still remains browsable.
  const preference = Object.keys(schema.levels || {});
  const keys = [...new Set([...preference.filter((k) => styles.has(k)), ...[...styles.keys()].sort()])];
  const pending = new Set(keys),
    levels = [];
  while (pending.size) {
    const kind =
      keys.find((k) => pending.has(k) && ![...styles.get(k).parents].some((a) => pending.has(a))) ||
      pending.values().next().value;
    pending.delete(kind);
    levels.push(kind);
    const spec = styles.get(kind);
    for (const child of spec.children) {
      const next = styles.get(child);
      if (pending.has(child)) next.depth = Math.max(next.depth, spec.depth + 1);
    }
  }
  return { styles, levels };
}

function reachable(styles, start, direction) {
  const seen = new Set([start]);
  for (const k of seen) for (const other of styles.get(k)[direction]) seen.add(other);
  seen.delete(start);
  return seen;
}

// An incidence index, never a replacement for the source adjacency. A block
// reached via three different children contributes one unit of evidence.
class Projection {
  constructor(graph, kind) {
    this.kind = kind;
    this.graph = graph;
    const { nodes, styles, schema } = graph;
    const spec = styles.get(kind);
    const down = reachable(styles, kind, 'children');
    const up = reachable(styles, kind, 'parents');
    const target = [spec.evidence, schema.anchor].find(
      (k) => k && k !== kind && styles.has(k) && (down.has(k) || up.has(k) || this.related(k)),
    );
    this.basis = target;
    this.support = new Map();
    this.postings = new Map();
    this.ids = [];
    // Follow all directed paths, including skipped tiers. When comparing peers
    // across branches (e.g. sessions by thread), meet via the shortest type paths.
    const direction = target
      ? down.has(target)
        ? 'children'
        : up.has(target)
          ? 'parents'
          : null
      : spec.children.size
        ? 'children'
        : 'parents';
    const distance = !direction ? this.distances(target) : null;
    for (const [id, n] of nodes) {
      if (n.kind !== kind) continue;
      this.ids.push(id);
      const support = new Set();
      const seen = new Set([id]);
      for (const cur of seen) {
        const k = nodes.get(cur).kind;
        if (
          cur !== id &&
          (target ? k === target : direction === 'parents' || !styles.get(k).children.size)
        ) {
          support.add(cur);
          continue;
        }
        for (const [next, rel] of graph.adj.get(cur)) {
          const other = nodes.get(next).kind;
          if (k === other || schema.crossLinks?.includes(rel)) continue;
          if (
            direction
              ? direction === 'children'
                ? graph.out.get(cur).has(next)
                : graph.out.get(next).has(cur)
              : distance.get(other) === distance.get(k) - 1
          )
            seen.add(next);
        }
      }
      this.support.set(id, support);
      for (const witness of support) {
        if (!this.postings.has(witness)) this.postings.set(witness, []);
        this.postings.get(witness).push(id);
      }
    }
  }

  distances(start) {
    const dist = new Map([[start, 0]]);
    for (const [k, d] of dist) {
      const { parents, children } = this.graph.styles.get(k);
      for (const other of [...parents, ...children]) if (!dist.has(other)) dist.set(other, d + 1);
    }
    return dist;
  }
  related(k) {
    return this.distances(k).has(this.kind);
  }

  between(a, b) {
    if (a === b || !this.support.has(a) || !this.support.has(b)) return null;
    let x = this.support.get(a),
      y = this.support.get(b);
    if (x.size > y.size) [x, y] = [y, x];
    const evidence = [];
    for (const item of x) if (y.has(item)) evidence.push(item);
    const direct = this.graph.adj.get(a).get(b);
    if (!direct && !evidence.length) return null;
    const union = x.size + y.size - evidence.length;
    return { a, b, direct, evidence, union, weight: union ? evidence.length / union : 0 };
  }

  // Materialize only candidate pairs in a requested window. High fan-out
  // witnesses use a sparse ring instead of generating a quadratic clique.
  edges(ids = this.ids, { incident, layout = false } = {}) {
    const index = new Map(ids.map((id, i) => [id, i]));
    const pairs = new Set();
    const connect = (i, j) => {
      if (incident && !incident.has(ids[i]) && !incident.has(ids[j])) return;
      if (i !== undefined && j !== undefined && i !== j)
        pairs.add(Math.min(i, j) * ids.length + Math.max(i, j));
    };
    for (const id of incident || ids)
      for (const other of this.graph.adj.get(id).keys()) connect(index.get(id), index.get(other));
    // Window changes should scale with the selected records, even when
    // one witness belongs to thousands of off-screen peers.
    let postings = this.postings;
    if (ids !== this.ids) {
      postings = new Map();
      for (const id of ids)
        for (const witness of this.support.get(id)) {
          if (!postings.has(witness)) postings.set(witness, []);
          postings.get(witness).push(id);
        }
    }
    // A live insertion only needs springs touching the new records.
    if (incident) {
      const touched = new Map();
      for (const id of incident)
        for (const witness of this.support.get(id)) touched.set(witness, postings.get(witness));
      postings = touched;
    }
    for (const post of postings.values()) {
      // A ubiquitous witness carries no grouping information. Letting its
      // sparse ring act as springs would turn input order into similarity.
      if (layout && post.length > 64 && post.length === ids.length) continue;
      const visible = post.map((id) => index.get(id));
      const n = visible.length;
      for (let i = 0; i < n; i++) {
        if (n > 64) {
          for (let d = 1; d <= 3; d++) connect(visible[i], visible[(i + d) % n]);
        } else for (let j = i + 1; j < n; j++) connect(visible[i], visible[j]);
      }
    }
    const result = [];
    for (const pair of pairs) {
      const i = Math.floor(pair / ids.length),
        j = pair % ids.length;
      const { direct, evidence, weight } = this.between(ids[i], ids[j]);
      result.push({ i, j, direct, count: evidence.length, weight, example: evidence[0] });
    }
    return result;
  }
}

class Memory {
  schema = {};
  levels = [];
  styles = new Map();
  out = new Map();
  cache = new Map();

  style(kind) {
    return this.styles.get(kind);
  }
  project(kind) {
    if (!this.styles.has(kind)) return null;
    if (!this.cache.has(kind)) this.cache.set(kind, new Projection(this, kind));
    return this.cache.get(kind);
  }

  caption(id) {
    const n = this.nodes.get(id),
      spec = this.style(n.kind);
    if (spec.exchange) return 'Read exchange';
    if (n.preview) return n.title;
    const children = this.out.get(id);
    if (spec.countChildren && children.size) {
      const first = this.style(this.nodes.get(children.keys().next().value).kind);
      if ([...children.keys()].every((k) => this.style(this.nodes.get(k).kind) === first))
        return children.size + ' ' + (children.size === 1 ? first.label : first.plural).toLowerCase();
    }
    return plural(this.adj.get(id).size, 'link');
  }

  nodes = new Map();
  adj = new Map();
  counts = {};
  links = 0;

  apply(delta) {
    if (delta.reset) {
      this.nodes.clear();
      this.adj.clear();
      this.out.clear();
      this.links = 0;
      this.schema = {};
    }
    this.schema = delta.schema ?? this.schema;
    const unlink = (a, b) => {
      this.out.get(a)?.delete(b);
      if (this.adj.get(a)?.delete(b)) this.links--;
      this.adj.get(b)?.delete(a);
    };
    for (const [a, b] of delta.unlinked || []) unlink(a, b);
    for (const id of delta.removed || []) {
      for (const neighbor of this.adj.get(id)?.keys() || []) {
        unlink(id, neighbor);
        this.out.get(neighbor)?.delete(id);
      }
      this.nodes.delete(id);
      this.adj.delete(id);
      this.out.delete(id);
    }
    for (const [id, node] of Object.entries(delta.nodes)) {
      if (!this.nodes.has(id)) {
        this.adj.set(id, new Map());
        this.out.set(id, new Map());
      }
      this.nodes.set(id, { id, ...node });
    }
    for (const [a, b, rel] of delta.links) {
      if (!this.adj.has(a) || !this.adj.has(b)) continue;
      if (!this.adj.get(a).has(b)) this.links++;
      this.adj.get(a).set(b, rel);
      this.adj.get(b).set(a, rel);
      this.out.get(a).set(b, rel);
    }
    this.cache.clear();
    const { styles, levels } = describeLevels(this);
    this.styles = styles;
    this.levels = levels;
    this.counts = Object.create(null);
    for (const n of this.nodes.values()) {
      this.counts[n.kind] = (this.counts[n.kind] || 0) + 1;
      const spec = styles.get(n.kind);
      n.name =
        n.preview ||
        (spec.trim && n.title.endsWith(spec.trim) ? n.title.slice(0, -spec.trim.length) : n.title);
    }
    this.home = this.first(this.levels[0]);
  }

  first(kind) {
    for (const node of this.nodes.values()) if (node.kind === kind) return node.id;
  }

  scene(key, firstLimit = 12) {
    if (!this.nodes.has(key)) key = this.home;
    if (!key) return { nodes: [], edges: [] };
    const seen = new Map(),
      nodes = [],
      edges = [];
    const insert = (id, parent, hop) => {
      seen.set(id, nodes.length);
      nodes.push({ ...this.nodes.get(id), degree: this.adj.get(id).size, hop, parent });
    };
    insert(key, -1, 0);
    let frontier = [key];
    // Interleave branches so one high-degree topic can't crowd out its peers.
    const budget = [1, firstLimit, 140, 580, 900];
    for (let hop = 1; hop < budget.length && frontier.length; hop++) {
      const next = [];
      let groups = frontier.map((id) => {
        let ids = this.adj.get(id).keys();
        if (hop === 1) {
          const kinds = new Set(),
            first = [],
            rest = [];
          for (const dst of ids) {
            const kind = this.nodes.get(dst).kind;
            (kinds.has(kind) ? rest : first).push(dst);
            kinds.add(kind);
          }
          ids = first.concat(rest).values();
        }
        return [seen.get(id), ids];
      });
      while (groups.length && next.length < budget[hop]) {
        const remaining = [];
        for (const pair of groups) {
          const [parent, it] = pair;
          let item = it.next();
          while (!item.done && seen.has(item.value)) item = it.next();
          if (item.done) continue;
          insert(item.value, parent, hop);
          next.push(item.value);
          remaining.push(pair);
          if (next.length >= budget[hop]) break;
        }
        groups = remaining;
      }
      frontier = next;
    }
    for (const [id, i] of seen) {
      for (const [other, kind] of this.adj.get(id)) {
        const j = seen.get(other);
        if (i < j) edges.push({ i, j, kind, branch: nodes[j].parent === i });
      }
    }
    return {
      nodes,
      edges,
      styles: this.styles,
      caption: this.caption(key),
      paths: new FocusPaths(this.adj, key, seen),
    };
  }

  async search(query, kind, offline) {
    const terms = query.trim().toLowerCase().split(/\s+/);
    const named = [],
      others = [];
    const found = terms[0] && !offline ? new Set(await api('find', { q: query })) : null;
    for (const n of this.nodes.values()) {
      if (kind && n.kind !== kind) continue;
      const title = (n.title + ' ' + (n.preview || '')).toLowerCase();
      if (terms.every((t) => title.includes(t))) named.push(n);
      else if (
        found
          ? found.has(n.id)
          : terms.every((t) => [title, n.text, n.reply].some((x) => x?.toLowerCase().includes(t)))
      )
        others.push(n);
    }
    const score = (n) =>
      n.title.toLowerCase() === query.trim().toLowerCase() ? -1 : this.levels.indexOf(n.kind);
    named.sort((a, b) => score(a) - score(b));
    return named.concat(others);
  }
}

async function api(name, params = {}) {
  const res = await fetch('/api/' + name + '?' + new URLSearchParams(params));
  if (!res.ok) throw Error('Unable to load ' + name);
  return res.json();
}

function decode(id) {
  const tag = document.getElementById(id);
  const bytes = Uint8Array.from(atob(tag.textContent), (ch) => ch.charCodeAt(0));
  tag.remove();
  return bytes;
}

async function loadDemo() {
  const compressed = new Blob([decode('archive')]).stream();
  return new Response(compressed.pipeThrough(new DecompressionStream('gzip'))).json();
}
