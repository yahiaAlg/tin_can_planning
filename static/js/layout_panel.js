/* Layout comparison panel: draws the circles returned by the server (no calculation here). */
(function () {
  var el = document.getElementById('layout-data');
  if (!el) return;
  var data = JSON.parse(el.textContent), NS = 'http://www.w3.org/2000/svg';
  var f = function (x) { return parseFloat(x); };
  function node(name, attrs, parent) {
    var n = document.createElementNS(NS, name);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n); return n;
  }
  function draw(host, geo, kind) {
    var W = f(geo.sheet.W), L = f(geo.sheet.L), r = f(geo.r);
    var svg = node('svg', { viewBox: '0 0 ' + W + ' ' + L, preserveAspectRatio: 'xMidYMid meet', role: 'img',
      'aria-label': 'Disposition ' + (kind === 'hex' ? 'en quinconce' : 'droite') });
    svg.style.cssText = 'width:100%;height:220px;display:block';
    var defs = node('defs', {}, svg);
    var sk = node('pattern', { id: 'sk-' + kind + host.dataset.end, width: 5, height: 5, patternUnits: 'userSpaceOnUse', patternTransform: 'rotate(45)' }, defs);
    node('line', { x1: 0, y1: 0, x2: 0, y2: 5, stroke: '#64748b', 'stroke-width': 1 }, sk);
    var tr = node('pattern', { id: 'tr-' + kind + host.dataset.end, width: 6, height: 6, patternUnits: 'userSpaceOnUse' }, defs);
    node('path', { d: 'M0 0L6 6M6 0L0 6', stroke: '#ea580c', 'stroke-width': 1 }, tr);
    var id = kind + host.dataset.end;
    node('rect', { x: 0, y: 0, width: W, height: L, fill: 'url(#tr-' + id + ')' }, svg);
    var cell = geo['cell_' + (kind === 'hex' ? 'hex' : 'straight')], list = geo[kind], d = '';
    if (cell) {                                                    // cell of every circle: hexagon (quinconce) or square (droite), clipped to the sheet
      var clip = node('clipPath', { id: 'cl-' + id }, defs); node('rect', { x: 0, y: 0, width: W, height: L }, clip);
      list.forEach(function (c) {
        var cx = f(c.cx), cy = f(c.cy);
        if (cell.shape === 'hexagon') {
          var R = f(cell.circumradius), a = f(cell.angle || 0);
          for (var k = 0; k < 6; k++) { var t = (a + 30 + 60 * k) * Math.PI / 180; d += (k ? 'L' : 'M') + (cx + R * Math.cos(t)).toFixed(2) + ' ' + (cy + R * Math.sin(t)).toFixed(2); }
          d += 'z';
        } else { var p = f(cell.pitch); d += 'M' + (cx - p / 2) + ' ' + (cy - p / 2) + 'h' + p + 'v' + p + 'h' + (-p) + 'z'; }
      });
      var g = node('g', { 'clip-path': 'url(#cl-' + id + ')' }, svg);
      node('path', { d: d, fill: '#fff' }, g); node('path', { d: d, fill: 'url(#sk-' + id + ')' }, g);
      node('path', { d: d, fill: 'none', stroke: '#64748b', 'stroke-width': 1, 'vector-effect': 'non-scaling-stroke' }, g);
    }
    geo[kind].forEach(function (c) {
      node('circle', { cx: f(c.cx), cy: f(c.cy), r: f(r), fill: 'rgba(15,118,110,.16)', stroke: c.diff ? '#1d4ed8' : '#0f766e',
        'stroke-width': 1, 'stroke-dasharray': c.diff ? '4 3' : 'none', 'vector-effect': 'non-scaling-stroke' }, svg);
    });
    node('rect', { x: 0, y: 0, width: W, height: L, fill: 'none', stroke: '#0f172a', 'stroke-width': 2, 'vector-effect': 'non-scaling-stroke' }, svg);
    host.appendChild(svg);
  }
  document.querySelectorAll('.layout-svg').forEach(function (host) {
    var geo = data[parseInt(host.dataset.end, 10)];
    if (geo) draw(host, geo, host.dataset.layout);
  });
  var select = document.getElementById('layout-end');
  if (select) select.addEventListener('change', function () {
    document.querySelectorAll('.layout-section').forEach(function (s) { s.hidden = s.dataset.index !== select.value; });
  });
})();
