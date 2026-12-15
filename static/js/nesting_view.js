/* Nesting renderer (DS §7.1). It draws the shapes returned by /api/orders/{id}/nesting/ and /api/calc/preview/;
   it holds no business rule: no count, area or mass is computed here. Coordinates are in mm, the viewBox is the sheet
   plus a margin for the dimension lines. Colours are literal so an exported SVG looks the same anywhere. */
(function () {
  var NS = 'http://www.w3.org/2000/svg', seq = 0;
  var C = { net: '#0f766e', netFill: 'rgba(15,118,110,.16)', seam: '#7c3aed', skeleton: '#64748b', trim: '#ea580c',
            unprinted: '#0891b2', diff: '#1d4ed8', sheet: '#0f172a', accent: '#0f766e' };
  var f = function (x) { return parseFloat(x); };
  function fmt(v, p) { return new Intl.NumberFormat('fr-FR', { minimumFractionDigits: p, maximumFractionDigits: p }).format(Number(v)).replace(/[\u00a0\u202f]/g, '\u202f'); }
  function el(name, attrs, parent) {
    var n = document.createElementNS(NS, name);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  var stroke = function (color, w, extra) {
    var o = { stroke: color, 'stroke-width': w, 'vector-effect': 'non-scaling-stroke' };
    for (var k in extra || {}) o[k] = extra[k];
    return o;
  };
  var rectPath = function (x, y, w, h) { return 'M' + x + ' ' + y + 'h' + w + 'v' + h + 'h' + (-w) + 'z'; };
  var DEG = Math.PI / 180;
  /* hexagonal cell around a circle: circumradius R, `angle` 0 = pointy-top, 30 = flat-top (from the server) */
  var hexPath = function (cx, cy, R, angle) {
    var d = '';
    for (var k = 0; k < 6; k++) {
      var t = (angle + 30 + 60 * k) * DEG;
      d += (k ? 'L' : 'M') + (cx + R * Math.cos(t)).toFixed(2) + ' ' + (cy + R * Math.sin(t)).toFixed(2);
    }
    return d + 'z';
  };
  var squareCell = function (cx, cy, p) { return rectPath(cx - p / 2, cy - p / 2, p, p); };
  var circlePath = function (cx, cy, r) { return 'M' + (cx - r) + ' ' + cy + 'a' + r + ' ' + r + ' 0 1 0 ' + (2 * r) + ' 0a' + r + ' ' + r + ' 0 1 0 ' + (-2 * r) + ' 0z'; };

  function View(host, opts) {
    this.host = host; this.opts = opts || {}; this.base = null; this.vb = null; this.shapes = []; this.svg = null;
    this.tip = document.createElement('div');
    this.tip.className = 'nesting-tip'; this.tip.hidden = true; this.id = 'nv' + (++seq);
    if (this.opts.interactive) this.bind();
  }

  View.prototype.clear = function () {
    this.host.textContent = ''; this.shapes = []; this.hl = null; this.host.appendChild(this.tip); this.tip.hidden = true;
  };

  View.prototype.frame = function (W, L) {
    var m = Math.max(W, L) * 0.07;
    this.base = [-m, -m, W + 2 * m, L + 2 * m]; this.vb = this.base.slice(); this.m = m;
    var svg = el('svg', { viewBox: this.vb.join(' '), preserveAspectRatio: 'xMidYMid meet', role: 'img' }, null);
    this.host.insertBefore(svg, this.tip); this.svg = svg; return svg;
  };

  View.prototype.dimensions = function (svg, W, L) {
    var m = this.m, a = m * 0.14, fs = m * 0.3, g = el('g', { 'font-family': 'Inter, sans-serif', 'font-size': fs, 'text-anchor': 'middle' }, svg);
    var line = function (x1, y1, x2, y2) { el('line', stroke(C.sheet, 1, { x1: x1, y1: y1, x2: x2, y2: y2 }), g); };
    var arrow = function (pts) { el('polygon', { points: pts, fill: C.sheet }, g); };
    var yy = -m * 0.5, xx = -m * 0.5;
    line(0, yy, W, yy); line(0, yy - a, 0, yy + a); line(W, yy - a, W, yy + a);
    arrow(a * 1.6 + ',' + yy + ' 0,' + (yy - a * 0.6) + ' 0,' + (yy + a * 0.6));
    arrow((W - a * 1.6) + ',' + yy + ' ' + W + ',' + (yy - a * 0.6) + ' ' + W + ',' + (yy + a * 0.6));
    var wl = fmt(W, 0) + ' mm', tw = wl.length * fs * 0.62;
    el('rect', { x: W / 2 - tw / 2, y: yy - fs * 0.75, width: tw, height: fs * 1.5, fill: '#fff' }, g);
    el('text', { x: W / 2, y: yy + fs * 0.35, fill: C.sheet }, g).textContent = wl;
    line(xx, 0, xx, L); line(xx - a, 0, xx + a, 0); line(xx - a, L, xx + a, L);
    arrow(xx + ',' + (a * 1.6) + ' ' + (xx - a * 0.6) + ',0 ' + (xx + a * 0.6) + ',0');
    arrow(xx + ',' + (L - a * 1.6) + ' ' + (xx - a * 0.6) + ',' + L + ' ' + (xx + a * 0.6) + ',' + L);
    var ll = fmt(L, 0) + ' mm', tl = ll.length * fs * 0.62;
    var t = el('g', { transform: 'translate(' + xx + ' ' + (L / 2) + ') rotate(-90)' }, g);
    el('rect', { x: -tl / 2, y: -fs * 0.75, width: tl, height: fs * 1.5, fill: '#fff' }, t);
    el('text', { x: 0, y: fs * 0.35, fill: C.sheet }, t).textContent = ll;
  };

  /* geo: one entry of the nesting geometry (body, bottom_end or top_lid). opts.diff shows the extra geometric pieces. */
  View.prototype.draw = function (geo, opts) {
    opts = opts || {}; this.clear();
    var W = f(geo.sheet.W), L = f(geo.sheet.L), svg = this.frame(W, L), id = this.id;
    var defs = el('defs', {}, svg);
    var tr = el('pattern', { id: id + '-trim', width: 6, height: 6, patternUnits: 'userSpaceOnUse' }, defs);
    el('path', { d: 'M0 0L6 6M6 0L0 6', stroke: C.trim, 'stroke-width': 1 }, tr);
    var sk = el('pattern', { id: id + '-skel', width: 5, height: 5, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' }, defs);
    el('line', { x1: 0, y1: 0, x2: 0, y2: 5, stroke: C.skeleton, 'stroke-width': 1 }, sk);
    el('rect', { x: 0, y: 0, width: W, height: L, fill: '#fff' }, svg);
    el('rect', { x: 0, y: 0, width: W, height: L, fill: 'url(#' + id + '-trim)' }, svg);

    var pieces = geo.pieces || [], round = pieces.length && pieces[0].r !== undefined, shapes = [];
    pieces.forEach(function (p, i) {
      shapes.push(round ? { kind: 'c', cx: f(p.cx), cy: f(p.cy), r: f(p.r), id: p.id || i + 1 }
                        : { kind: 'r', x: f(p.x), y: f(p.y), w: f(p.w), h: f(p.h), id: p.id || i + 1, rot: !!p.rotated,
                            ow: p.overlap ? f(p.overlap.w) : 0, uw: p.unprinted ? f(p.unprinted.w) : 0 });
    });
    this.shapes = shapes;
    var cell = geo.cell;
    if (!cell && round && shapes.length) {                         // result frozen before the cell shape was stored: web = 0 assumed
      var r2 = shapes[0].r * 2;
      cell = /staggered/.test(geo.layout || '') ? { shape: 'hexagon', circumradius: r2 / Math.sqrt(3), angle: 0 } : { shape: 'square', pitch: r2 };
    }
    if (round && shapes.length && cell) {                       // geometric loss: the cell of every circle (hexagon when staggered, square when straight)
      var clip = el('clipPath', { id: id + '-clip' }, defs), cells = '';
      el('rect', { x: 0, y: 0, width: W, height: L }, clip);
      var spare = (geo.spare || []).map(function (p) { return { cx: f(p.cx), cy: f(p.cy), r: f(p.r) }; });
      shapes.concat(spare).forEach(function (s) {
        cells += cell.shape === 'hexagon' ? hexPath(s.cx, s.cy, f(cell.circumradius), f(cell.angle || 0)) : squareCell(s.cx, s.cy, f(cell.pitch));
      });
      var cg = el('g', { 'clip-path': 'url(#' + id + '-clip)' }, svg);
      el('path', { d: cells, fill: '#fff' }, cg);
      el('path', { d: cells, fill: 'url(#' + id + '-skel)' }, cg);
      el('path', stroke(C.skeleton, 1, { d: cells, fill: 'none' }), cg);
      if (spare.length) {                                           // positions that fit geometrically but are not used by the calibrated count
        var sp = ''; spare.forEach(function (s) { sp += circlePath(s.cx, s.cy, s.r); });
        el('path', stroke(C.skeleton, 1, { d: sp, fill: '#fff', 'stroke-dasharray': '3 3' }), svg);
      }
    }
    var net = '', seam = '', unp = '';
    shapes.forEach(function (s) {                                   // one <path> per category: scales to hundreds of pieces (N-5)
      if (s.kind === 'c') { net += circlePath(s.cx, s.cy, s.r); return; }
      net += rectPath(s.x, s.y, s.w, s.h);
      if (s.ow) {                                                   // soldering stripe: uncoated, ow/2 on each of the two weld edges (5 + 5 mm for w = 10)
        var e = s.ow / 2;
        seam += s.rot ? rectPath(s.x, s.y, s.w, e) + rectPath(s.x, s.y + s.h - e, s.w, e)
                      : rectPath(s.x, s.y, e, s.h) + rectPath(s.x + s.w - e, s.y, e, s.h);
      }
      if (s.uw) unp += s.rot ? rectPath(s.x, s.y + s.h - s.uw, s.w, s.uw) : rectPath(s.x + s.w - s.uw, s.y, s.uw, s.h);
    });
    if (net) { el('path', { d: net, fill: '#fff' }, svg); el('path', stroke(C.net, 1, { d: net, fill: C.netFill }), svg); }   // opaque base: the trim hatch must not show through pieces
    if (seam) el('path', { d: seam, fill: C.seam, 'fill-opacity': 0.8 }, svg);
    if (unp) el('path', stroke(C.unprinted, 1, { d: unp, fill: 'none', 'stroke-dasharray': '2 3' }), svg);
    if (opts.bands !== false && !round && (geo.slits || []).length) {   // slitter lines between the bands (FS §7.5), dashed over the pieces
      var sl = ''; geo.slits.forEach(function (l) { sl += 'M' + f(l.x1) + ' ' + f(l.y1) + 'L' + f(l.x2) + ' ' + f(l.y2); });
      el('path', stroke(C.accent, 1, { d: sl, fill: 'none', 'stroke-dasharray': '8 4', 'vector-effect': 'non-scaling-stroke' }), svg);
    }
    var extra = opts.diff && geo.comparison ? geo.comparison.geometric_only_pieces || [] : [];
    if (extra.length) {
      var d = ''; extra.forEach(function (p) { d += rectPath(f(p.x), f(p.y), f(p.w), f(p.h)); });
      el('path', stroke(C.diff, 1, { d: d, fill: 'none', 'stroke-dasharray': '4 3' }), svg);
    }
    el('rect', stroke(C.sheet, 2, { x: 0, y: 0, width: W, height: L, fill: 'none' }), svg);
    this.dimensions(svg, W, L);
    this.hl = el('g', { 'pointer-events': 'none' }, svg);
    svg.setAttribute('aria-label', (cell ? (cell.shape === 'hexagon' ? gettext('Disposition en quinconce (cellules hexagonales). ') : gettext('Disposition droite (cellules carrées). ')) : '') + interpolate(gettext('Dessin de la feuille %(w)s × %(l)s mm, %(n)s pièces'), {w: fmt(W, 0), l: fmt(L, 0), n: shapes.length}, true));
    return shapes.length;
  };

  /* Blocking case (W-NOFIT): sheet outline and the message, no pieces. */
  View.prototype.empty = function (W, L, message) {
    this.clear(); W = f(W) || 1000; L = f(L) || 1000;
    var svg = this.frame(W, L);
    el('rect', stroke(C.sheet, 2, { x: 0, y: 0, width: W, height: L, fill: '#fff' }), svg);
    var t = el('text', { x: W / 2, y: L / 2, 'text-anchor': 'middle', 'font-family': 'Inter, sans-serif', 'font-size': Math.max(W, L) * 0.035, fill: '#dc2626' }, svg);
    t.textContent = message;
    this.dimensions(svg, W, L);
  };

  View.prototype.reset = function () { if (this.base) { this.vb = this.base.slice(); this.apply(); } };
  View.prototype.apply = function () { this.svg.setAttribute('viewBox', this.vb.join(' ')); };
  View.prototype.zoom = function (k, cx, cy) {                       // k > 1 zooms in around (cx, cy) in sheet coordinates
    var b = this.base, v = this.vb, w = v[2] / k, h = v[3] / k;
    w = Math.min(b[2], Math.max(b[2] / 20, w)); h = w * b[3] / b[2];
    if (cx === undefined) { cx = v[0] + v[2] / 2; cy = v[1] + v[3] / 2; }
    var rx = (cx - v[0]) / v[2], ry = (cy - v[1]) / v[3];
    this.vb = [cx - rx * w, cy - ry * h, w, h]; this.apply();
  };
  View.prototype.pan = function (dx, dy) { this.vb[0] -= dx; this.vb[1] -= dy; this.apply(); };
  View.prototype.point = function (e) {
    var p = this.svg.createSVGPoint(); p.x = e.clientX; p.y = e.clientY;
    return p.matrixTransform(this.svg.getScreenCTM().inverse());
  };
  View.prototype.hit = function (p) {
    for (var i = 0; i < this.shapes.length; i++) {
      var s = this.shapes[i];
      if (s.kind === 'c' ? Math.pow(p.x - s.cx, 2) + Math.pow(p.y - s.cy, 2) <= s.r * s.r
                         : p.x >= s.x && p.x <= s.x + s.w && p.y >= s.y && p.y <= s.y + s.h) return s;
    }
    return null;
  };

  View.prototype.bind = function () {
    var self = this, host = this.host, drag = null;
    host.addEventListener('wheel', function (e) {
      if (!self.svg) return; e.preventDefault();
      var p = self.point(e); self.zoom(e.deltaY < 0 ? 1.18 : 1 / 1.18, p.x, p.y);
    }, { passive: false });
    host.addEventListener('pointerdown', function (e) { if (self.svg) { drag = { x: e.clientX, y: e.clientY }; host.setPointerCapture(e.pointerId); } });
    host.addEventListener('pointerup', function () { drag = null; });
    host.addEventListener('pointermove', function (e) {
      if (!self.svg) return;
      if (drag) {
        var k = self.svg.getScreenCTM().a; self.pan((e.clientX - drag.x) / k, (e.clientY - drag.y) / k);
        drag = { x: e.clientX, y: e.clientY }; return;
      }
      var s = self.hit(self.point(e)); self.highlight(s, e);
    });
    host.addEventListener('pointerleave', function () { self.highlight(null); });
    host.addEventListener('dblclick', function () { self.reset(); });
    host.addEventListener('keydown', function (e) {
      if (!self.svg) return;
      var step = self.vb[2] * 0.1, handled = true;
      if (e.key === 'ArrowLeft') self.pan(step, 0); else if (e.key === 'ArrowRight') self.pan(-step, 0);
      else if (e.key === 'ArrowUp') self.pan(0, step); else if (e.key === 'ArrowDown') self.pan(0, -step);
      else if (e.key === '+' || e.key === '=') self.zoom(1.25); else if (e.key === '-' || e.key === '\u2212') self.zoom(1 / 1.25);
      else if (e.key === '0') self.reset(); else handled = false;
      if (handled) e.preventDefault();
    });
  };

  View.prototype.highlight = function (s, e) {
    if (!this.hl) return;
    this.hl.textContent = '';
    if (!s) { this.tip.hidden = true; return; }
    if (s.kind === 'c') el('circle', stroke(C.accent, 2, { cx: s.cx, cy: s.cy, r: s.r, fill: 'none' }), this.hl);
    else el('rect', stroke(C.accent, 2, { x: s.x, y: s.y, width: s.w, height: s.h, fill: 'none' }), this.hl);
    this.tip.textContent = s.kind === 'c' ? interpolate(gettext('Pièce %(id)s · Ø %(d)s mm'), {id: s.id, d: fmt(s.r * 2, 1)}, true)
                                          : interpolate(gettext('Flan %(id)s · %(w)s × %(h)s mm'), {id: s.id, w: fmt(s.w, 1), h: fmt(s.h, 1)}, true);
    var r = this.host.getBoundingClientRect();
    this.tip.style.left = (e.clientX - r.left + 12) + 'px'; this.tip.style.top = (e.clientY - r.top + 12) + 'px'; this.tip.hidden = false;
  };

  /* Serialised drawing at full size (reset view) for the SVG / PNG buttons. */
  View.prototype.markup = function () {
    if (!this.svg) return null;
    var keep = this.vb.slice(); this.vb = this.base.slice(); this.apply();
    var clone = this.svg.cloneNode(true); this.vb = keep; this.apply();
    var g = clone.querySelector('g[pointer-events]'); if (g) g.textContent = '';
    clone.setAttribute('width', 1600); clone.setAttribute('height', Math.round(1600 * this.base[3] / this.base[2]));
    return new XMLSerializer().serializeToString(clone);
  };

  window.NestingView = { mount: function (host, opts) { return new View(host, opts); }, fmt: fmt };
})();
