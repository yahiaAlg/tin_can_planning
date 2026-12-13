/* Shell behaviour only: active navigation, toasts, document title. No business logic (DS §10.3). */
(function () {
  var key = document.body.dataset.nav;
  document.querySelectorAll('[data-nav-key]').forEach(function (a) {
    if (a.dataset.navKey === key) { a.classList.add('active'); a.setAttribute('aria-current', 'page'); }
  });
  var h1 = document.querySelector('.page-title');
  if (h1 && h1.textContent.trim() && document.title.trim() === 'Planification') {
    document.title = h1.textContent.trim() + ' — Planification';
  }
  document.querySelectorAll('.toast-app').forEach(function (t) {
    var close = function () { t.remove(); };
    var btn = t.querySelector('.close'); if (btn) btn.addEventListener('click', close);
    if (t.dataset.autohide) setTimeout(close, parseInt(t.dataset.autohide, 10));
  });
})();
