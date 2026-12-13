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
    if (d.nesting && d.nesting.body) view.draw(d.nesting.body, {});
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
      .catch(function () { if (mine === seq) { $('op-error-text').textContent = 'Le serveur ne répond pas.'; show('error'); } });
  }
  form.addEventListener('input', function () { clearTimeout(timer); timer = setTimeout(refresh, 300); });
  form.addEventListener('change', function () { clearTimeout(timer); timer = setTimeout(refresh, 100); });
  refresh();
})();
