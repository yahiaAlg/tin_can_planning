/* Dashboard charts (Chart.js 4). Values arrive as strings from the server (Decimal); they are only drawn. */
(function () {
  if (typeof Chart === 'undefined') return;
  var read = function (id) { var el = document.getElementById(id); return el ? JSON.parse(el.textContent) : null; };
  var steel = read('steel-data') || [], threshold = read('scrap-threshold');
  var css = getComputedStyle(document.documentElement);
  var color = function (n) { return css.getPropertyValue(n).trim(); };
  Chart.defaults.font.family = "'Inter', sans-serif"; Chart.defaults.font.size = 12;
  Chart.defaults.color = color('--text-secondary');
  var grid = { color: color('--border') };
  var num = function (x) { return x === null || x === undefined ? null : parseFloat(x); };

  var a = document.getElementById('steelChart');
  if (a && steel.length) {
    new Chart(a, { type: 'bar', data: { labels: steel.map(function (r) { return r.format; }), datasets: [
      { label: gettext('Matière nette'), data: steel.map(function (r) { return num(r.net); }), backgroundColor: color('--geo-net') },
      { label: 'Recouvrement', data: steel.map(function (r) { return num(r.seam); }), backgroundColor: color('--geo-seam') },
      { label: 'Chute / rognure', data: steel.map(function (r) { return num(r.trim); }), backgroundColor: color('--geo-trim') },
      { label: 'Rive et rebut de bobine', data: steel.map(function (r) { return num(r.coil); }), backgroundColor: color('--geo-coil') } ] },
      options: { responsive: true, maintainAspectRatio: false, scales: {
        x: { stacked: true, grid: { display: false } }, y: { stacked: true, grid: grid, title: { display: true, text: gettext('kg / 1 000 000 boîtes') } } },
        plugins: { legend: { position: 'bottom' } } } });
  }
  var b = document.getElementById('scrapChart');
  if (b && steel.length) {
    var t = num(threshold);
    new Chart(b, { type: 'bar', data: { labels: steel.map(function (r) { return r.format; }), datasets: [{
      label: 'Taux de chute (%)', data: steel.map(function (r) { return num(r.scrap_pct); }), barThickness: 18, borderRadius: 5,
      backgroundColor: steel.map(function (r) { return t !== null && num(r.scrap_pct) > t ? color('--err') : color('--accent'); }) }] },
      options: { indexAxis: 'y', responsive: true, maintainAspectRatio: false, scales: { x: { grid: grid, title: { display: true, text: '%' } }, y: { grid: { display: false } } },
        plugins: { legend: { display: false } } } });
  }
})();
