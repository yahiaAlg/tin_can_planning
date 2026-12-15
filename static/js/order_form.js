/* Order form: live preview through POST /api/calc/preview/ (stateless, nothing saved). The server computes;
   this file only sends the inputs, formats the returned figures and draws the returned geometry. */
(function () {
  var form = document.getElementById('order-form');
  if (!form || !window.NestingView) return;
  var NV = window.NestingView, NBSP = '\u202f';
  var $ = function (id) { return document.getElementById(id); };
  var out = function (name) { return document.querySelector('[data-out="' + name + '"]'); };
  var token = form.querySelector('[name=csrfmiddlewaretoken]').value, seq = 0, timer = null;
  var view = NV.mount($('op-nesting'), { interactive: false });
  var ICON = { error: ['alert-err', 'bi-x-octagon'], warning: ['alert-warn', 'bi-exclamation-triangle'], info: ['alert-info', 'bi-info-circle'] };

  var last = null;
  var LEGEND = {
    body: [['net', 'Flan net'], ['seam', 'Marge non vernie (soudure)'], ['trim', 'Rognure']],
    end: [['net', gettext('Pièce utilisée')], ['skeleton', gettext('Squelette / emplacement libre (étalonnage)')], ['trim', gettext('Marge de feuille')]]
  };
  /* Schematic (not to scale) of one flan: the two uncoated soldering margins, each half of the overlap w */
  function flanInset(geo) {
    var NS = 'http://www.w3.org/2000/svg', p = geo.pieces[0] || {}, w = geo.seam_margin ? geo.seam_margin.total : (p.overlap ? parseFloat(p.overlap.w) : 0);
    var each = w / 2, fw = geo.flan ? parseFloat(geo.flan.w) : 0, fh = geo.flan ? parseFloat(geo.flan.h) : 0;
    var svg = document.createElementNS(NS, 'svg'); svg.setAttribute('viewBox', '0 0 320 96'); svg.setAttribute('class', 'flan-inset');
    svg.setAttribute('role', 'img'); svg.setAttribute('aria-label', gettext('Schéma d’un flan avec ses deux marges non vernies de soudure'));
    function add(tag, attrs, text) { var e = document.createElementNS(NS, tag); for (var k in attrs) e.setAttribute(k, attrs[k]); if (text) e.textContent = text; svg.appendChild(e); return e; }
    add('rect', { x: 30, y: 14, width: 260, height: 54, fill: 'rgba(15,118,110,.16)', stroke: '#0f766e' });
    add('rect', { x: 30, y: 14, width: 26, height: 54, fill: '#7c3aed', 'fill-opacity': .8 });
    add('rect', { x: 264, y: 14, width: 26, height: 54, fill: '#7c3aed', 'fill-opacity': .8 });
    add('text', { x: 43, y: 86, 'text-anchor': 'middle', 'font-size': 10, fill: 'currentColor' }, NV.fmt(each, 1) + ' mm');
    add('text', { x: 277, y: 86, 'text-anchor': 'middle', 'font-size': 10, fill: 'currentColor' }, NV.fmt(each, 1) + ' mm');
    add('text', { x: 160, y: 45, 'text-anchor': 'middle', 'font-size': 11, fill: 'currentColor' }, fw ? interpolate(gettext('flan %(w)s × %(h)s mm'), {w: NV.fmt(fw, 1), h: NV.fmt(fh, 1)}, true) : gettext('flan'));
    add('text', { x: 160, y: 10, 'text-anchor': 'middle', 'font-size': 9, fill: '#64748b' }, gettext('non verni (soudure) · schéma hors échelle'));
    return svg;
  }
  function currentTab() { var r = document.querySelector('input[name="op-view"]:checked'); return r ? r.value : 'body'; }
  function setTab(name) { var r = $('op-view-' + name); if (r) r.checked = true; }
  function drawView() {                              // draws the tab chosen above the canvas from the last server answer
    var tab = currentTab(), geo = last && last[tab], cap = $('op-caption'), lg = $('op-legend');
    cap.textContent = ''; lg.textContent = '';
    if (!geo) { view.clear(); cap.textContent = gettext('Aucun dessin pour cette pièce.'); return; }
    view.draw(geo, {});
    (tab === 'body' ? LEGEND.body : LEGEND.end).forEach(function (it) {
      var span = node('span'), sw = node('i', 'sw ' + it[0]); span.appendChild(sw); span.appendChild(document.createTextNode(it[1])); lg.appendChild(span);
    });
    var inset = $('op-inset'); inset.textContent = '';
    if (tab === 'body') inset.appendChild(flanInset(geo));
    if (tab === 'body') {
      var m = geo.seam_margin, each = m ? m.each : (geo.pieces[0] && geo.pieces[0].overlap ? parseFloat(geo.pieces[0].overlap.w) / 2 : null);
      cap.textContent = interpolate(gettext('%(n)s flans par feuille'), {n: NV.fmt(geo.pieces.length, 0)}, true) + (each !== null ? interpolate(gettext(' · marges non vernies de soudure : %(a)s mm à gauche + %(b)s mm à droite'), {a: NV.fmt(each, 1), b: NV.fmt(each, 1)}, true) : '');
    } else {
      var hex = geo.cell && geo.cell.shape === 'hexagon';
      cap.textContent = (geo.reference || (tab === 'bottom_end' ? gettext('Fond') : gettext('Couvercle'))) + ' · ' + (hex ? gettext('quinconce : cellules hexagonales') : gettext('droite : cellules carrées')) + ' · ' + interpolate(gettext('%(n)s pièces par feuille'), {n: NV.fmt(geo.pieces.length, 0)}, true);
    }
  }
  function show(state) {
    $('op-empty').hidden = state !== 'empty'; $('op-error').hidden = state !== 'error'; $('op-body').hidden = state !== 'body';
    if (state !== 'body') $('op-approval').textContent = '';
  }
  function checked(name) { var r = form.querySelector('input[name="' + name + '"]:checked'); return r ? r.value : undefined; }
  function payload() {
    var q = $('id_quantity').value, fmtId = $('id_can_format').value;
    if (!fmtId || !q || parseInt(q, 10) < 1) return null;
    var body = { format: fmtId, quantity: q, tolerance_pct: $('id_scrap_tolerance_pct').value || '0',
                 layout: checked('nesting_layout') || 'straight', rounding_mode: checked('rounding_mode') || 'calibration' };
    if ($('id_print_spec').value) body.print_spec = $('id_print_spec').value;
    ['supply_form', 'bottom_end_source', 'top_lid_source'].forEach(function (n) { var v = checked(n); if (v) body[n] = v; });
    var trim = $('id_coil_trim_mm'); if (trim && trim.value !== '') body.coil_trim_mm = trim.value;
    var profiles = {};
    form.querySelectorAll('select[name^="profile_"]').forEach(function (sel) { if (sel.value) profiles[sel.name.slice(8)] = sel.value; });
    if (Object.keys(profiles).length) body.rate_profiles = profiles;
    return body;
  }
  function node(tag, cls, text) { var n = document.createElement(tag); if (cls) n.className = cls; if (text) n.textContent = text; return n; }

  function render(d) {
    show('body');
    out('sheets').textContent = NV.fmt(d.sheets, 0);
    out('pieces').textContent = NV.fmt(d.pieces_per_sheet, 0);
    out('gross').textContent = NV.fmt(d.steel_kg.gross, 1);
    out('scrap').textContent = NV.fmt(d.scrap_pct, 2) + NBSP + '%';
    var h = d.machine_hours || {}, parts = ['HL1200', 'MS4', 'SGS120'].filter(function (k) { return h[k] !== undefined; }).map(function (k) { return NV.fmt(h[k], 2); });
    out('hours').textContent = parts.length ? parts.join(' / ') : '—';
    var ap = $('op-approval'); ap.textContent = '';
    if (d.requires_approval) {
      var b = node('span', 'badge-app badge-approbation'); b.appendChild(node('i', 'bi bi-hourglass-split'));
      b.appendChild(document.createTextNode('Approbation requise')); ap.appendChild(b);
    }
    last = d.nesting || null; drawView();
    var box = $('op-warnings'); box.textContent = '';
    (d.warnings || []).forEach(function (w) {
      var ui = ICON[w.level] || ICON.info, a = node('div', 'alert-app ' + ui[0]), i = node('i', 'bi ' + ui[1]), t = node('div');
      i.setAttribute('aria-hidden', 'true'); t.appendChild(node('strong', 'mono', w.code)); t.appendChild(document.createTextNode(' · ' + (w.text || w.message)));
      a.appendChild(i); a.appendChild(t); box.appendChild(a);
    });
  }
  function toggleCoil() {                          // a bundle supply skips the coil cut: no width margin to enter
    var box = $('coil-fields'), v = checked('supply_form'); if (box) box.hidden = v === 'bundle';
  }
  function refresh() {
    toggleCoil();
    var body = payload(), mine = ++seq;
    if (!body) return show('empty');
    fetch(form.dataset.api, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, json: j }; }); })
      .then(function (res) {
        if (mine !== seq) return;                       // a newer request superseded this one
        if (!res.ok) { $('op-error-text').textContent = res.json.text || res.json.error || 'Calcul impossible.'; return show('error'); }
        render(res.json);
      })
      .catch(function () { if (mine === seq) { $('op-error-text').textContent = gettext('Le serveur ne répond pas.'); show('error'); } });
  }
  form.addEventListener('change', function (e) {      // Quinconce shows the hexagons of the ends, Droite the flans and their uncoated margins
    if (e.target && e.target.name === 'nesting_layout') setTab(e.target.value === 'staggered' ? 'bottom_end' : 'body');
  });
  var tabs = $('op-tabs'); if (tabs) tabs.addEventListener('change', drawView);
  form.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(refresh, 300); });
  form.addEventListener('change', function () { clearTimeout(timer); timer = setTimeout(refresh, 100); });
  refresh();
})();
