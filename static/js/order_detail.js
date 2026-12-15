/* Order workspace: nesting preview (drawn from /api/orders/{id}/nesting/), steel sub-lines, calculation-trail popovers.
   Figures are displayed as the server returns them; nothing is calculated here. */
(function () {
  var card = document.getElementById('nesting-card');
  var NV = window.NestingView, NBSP = '\u202f';
  var out = function (name) { return document.querySelector('[data-out="' + name + '"]'); };
  var row = function (name) { return document.querySelector('[data-row="' + name + '"]'); };

  /* ---- nesting preview ------------------------------------------------------------------------ */
  if (card && NV) {
    var view = NV.mount(document.getElementById('nv-canvas'), { interactive: true });
    var caption = document.getElementById('nv-caption'), diffWrap = document.getElementById('nv-diff-wrap'), diff = document.getElementById('nv-diff');
    var data = null, part = 'body';
    var pct = function (v) { return NV.fmt(v, 2) + NBSP + '%'; };

    function metrics(geo) {
      var loss = geo.loss || {}, body = part === 'body';
      ['net', 'seam', 'scrap'].forEach(function (k) { row(k).hidden = !body; });
      row('skeleton').hidden = body;
      out('net').textContent = body ? pct(loss.net_pct) : '—';
      out('seam').textContent = body ? pct(loss.seam_pct) : '—';
      out('skeleton').textContent = body ? '—' : pct(loss.skeleton_pct);
      out('trim').textContent = pct(body ? loss.trim_pct : loss.margin_pct);
      out('scrap').textContent = body && loss.scrap_kg_per_sheet !== undefined ? NV.fmt(loss.scrap_kg_per_sheet, 2) : '—';
    }
    function show() {
      var geo = data[part];
      if (!geo) return;
      var n = view.draw(geo, { diff: diff.checked });
      out('pieces').textContent = NV.fmt(n, 0);
      caption.textContent = interpolate(gettext('Feuille %(w)s × %(l)s mm · épaisseur %(t)s mm · %(n)s %(what)s'), {
        w: NV.fmt(geo.sheet.W, 0), l: NV.fmt(geo.sheet.L, 0), t: NV.fmt(geo.sheet.t, 2), n: NV.fmt(n, 0),
        what: part === 'body' ? gettext('flans dessinés') : gettext('pièces dessinées')}, true);
      var extra = part === 'body' && geo.comparison && (geo.comparison.geometric_only_pieces || []).length;
      diffWrap.hidden = !extra;
      metrics(geo);
    }
    function failed(res) {
      view.empty(card.dataset.sheetW, card.dataset.sheetL, res.json.code === 'W-NOFIT' ? gettext('La pièce ne tient pas sur la feuille') : gettext('Dessin indisponible'));
      caption.textContent = res.json.text || res.json.error || gettext('Le dessin est indisponible.');
    }
    fetch(card.dataset.api, { headers: { Accept: 'application/json' }, credentials: 'same-origin' })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, json: j }; }); })
      .then(function (res) { if (!res.ok) return failed(res); data = res.json; show(); })
      .catch(function () { caption.textContent = gettext('Le serveur ne répond pas.'); });
    document.querySelectorAll('input[name="nv-part"]').forEach(function (r) {
      r.addEventListener('change', function () { part = r.value; if (data) show(); });
    });
    diff.addEventListener('change', function () { if (data) show(); });

    function download(name, blob) {
      var a = document.createElement('a'); a.href = URL.createObjectURL(blob); a.download = name;
      document.body.appendChild(a); a.click(); a.remove(); setTimeout(function () { URL.revokeObjectURL(a.href); }, 1000);
    }
    card.querySelectorAll('[data-export]').forEach(function (b) {
      b.addEventListener('click', function () {
        var svg = view.markup(); if (!svg) return;
        var name = card.dataset.ref + '-' + part;
        if (b.dataset.export === 'svg') return download(name + '.svg', new Blob([svg], { type: 'image/svg+xml' }));
        var img = new Image(), url = URL.createObjectURL(new Blob([svg], { type: 'image/svg+xml' }));
        img.onload = function () {
          var c = document.createElement('canvas'); c.width = img.width; c.height = img.height;
          var g = c.getContext('2d'); g.fillStyle = '#fff'; g.fillRect(0, 0, c.width, c.height); g.drawImage(img, 0, 0);
          URL.revokeObjectURL(url); c.toBlob(function (blob) { download(name + '.png', blob); });
        };
        img.src = url;
      });
    });
  }

  /* ---- steel sub-lines ------------------------------------------------------------------------ */
  var toggle = document.querySelector('[data-steel-toggle]');
  if (toggle) toggle.addEventListener('click', function () {
    var open = toggle.getAttribute('aria-expanded') !== 'true';
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    toggle.firstElementChild.className = open ? 'bi bi-chevron-down' : 'bi bi-chevron-right';
    document.querySelectorAll('[data-steel-sub]').forEach(function (r) { r.hidden = !open; });
  });

  /* ---- calculation trail popovers (DS §5.2): click or Enter opens, Esc closes ----------------- */
  var pops = [];
  document.querySelectorAll('.trail-btn').forEach(function (btn) {
    var tpl = document.getElementById(btn.dataset.trail);
    if (!tpl || typeof bootstrap === 'undefined') return;
    var pop = new bootstrap.Popover(btn, {
      trigger: 'click', html: true, sanitize: false, container: 'body', placement: 'auto', title: gettext('Détail du calcul'),
      customClass: 'trail-popover', content: function () { return tpl.content.firstElementChild.cloneNode(true); }
    });
    btn.addEventListener('show.bs.popover', function () { pops.forEach(function (p) { if (p !== pop) p.hide(); }); });
    pops.push(pop);
  });
  document.addEventListener('keydown', function (e) { if (e.key === 'Escape') pops.forEach(function (p) { p.hide(); }); });
  document.addEventListener('click', function (e) {
    if (!e.target.closest('.trail-btn') && !e.target.closest('.popover')) pops.forEach(function (p) { p.hide(); });
  });
})();
