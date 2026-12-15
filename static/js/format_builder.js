/* Format builder: sends the unsaved values to POST /api/formats/geometry/ and draws what the server returns.
   No business rule here: figures are displayed as returned (display rounding only), the drawing uses server coordinates. */
(function () {
  var form = document.getElementById('format-form');
  if (!form) return;
  var NS = 'http://www.w3.org/2000/svg', NBSP = '\u202f';
  var FIELDS = { sheet: 'id_sheet', diameter_mm: 'id_diameter_mm', height_mm: 'id_height_mm', seam_overlap_mm: 'id_seam_overlap_mm',
                 web_mm: 'id_web_mm', calibrated_flans_per_sheet: 'id_calibrated_flans_per_sheet' };
  var FLAGS = { ok: ['badge-conforme', 'bi-check-circle', gettext('Conforme')], opportunity: ['badge-opportunite', 'bi-lightbulb', gettext('Opportunité')],
                error: ['badge-impossible', 'bi-x-octagon', gettext('Impossible')] };
  var $ = function (id) { return document.getElementById(id); };
  var out = function (name) { return document.querySelector('[data-out="' + name + '"]'); };
  var token = form.querySelector('[name=csrfmiddlewaretoken]').value, seq = 0, timer = null;

  function fmt(value, places) {
    return new Intl.NumberFormat('fr-FR', { minimumFractionDigits: places, maximumFractionDigits: places }).format(Number(value)).replace(/\u00a0/g, NBSP);
  }
  function el(name, attrs, parent) {
    var n = document.createElementNS(NS, name);
    for (var k in attrs) n.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(n);
    return n;
  }
  function show(state) {
    $('pv-empty').hidden = state !== 'empty'; $('pv-error').hidden = state !== 'error'; $('pv-body').hidden = state !== 'body';
    if (state !== 'body') $('pv-flag').textContent = '';
  }
  function payload() {
    var body = {};
    for (var key in FIELDS) { var f = $(FIELDS[key]); if (f && f.value !== '') body[key] = f.value; }
    return (body.sheet && body.diameter_mm && body.height_mm) ? body : null;
  }
  function draw(data) {
    var host = $('pv-svg'); host.textContent = '';
    var W = data.sheet.W, L = data.sheet.L;
    var svg = el('svg', { viewBox: '0 0 ' + W + ' ' + L, preserveAspectRatio: 'xMidYMid meet', role: 'img', 'aria-label': gettext('Imbrication des flans sur la feuille') }, host);
    var defs = el('defs', {}, svg), p = el('pattern', { id: 'pv-trim', width: 6, height: 6, patternUnits: 'userSpaceOnUse' }, defs);
    el('path', { d: 'M0 0L6 6M6 0L0 6', stroke: '#ea580c', 'stroke-width': 1 }, p);
    el('rect', { x: 0, y: 0, width: W, height: L, fill: 'url(#pv-trim)' }, svg);
    (data.pieces || []).forEach(function (c) {
      el('rect', { x: c.x, y: c.y, width: c.w, height: c.h, fill: '#e6f2f0', stroke: '#0f766e', 'stroke-width': 1, 'vector-effect': 'non-scaling-stroke' }, svg);
    });
    el('rect', { x: 0, y: 0, width: W, height: L, fill: 'none', stroke: '#0f172a', 'stroke-width': 2, 'vector-effect': 'non-scaling-stroke' }, svg);
  }
  function render(data) {
    show('body'); draw(data);
    out('thickness').textContent = new Intl.NumberFormat('fr-FR', { maximumFractionDigits: 3 }).format(Number(data.sheet.t));
    out('flan').textContent = fmt(data.flan_width_mm, 1) + ' × ' + fmt(data.flan_height_mm, 1);
    out('n_geo').textContent = fmt(data.n_geo, 0);
    out('layout').textContent = data.cols + ' × ' + data.rows;
    var f = FLAGS[data.flag], chip = $('pv-flag'); chip.textContent = '';
    if (f && data.n_cal) {
      var b = document.createElement('span'); b.className = 'badge-app ' + f[0];
      var i = document.createElement('i'); i.className = 'bi ' + f[1]; b.appendChild(i); b.appendChild(document.createTextNode(f[2]));
      chip.appendChild(b);
    }
    $('pv-overlap-wrap').hidden = !data.max_overlap_mm;
    if (data.max_overlap_mm) out('max_overlap').textContent = fmt(data.max_overlap_mm, 2);
    var has = !!data.loss; $('pv-loss').hidden = $('pv-legend').hidden = !has;
    if (has) {
      ['net', 'seam', 'trim'].forEach(function (k, n) {
        $('pv-loss').children[n].style.inlineSize = data.loss[k] + '%';
        out('loss_' + k).textContent = fmt(data.loss[k], 2) + NBSP + '%';
      });
    }
  }
  function refresh() {
    var body = payload(), mine = ++seq;
    if (!body) return show('empty');
    fetch(form.dataset.api, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, json: j }; }); })
      .then(function (res) {
        if (mine !== seq) return;                       // a newer request superseded this one
        if (!res.ok) { $('pv-error-text').textContent = res.json.error || gettext('Calcul impossible.'); return show('error'); }
        render(res.json);
      })
      .catch(function () { if (mine === seq) { $('pv-error-text').textContent = gettext('Le serveur ne répond pas.'); show('error'); } });
  }
  /* sheet summary: thickness field + one line under it (values come from the option's data-* attributes) */
  function sheetInfo() {
    var sel = $('id_sheet'), t = $('id_sheet_thickness'); if (!sel || !t) return;
    var o = sel.options[sel.selectedIndex], line = $('sheet-summary');
    if (!line) {
      line = document.createElement('div'); line.id = 'sheet-summary'; line.className = 'help-text';
      t.parentNode.appendChild(line);
    }
    if (!o || !o.value || !o.dataset.thickness) { t.value = ''; line.textContent = ''; return; }
    var n = function (v) { return fmt(v, v.indexOf('.') >= 0 ? v.split('.')[1].length : 0); };
    t.value = n(o.dataset.thickness);
    line.textContent = o.dataset.nature && o.dataset.natureLabel ? o.dataset.natureLabel + (o.dataset.grade ? ' · ' + o.dataset.grade : '') + ' · ' +
      n(o.dataset.width) + ' × ' + n(o.dataset.length) + ' mm · ' + fmt(o.dataset.mass, 3) + ' kg' : '';
  }
  var sheetSel = $('id_sheet'); if (sheetSel) sheetSel.addEventListener('change', sheetInfo);
  sheetInfo();
  form.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(refresh, 300); });
  refresh();
})();
