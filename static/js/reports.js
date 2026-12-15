/* Report charts (Chart.js 4, DS §7.2). Values arrive as strings from the server (Decimal); they are only drawn,
   no total, share or rate is computed here. The report is told apart by the canvas present on the page. */
(function () {
  if (typeof Chart === 'undefined') return;
  var el = document.getElementById('report-data');
  var rows = el ? JSON.parse(el.textContent) : [];
  var css = getComputedStyle(document.documentElement);
  var color = function (n) { return css.getPropertyValue(n).trim(); };
  var num = function (x) { return x === null || x === undefined ? null : parseFloat(x); };
  var fr = function (v, d) { return Number(v).toLocaleString('fr-FR', { maximumFractionDigits: d === undefined ? 1 : d }); };
  var ERP = ['#0f766e', '#3b82f6', '#16a34a', '#d97706', '#7c3aed', '#ef4444', '#0891b2', '#ea580c', '#db2777'];
  Chart.defaults.font.family = "'Inter', sans-serif"; Chart.defaults.font.size = 12;
  Chart.defaults.color = color('--text-secondary');
  var grid = { color: color('--border') };
  var $ = function (id) { return document.getElementById(id); };
  var base = { responsive: true, maintainAspectRatio: false };
  var tip = function (unit, d) {
    return { callbacks: { label: function (c) { var v = c.parsed.x !== undefined && c.chart.options.indexAxis === 'y' ? c.parsed.x : c.parsed.y; return c.dataset.label + ' : ' + fr(v, d) + ' ' + unit; } } };
  };
  var axisTitle = function (t) { return { display: true, text: t }; };

  if ($('steelChart')) {                     // stacked kg per format: net, seam, trim, skeleton (DS §2.5)
    new Chart($('steelChart'), { type: 'bar', data: { labels: rows.map(function (r) { return r.format; }), datasets: [
      { label: gettext('Matière nette'), data: rows.map(function (r) { return num(r.net); }), backgroundColor: color('--geo-net') },
      { label: 'Recouvrement', data: rows.map(function (r) { return num(r.seam); }), backgroundColor: color('--geo-seam') },
      { label: 'Chute / rognure', data: rows.map(function (r) { return num(r.trim); }), backgroundColor: color('--geo-trim') },
      { label: 'Squelette', data: rows.map(function (r) { return num(r.skeleton); }), backgroundColor: color('--geo-skeleton') },
      { label: 'Rive et rebut de bobine', data: rows.map(function (r) { return num(r.coil); }), backgroundColor: color('--geo-coil') }] },
      options: Object.assign({ scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, grid: grid, title: axisTitle('kg') } },
        plugins: { legend: { position: 'bottom' }, tooltip: tip('kg') } }, base) });
  }
  if ($('scrapChart')) {                     // horizontal bars, red above the approval threshold
    var th = num(JSON.parse(($('threshold') || { textContent: 'null' }).textContent));
    new Chart($('scrapChart'), { type: 'bar', data: { labels: rows.map(function (r) { return r.format; }), datasets: [{
      label: 'Taux de chute', data: rows.map(function (r) { return num(r.scrap_pct); }), barThickness: 18, borderRadius: 5,
      backgroundColor: rows.map(function (r) { return th !== null && num(r.scrap_pct) > th ? color('--err') : color('--accent'); }) }] },
      options: Object.assign({ indexAxis: 'y', scales: { x: { grid: grid, title: axisTitle('%') }, y: { grid: { display: false } } },
        plugins: { legend: { display: false }, tooltip: tip('%', 2) } }, base) });
  }
  if ($('piecesChart')) {                    // straight vs staggered: teal and blue
    new Chart($('piecesChart'), { type: 'bar', data: { labels: rows.map(function (r) { return r.reference; }), datasets: [
      { label: 'Droite', data: rows.map(function (r) { return r.n_straight; }), backgroundColor: ERP[0] },
      { label: 'Quinconce', data: rows.map(function (r) { return r.n_hex; }), backgroundColor: ERP[1] }] },
      options: Object.assign({ scales: { x: { grid: { display: false }, ticks: { maxRotation: 60 } }, y: { grid: grid, title: axisTitle(gettext('pcs / feuille')) } },
        plugins: { legend: { position: 'bottom' }, tooltip: tip('pcs', 0) } }, base) });
  }
  if ($('massChart')) {
    new Chart($('massChart'), { type: 'bar', data: { labels: rows.map(function (r) { return r.reference; }), datasets: [
      { label: 'Droite', data: rows.map(function (r) { return num(r.kg_per_1000_straight); }), backgroundColor: ERP[0] },
      { label: 'Quinconce', data: rows.map(function (r) { return num(r.kg_per_1000_hex); }), backgroundColor: ERP[1] }] },
      options: Object.assign({ scales: { x: { grid: { display: false }, ticks: { maxRotation: 60 } }, y: { grid: grid, title: axisTitle(gettext('kg / 1 000 pièces')) } },
        plugins: { legend: { position: 'bottom' }, tooltip: tip('kg', 3) } }, base) });
  }
  if ($('costChart')) {                      // stacked cost per 1 000 cans by family, ERP sequence
    var fam = [['steel', gettext('Acier')], ['coatings_ink', gettext('Revêtements et encre')], ['welding', gettext('Soudage')], ['ends_compound', gettext('Fonds et compound')], ['packaging', gettext('Emballage')]];
    new Chart($('costChart'), { type: 'bar', data: { labels: rows.map(function (r) { return r.order; }), datasets: fam.map(function (f, i) {
      return { label: f[1], data: rows.map(function (r) { return num((r.family_per_1000 || {})[f[0]]); }), backgroundColor: ERP[i] }; }) },
      options: Object.assign({ scales: { x: { stacked: true, grid: { display: false } }, y: { stacked: true, grid: grid, title: axisTitle(gettext('DA / 1 000 boîtes')) } },
        plugins: { legend: { position: 'bottom' }, tooltip: tip('DA', 2) } }, base) });
  }
  if ($('hoursChart')) {                     // one bar per machine and order: Hengli amber, MetalStar 4 teal, SGS.120 slate
    var machines = [['HL1200', 'Hengli HL-1200BS3', '#d97706'], ['MS4', 'MetalStar 4', color('--accent')], ['SGS120', 'SGS.120', '#64748b']];
    new Chart($('hoursChart'), { type: 'bar', data: { labels: rows.map(function (r) { return r.order; }), datasets: machines.map(function (m) {
      return { label: m[1], data: rows.map(function (r) { return num(r[m[0]]); }), backgroundColor: m[2], barThickness: 14, borderRadius: 4 }; }) },
      options: Object.assign({ indexAxis: 'y', scales: { x: { grid: grid, title: axisTitle('h') }, y: { grid: { display: false } } },
        plugins: { legend: { position: 'bottom' }, tooltip: tip('h', 2) } }, base) });
  }
})();
