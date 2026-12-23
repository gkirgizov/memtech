'use strict';

// Keep the full topology and short labels, only materialize the camera neighborhood.
// Message bodies are fetched on inspection in server mode.
const levels = ['theme', 'thread', 'session', 'block', 'message'];
const colors = {
  theme: '#ffcf84',
  thread: '#94d8ff',
  block: '#bba6ff',
  session: '#88e6c8',
  message: '#bed2e7',
};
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

class Memory {
  nodes = new Map();
  adj = new Map();
  counts = {};
  links = 0;

  apply(delta) {
    if (delta.reset) {
      this.nodes.clear();
      this.adj.clear();
      this.counts = {};
      this.links = 0;
    }
    for (const [a, b] of delta.unlinked || []) {
      if (this.adj.get(a)?.delete(b)) this.links--;
      this.adj.get(b)?.delete(a);
    }
    for (const id of delta.removed || []) {
      this.counts[this.nodes.get(id).kind]--;
      this.nodes.delete(id);
      this.adj.delete(id);
    }
    for (const [id, node] of Object.entries(delta.nodes)) {
      if (!this.nodes.has(id)) {
        this.adj.set(id, new Map());
        this.counts[node.kind] = (this.counts[node.kind] || 0) + 1;
      }
      this.nodes.set(id, { id, ...node });
    }
    for (const [a, b, kind] of delta.links) {
      if (!this.adj.get(a).has(b)) this.links++;
      this.adj.get(a).set(b, kind);
      this.adj.get(b).set(a, kind);
    }
    const firstKind = levels.find((k) => this.counts[k]);
    this.home = this.first(firstKind);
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
    return { nodes, edges, paths: new FocusPaths(this.adj, key, seen) };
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
      n.title.toLowerCase() === query.trim().toLowerCase() ? -1 : levels.indexOf(n.kind);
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
