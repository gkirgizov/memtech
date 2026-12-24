'use strict';

const stride = 12;
const pathColor = '#ff9e89';
const edgeBend = (p, i, j) => (((p[i * stride + 2] ^ p[j * stride + 2]) % 17) - 8) / 45;
const clamp = (v, lo, hi) => Math.min(hi, Math.max(lo, v));
const mix = (a, b, t) => a + (b - a) * t;
function seed(s) {
  let h = 2166136261;
  for (let i = 0; i < s.length; i++) h = Math.imul(h ^ s.charCodeAt(i), 16777619);
  return h >>> 8;
}
function rng(s) {
  return () => {
    s = (Math.imul(s, 1664525) + 1013904223) >>> 0;
    return s / 4294967296;
  };
}
function halo(ctx, x, y, r, stops) {
  const grad = ctx.createRadialGradient(x, y, 0, x, y, r);
  for (const [t, c] of stops) grad.addColorStop(t, c);
  ctx.fillStyle = grad;
  ctx.fillRect(x - r, y - r, r * 2, r * 2);
}
function glowSprite(color) {
  const el = document.createElement('canvas');
  el.width = el.height = 160;
  const ctx = el.getContext('2d');
  halo(ctx, 80, 80, 80, [
    [0, '#ffffff'],
    [0.05, color + 'ed'],
    [0.11, color + '70'],
    [0.22, color + '33'],
    [0.42, color + '12'],
    [0.7, color + '05'],
    [1, color + '00'],
  ]);
  return el;
}

class Renderer {
  constructor(kernel) {
    this.k = kernel;
    this.canvas = document.getElementById('field');
    this.ctx = this.canvas.getContext('2d');
    this.labels = document.getElementById('labels');
    this.fog = document.getElementById('mist');
    this.glows = new Map();
    this.base = kernel.memory.grow(4) * 65536;
    this.points = new Float32Array(kernel.memory.buffer, this.base, 1700 * stride);
    this.cloudBase = this.base + 2 * 65536;
    kernel.clouds(this.cloudBase, 448, 288);
    this.density = new Uint8Array(kernel.memory.buffer, this.cloudBase, 448 * 288);
    this.scene = { nodes: [], edges: [] };
    this.tags = new Map();
    this.distant = true;
    this.mist = 1;
    this.hover = -1;
    this.tooltip = document.getElementById('tooltip');
    this.dust = this.makeDust();
    this.resize();
  }
  resize() {
    this.w = window.innerWidth;
    this.h = window.innerHeight;
    this.mobile = this.w <= 760;
    this.dpr = Math.min(window.devicePixelRatio || 1, 2, Math.sqrt(4800000 / (this.w * this.h)));
    const { canvas, w, h, dpr } = this;
    canvas.width = Math.round(w * dpr);
    canvas.height = Math.round(h * dpr);
    this.ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
    this.sky();
    this.place();
  }
  sky() {
    const { fog, w, h, density } = this;
    const random = rng(917);
    fog.width = Math.round(w * 1.12);
    fog.height = Math.round(h * 1.12);
    const ctx = fog.getContext('2d'),
      W = fog.width,
      H = fog.height;
    // Cloud bands surround the focal plane. This canvas only changes on resize.
    const tile = document.createElement('canvas');
    tile.width = 448;
    tile.height = 288;
    const t = tile.getContext('2d');
    const im = t.createImageData(448, 288);
    for (let i = 0; i < density.length; i++) {
      const x = (i % 448) / 448,
        y = Math.floor(i / 448) / 288;
      const path = y - (0.68 - 0.4 * x + 0.1 * Math.cos(7 * x));
      const band = Math.exp(-path * path * 10);
      const v = density[i] / 255;
      const a = (0.11 + 0.89 * band) * (v * 0.48 + 0.025);
      im.data.set([64 + 42 * x, 139 - 29 * x, 194 + 25 * x, a * 255], 4 * i);
    }
    t.putImageData(im, 0, 0);
    ctx.drawImage(tile, 0, 0, W, H);
    const veil = document.getElementById('veil');
    veil.width = tile.width;
    veil.height = tile.height;
    const v = veil.getContext('2d');
    v.drawImage(tile, 0, 0);
    halo(v, 224, 131, 175, [
      [0, '#c7e4ffab'],
      [0.37, '#6b9dc693'],
      [1, '#6390c200'],
    ]);
    halo(ctx, W * 0.22, H * 0.55, W * 0.31, [
      [0, '#166fa322'],
      [1, '#073a5600'],
    ]);
    halo(ctx, W * 0.8, H * 0.35, W * 0.29, [
      [0, '#5167bf26'],
      [1, '#526ab200'],
    ]);
    // Fine grain in the haze is static. Never pay for particle simulation at rest.
    for (let j = 0; j < (W * H) / 155; j++) {
      const x = random() * W,
        y = random() * H;
      const a = random() ** 3 * 0.35 + 0.025;
      ctx.fillStyle = 'rgba(187,222,255,' + a + ')';
      const s = 0.28 + random() ** 3 * 1.23;
      ctx.fillRect(x, y, s, s);
    }
  }
  setScene(scene) {
    if (this.scene.level !== scene.level) this.tags.clear();
    this.scene = scene;
    this.link = null;
    for (const { color } of scene.styles?.values() || []) {
      if (!this.glows.has(color)) this.glows.set(color, glowSprite(color));
    }
    this.hover = -1;
    this.place();
  }
  place() {
    const { nodes, edges, styles } = this.scene;
    if (nodes.length * stride > this.points.length) throw Error('Scene exceeds projection buffer');
    const p = this.points;
    if (!nodes.length) {
      this.labels.replaceChildren();
      this.tags.clear();
      return;
    }
    for (let i = 0; i < nodes.length; i++) {
      const n = nodes[i],
        k = i * stride;
      p[k] = n.parent ?? -1;
      p[k + 1] = n.hop;
      p[k + 2] = seed(n.id);
      const above = n.hop === 1 && styles.get(n.kind).depth < styles.get(nodes[0].kind).depth;
      p[k + 3] = (above ? -1 : 1) * Math.min(1, Math.sqrt(n.degree / 17));
    }
    const { level, count, projection } = this.scene;
    const large = level && projection.ids.length <= 7;
    if (level) {
      const bounds = atlasBounds(this.w, this.h);
      const size = large
        ? this.mobile
          ? 5.1
          : 6.4
        : clamp(18 / Math.sqrt(projection.ids.length), 1.65, 4.7);
      for (const [i, n] of nodes.entries()) {
        const k = i * stride;
        p[k + 4] = bounds.left + n.u * bounds.width;
        p[k + 5] = bounds.top + n.v * bounds.height;
        p[k + 6] = n.hop === 1 ? 0 : n.hop === 2 ? 0.57 : 0.87;
        p[k + 7] = n.hop === 1 ? size : n.hop === 2 ? 2.5 : 1.65;
      }
    } else this.k.layout(this.base, nodes.length, this.w, this.h);
    this.adjacent = nodes.map(() => new Set());
    for (const e of level ? edges.concat(this.scene.context) : edges) {
      this.adjacent[e.i].add(e.j);
      this.adjacent[e.j].add(e.i);
      e.bend = edgeBend(p, e.i, e.j);
    }
    const candidates = nodes
      .map((n, i) => i)
      .filter((i) =>
        level
          ? i < count || (count <= 10 && nodes[i].hop === 2)
          : nodes[i].hop <= 2 || styles.get(nodes[i].kind).prominent,
      );
    candidates.sort((a, b) => {
      const rank = (n) => (n.hop < 2 ? n.hop : styles.get(n.kind).prominent ? 2 : 4);
      if (level && count > 115) return seed(nodes[a].id) - seed(nodes[b].id);
      return rank(nodes[a]) - rank(nodes[b]);
    });
    this.candidates = candidates;
    if (level && count > 115) this.tags.clear();
    else this.measure(candidates);
  }
  measure(candidates) {
    const { nodes, styles, level, count, projection } = this.scene;
    const large = level && projection.ids.length <= 7;
    const next = new Map();
    // Only a bounded set of semantic labels is measured. Measurements are reused
    // for the entire gesture. The remaining points are inspectable by hit testing.
    for (const i of candidates.slice(0, 115)) {
      const n = nodes[i];
      const btn = this.tags.get(i)?.btn || document.createElement('button');
      const hub = !level && i === 0;
      const landmark = large && i < count;
      const title = n.hop > 1 ? n.title : n.name;
      btn.className =
        'label' +
        (landmark ? ' landmark' : '') +
        (hub ? ' hub' : n.hop > 1 ? ' far' : '') +
        (hub && title.length > 35 ? ' excerpt' : '');
      btn.style.setProperty('--tone', this.scene.styles.get(n.kind).color);
      if (!hub && !landmark && title.length > 27) btn.classList.add('long');
      btn.style.maxWidth =
        (landmark
          ? Math.min(320, this.w * (this.mobile ? 0.34 : 0.23))
          : hub
            ? Math.min(this.w * 0.76, 560)
            : this.mobile
              ? Math.min(this.w * 0.383, 180)
              : clamp(this.w * 0.188, 158, 285)) + 'px';
      btn.dataset.i = i;
      const text = document.createElement('span');
      text.textContent = title;
      btn.replaceChildren(text);
      btn.setAttribute('aria-label', (hub ? 'Inspect ' : 'Explore ') + n.title);
      if (hub || landmark) {
        const small = document.createElement('small');
        small.textContent = landmark
          ? projection.graph.caption(n.id)
          : styles.get(n.kind).label + '  ·  ' + this.scene.caption;
        btn.append(small);
      }
      btn.style.visibility = 'hidden';
      btn.style.display = 'flex';
      next.set(i, { btn });
    }
    this.tags = next;
    this.labels.replaceChildren(...Array.from(next.values(), (t) => t.btn));
    for (const tag of next.values()) {
      tag.w = tag.btn.offsetWidth;
      tag.h = tag.btn.offsetHeight;
    }
  }
  makeDust() {
    // A cached point sprite gives each nearby neighborhood a soft particulate edge.
    const el = document.createElement('canvas');
    el.width = 640;
    el.height = 480;
    const c = el.getContext('2d'),
      rand = rng(2107);
    halo(c, 320, 240, 240, [
      [0, '#78caff22'],
      [0.3, '#67a8ff0c'],
      [1, '#849fff00'],
    ]);
    for (let i = 0; i < 770; i++) {
      const theta = rand() * Math.PI * 2,
        r = Math.pow(rand(), 1.25);
      const x = 320 + Math.cos(theta) * r * 308;
      const y = 240 + Math.sin(theta) * r * 205 + Math.sin(x / 110) * r * 27;
      const size = rand() ** 3 * 1.7 + 0.4;
      c.fillStyle = 'rgba(175,221,255,' + (1 - r) * rand() * 0.7 + ')';
      c.fillRect(x, y, size, size);
    }
    return el;
  }
  hit(x, y, touch) {
    // Every projected record participates, including the planes in the mist.
    return this.k.pick(this.base, this.scene.nodes.length, x, y, touch ? 19 : 9);
  }
  nextVisible(step) {
    // Traverse the projection buffer without creating a DOM control for every dot.
    const {
      scene: { nodes },
      points: p,
      w,
      h,
    } = this;
    let i = this.hover < 0 && step < 0 ? 0 : this.hover;
    for (let n = 0; n < nodes.length; n++) {
      i = (i + step + nodes.length) % nodes.length;
      const k = i * stride;
      if (p[k + 11] && p[k + 8] >= 0 && p[k + 8] < w && p[k + 9] >= 0 && p[k + 9] < h) return i;
    }
    return -1;
  }
  trace(route, arc) {
    const { ctx: c, points: p } = this;
    c.save();
    c.globalCompositeOperation = 'source-over';
    c.globalAlpha = 1;
    c.lineCap = 'round';
    c.strokeStyle = pathColor;
    c.lineWidth = 2.1;
    c.shadowColor = pathColor;
    c.shadowBlur = 8 * this.dpr;
    c.beginPath();
    // Follow the exact curves already on screen, including reverse traversals.
    // For a pruned intermediate, bridge the gap with a temporary hollow point.
    const gaps = [];
    for (let a = 0; a < route.length - 1;) {
      let b = a + 1;
      while (route[b] === -1) b++;
      const i = Math.min(route[a], route[b]),
        j = Math.max(route[a], route[b]);
      if (b === a + 1) {
        arc({ i, j, bend: edgeBend(p, i, j) });
      } else {
        const x = p[i * stride + 8],
          y = p[i * stride + 9];
        const tx = p[j * stride + 8],
          ty = p[j * stride + 9];
        c.moveTo(x, y);
        c.lineTo(tx, ty);
        for (let h = 1; h < b - a; h++) {
          const t = h / (b - a);
          gaps.push([mix(x, tx, t), mix(y, ty, t)]);
        }
      }
      a = b;
    }
    c.stroke();
    c.lineWidth = 1.4;
    c.fillStyle = '#101b2b';
    for (const [x, y] of gaps) {
      c.beginPath();
      c.arc(x, y, 4.5, 0, Math.PI * 2);
      c.fill();
      c.stroke();
    }
    c.restore();
  }
  // Keep the same records in sight while switching between radial focus and
  // a level, even when the two layouts use different orderings or zooms.
  capture() {
    const old = new Map();
    this.scene.nodes.forEach((n, i) => {
      const k = i * stride;
      old.set(n.id, this.points.slice(k + 8, k + 11));
    });
    return old;
  }
  interpolate({ old, t, direction }) {
    const {
      points: p,
      scene: { nodes },
      w,
      h,
    } = this;
    const swell = 1 + direction * 0.075 * Math.sin(t * Math.PI);
    for (let i = 0; i < nodes.length; i++) {
      const k = i * stride;
      const from = old.get(nodes[i].id);
      if (from) {
        for (let j = 0; j < 3; j++) p[k + 8 + j] = mix(from[j], p[k + 8 + j], t);
      } else p[k + 10] *= t;
      p[k + 8] = mix(w * 0.5, p[k + 8], swell);
      p[k + 9] = mix(h * 0.458, p[k + 9], swell);
      p[k + 11] = +(p[k + 8] > -80 && p[k + 8] < w + 80 && p[k + 9] > -80 && p[k + 9] < h + 80);
    }
  }
  draw(cam, flight, settled = true) {
    const {
      w,
      h,
      ctx: c,
      scene: { nodes },
      points: p,
      hover,
    } = this;
    const z = cam.zoom;
    this.k.project(this.base, nodes.length, w, h, cam.x, cam.y, z, cam.dx, cam.dy);
    if (this.scene.level && this.scene.count > 115 && ((!flight && settled) || !this.tags.size)) {
      const visible = this.candidates.filter((i) => p[i * stride + 11]).slice(0, 115);
      if (visible.length !== this.tags.size || visible.some((i) => !this.tags.has(i)) || !visible.length)
        this.measure(visible);
    }
    if (flight) this.interpolate(flight);
    c.clearRect(0, 0, w, h);
    this.fog.style.transform =
      'translate(' +
      clamp(cam.dx * 0.87 + cam.x * 0.03, -w * 0.05, w * 0.05) +
      'px,' +
      clamp(cam.dy * 0.87 + cam.y * 0.03, -h * 0.05, h * 0.05) +
      'px) scale(' +
      clamp(0.945 + 0.055 * z, 0.97, 1.19) +
      ')';
    this.fog.style.opacity = this.mist;
    this.tooltip.hidden = true;
    if (!this.link) this.tipLink = null;
    if (!nodes.length) return;
    const active = hover >= 0 ? this.adjacent[hover] : null;
    const { level, count } = this.scene;
    const density = level ? clamp(Math.sqrt(75 / count) * z, 0.31, 1) : 1;
    const route = !level && hover > 0 ? this.scene.paths.to(nodes[hover].id) : null;
    if (level) drawAtlasLinks(this);
    else this.drawFocusLinks(route, active);
    c.globalCompositeOperation = 'lighter';
    for (let i = level ? 0 : 1; i < nodes.length; i++) {
      const a = i * stride;
      if (nodes[i].hop !== 1 || p[a + 11] === 0 || (level && count > 42)) continue;
      const r = clamp(w * 0.19, 130, 310) * (0.86 + 0.14 * z);
      c.globalAlpha = level && count > 10 ? 0.35 : 0.79;
      c.save();
      c.translate(p[a + 8], p[a + 9]);
      c.rotate(((p[a + 2] % 70) - 35) / 33);
      c.drawImage(this.dust, -r, -r * 0.75, r * 2, r * 1.5);
      c.restore();
    }
    for (let i = nodes.length - 1; i >= 0; i--) {
      const a = i * stride;
      if (!p[a + 11]) continue;
      const n = nodes[i],
        x = p[a + 8],
        y = p[a + 9],
        r = p[a + 10],
        depth = p[a + 6];
      const hot = hover === i || this.link?.i === i || this.link?.j === i;
      const waypoint = route?.includes(i) && i !== 0;
      const fade =
        (this.link && !hot) || (active && !hot && !waypoint && !active.has(i) && (level || i !== 0))
          ? 0.41
          : 1;
      const clarity = clamp(1 - Math.abs(depth) * 0.91 + (z - 1) * 0.19, 0.1, 1);
      c.globalAlpha = fade * (hot || waypoint ? 1 : clarity * density);
      const sprite = this.glows.get(this.scene.styles.get(n.kind).color);
      const g = r * (hot ? 16 : n.hop < 2 ? 8 + 6 * density : 9);
      c.drawImage(sprite, x - g, y - g, 2 * g, 2 * g);
      if (n.hop > 1 && !hot && !waypoint) c.globalAlpha *= clarity;
      c.fillStyle = this.scene.styles.get(n.kind).color;
      c.beginPath();
      c.arc(x, y, r, 0, 2 * Math.PI);
      c.fill();
      if (waypoint) {
        c.globalCompositeOperation = 'source-over';
        c.strokeStyle = pathColor;
        c.lineWidth = 1.6;
        c.beginPath();
        c.arc(x, y, r + (hot ? 8 : 4), 0, 2 * Math.PI);
        c.stroke();
        c.globalCompositeOperation = 'lighter';
      }
      if (
        (!level && i === 0) ||
        (level && this.scene.projection.ids.length <= 7 && n.hop === 1) ||
        (hot && !waypoint)
      ) {
        c.globalAlpha = 0.72 * fade;
        c.strokeStyle = this.scene.styles.get(n.kind).color;
        c.lineWidth = 1;
        c.beginPath();
        c.arc(x, y, r + 8, 0, 2 * Math.PI);
        c.stroke();
        c.globalAlpha = 0.29 * fade;
        c.beginPath();
        c.arc(x, y, r + 14, 0, 2 * Math.PI);
        c.stroke();
      }
    }
    c.globalAlpha = 1;
    c.globalCompositeOperation = 'source-over';
    this.type(z, route);
    if (hover >= 0 && !this.tags.get(hover)?.show) {
      const el = this.tooltip,
        node = nodes[hover],
        k = hover * stride;
      el.textContent = this.scene.styles.get(node.kind).label + '  ·  ' + (node.preview || node.title);
      el.hidden = false;
      el.style.left = clamp(p[k + 8], 125, w - 125) + 'px';
      el.style.top = clamp(p[k + 9] - 18, 90, h - 20) + 'px';
    }
    // Soften geometry only behind visible text. Use a feathered mask to keep
    // the lettering free of bright dots and crossing edges.
    c.globalCompositeOperation = 'destination-out';
    for (const [i, t] of this.tags) {
      if (!t.show || (nodes[i].hop > 1 && !(route && t.hot))) continue;
      c.save();
      c.translate(t.left + t.w / 2, t.top + t.h * 0.5);
      c.scale(t.w * 0.82, t.h * 0.85);
      halo(c, 0, 0, 1, [
        [0, '#000000ea'],
        [0.5, '#000000ba'],
        [1, '#00000000'],
      ]);
      c.restore();
    }
    c.globalCompositeOperation = 'source-over';
  }
  drawFocusLinks(route, active) {
    const {
      scene: { edges, nodes },
      points: p,
      w,
      h,
      hover,
      ctx: c,
    } = this;
    // Draw the faintest branches together. Parent and provenance paths remain visible during a drag.
    const batches = [[], [], [], [], [], [], []];
    for (const e of edges) {
      const a = e.i * stride,
        b = e.j * stride;
      const x = p[a + 8],
        y = p[a + 9],
        tx = p[b + 8],
        ty = p[b + 9];
      if (
        Math.max(x, tx) < -80 ||
        Math.max(y, ty) < -80 ||
        Math.min(x, tx) > w + 80 ||
        Math.min(y, ty) > h + 80
      )
        continue;
      const hop = nodes[e.i].hop;
      const hot = hover === e.i || hover === e.j;
      const bucket = hot
        ? 6
        : hop === 0
          ? e.branch
            ? 5
            : 2
          : hop === 1
            ? e.branch
              ? 4
              : 3
            : e.branch && !this.scene.styles.get(nodes[e.j].kind).prominent
              ? 2
              : e.branch
                ? 1
                : 0;
      batches[bucket].push(e);
    }
    const arc = (e, shift = 0) => {
      const a = e.i * stride,
        b = e.j * stride;
      const x = p[a + 8],
        y = p[a + 9],
        tx = p[b + 8],
        ty = p[b + 9];
      const dx = tx - x,
        dy = ty - y,
        bend = e.bend + shift;
      c.moveTo(x, y);
      c.bezierCurveTo(
        x + dx * 0.34 - dy * bend,
        y + dy * 0.34 + dx * bend,
        x + dx * 0.71 - dy * bend * 0.65,
        y + dy * 0.71 + dx * bend * 0.65,
        tx,
        ty,
      );
    };
    c.globalCompositeOperation = 'lighter';
    for (let j = 0; j < batches.length; j++) {
      const batch = batches[j];
      if (!batch.length) continue;
      // A high-degree target can otherwise wash out the coral path.
      const secondary = route && j === 6;
      const strength = secondary
        ? 0.26
        : [0.046, 0.083, 0.158, 0.18, 0.33, 0.71, 0.91][j] * (active && j < 6 ? 0.52 : 1);
      c.strokeStyle = j === 6 ? '#d4eeff' : j >= 4 ? '#96c8eb' : '#809dda';
      c.lineWidth = secondary ? 0.9 : [0.55, 0.6, 0.65, 0.65, 0.77, 1.05, 1.38][j];
      c.globalAlpha = strength;
      c.beginPath();
      for (const e of batch) arc(e);
      c.stroke();
      if (j < 4 || secondary) continue;
      // Very fine, slightly separated filaments around the strongest connections.
      c.lineWidth = 0.58;
      c.globalAlpha = strength * 0.31;
      c.beginPath();
      for (const e of batch) {
        arc(e, 0.022);
        arc(e, -0.031);
        if (j >= 5) {
          arc(e, 0.052);
          arc(e, -0.072);
        }
      }
      c.stroke();
    }
    if (route) this.trace(route, arc);
  }
  type(zoom, route) {
    const {
      points: p,
      scene: { nodes },
      hover,
      w,
      h,
      mobile,
    } = this;
    const used = [];
    const maxExtra = mobile ? 4 : clamp(Math.round((w * h) / 118000), 5, 14);
    let extra = 0;
    for (const [i, tag] of this.tags) {
      const n = nodes[i],
        k = i * stride;
      const far = n.hop > 1,
        hot = hover === i || this.link?.i === i || this.link?.j === i,
        hub = !this.scene.level && !i;
      const level = this.scene.level;
      const landmark = level && !far && this.scene.projection.ids.length <= 7;
      const x = p[k + 8],
        y = p[k + 9];
      const semantic = this.scene.styles.get(n.kind).prominent;
      const labelW = tag.w,
        labelH = tag.h;
      let left = x - labelW / 2;
      let top = y + (landmark ? 16 : hub ? 25 : n.hop === 1 ? 8 : 4);
      if ((mobile || level) && !hub) {
        left = clamp(left, 4, w - labelW - 4);
        if (x < 0 || x > w) left = x - labelW / 2;
      }
      if (landmark && !mobile && x >= 122 && Math.abs(y - h * 0.5) < 150) left = Math.max(left, 125);
      if (!level && mobile && n.hop === 1 && y < p[9] - 10 && y > p[9] - 85) top = y - labelH - 8;
      const safe = (t) =>
        !level ||
        (t >= (this.h <= 570 ? 55 : mobile ? 94 : 83) &&
          t + labelH < h - (mobile || this.h <= 570 ? 104 : 73) &&
          (mobile || this.h <= 570 || left > 122 || Math.abs(t - h * 0.5) > 130));
      const visible =
        left + labelW > 0 &&
        left < w &&
        top + labelH > 0 &&
        top < h &&
        (!far ||
          hot ||
          (this.distant &&
            (level || semantic || zoom > 1.38) &&
            extra < maxExtra &&
            left > (mobile ? 6 : 112) &&
            left + labelW < w - 15 &&
            top > 72 &&
            top + labelH < h - 96));
      const margin = far ? 24 : level && this.scene.count > 40 ? 15 : 2;
      let overlap =
        visible &&
        used.some(
          (b) =>
            left < b.r + margin &&
            left + labelW > b.l - margin &&
            top < b.b + margin &&
            top + labelH > b.t - margin,
        );
      if ((overlap || !safe(top)) && !far && !hub && !(level && this.scene.count > 40)) {
        const alt = y - labelH - (landmark ? 16 : 10);
        if (
          safe(alt) &&
          !used.some(
            (b) => left < b.r + 2 && left + labelW > b.l - 2 && alt < b.b + 2 && alt + labelH > b.t - 2,
          )
        ) {
          top = alt;
          overlap = false;
        }
      }
      const show = visible && safe(top) && (!overlap || (hot && !level));
      if (!show) {
        if (tag.show !== false) tag.btn.style.visibility = 'hidden';
        tag.show = false;
        continue;
      }
      if (far) extra++;
      used.push({
        l: left,
        r: left + labelW,
        t: Math.min(y - 12, top - 3),
        b: Math.max(y + 10, top + labelH),
      });
      const traced = route?.includes(i) && !hub;
      const opacity =
        hot || traced
          ? 1
          : (far ? clamp(0.55 + (zoom - 1) * 0.32, 0.28, 0.93) : 1) *
            (this.link || (hover >= 0 && (level || i) && !this.adjacent[hover].has(i)) ? 0.59 : 1);
      const blur = far && !hot && !traced ? clamp((1.47 - zoom) * 1.34, 0, 1.7) : 0;
      const el = tag.btn;
      el.style.transform = 'translate(' + left + 'px,' + top + 'px)';
      if (tag.opacity !== opacity) el.style.opacity = opacity;
      if (tag.blur !== blur) el.style.filter = blur ? 'blur(' + blur + 'px)' : '';
      if (tag.hot !== hot) el.classList.toggle('hot', hot);
      if (!tag.show) el.style.visibility = 'visible';
      tag.show = true;
      tag.top = top;
      tag.left = left;
      tag.hot = hot;
      tag.opacity = opacity;
      tag.blur = blur;
    }
  }
}
