/* Shell behaviour only: active navigation, off-canvas menu, toasts, document title. No business logic (DS §10.3). */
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

/* Rows-per-page selector: submit as soon as a size is chosen. */
document.addEventListener('change', function (e) {
  var s = e.target.closest && e.target.closest('select[data-autosubmit]');
  if (s && s.form) s.form.submit();
});

/* Off-canvas menu below 992 px: hamburger button, backdrop, Esc / backdrop / link close, focus kept inside while open. */
(function () {
  var toggle = document.getElementById('nav-toggle'), sidebar = document.getElementById('sidebar');
  if (!toggle || !sidebar) return;
  var closeBtn = document.getElementById('nav-close'), backdrop = document.getElementById('nav-backdrop');
  var desktop = window.matchMedia('(min-width: 992px)');
  function isOpen() { return document.body.classList.contains('nav-open'); }
  function setOpen(open, returnFocus) {
    document.body.classList.toggle('nav-open', open);
    toggle.setAttribute('aria-expanded', open ? 'true' : 'false');
    toggle.setAttribute('aria-label', open ? toggle.dataset.labelClose : toggle.dataset.labelOpen);
    if (open) { var first = sidebar.querySelector('a.nav-link-app.active') || sidebar.querySelector('a'); if (first) first.focus(); }
    else if (returnFocus) toggle.focus();
  }
  toggle.addEventListener('click', function () { setOpen(!isOpen(), true); });
  if (closeBtn) closeBtn.addEventListener('click', function () { setOpen(false, true); });
  if (backdrop) backdrop.addEventListener('click', function () { setOpen(false, true); });
  sidebar.addEventListener('click', function (e) { if (e.target.closest('a.nav-link-app, a.brand-link')) setOpen(false, false); });
  document.addEventListener('keydown', function (e) {
    if (!isOpen()) return;
    if (e.key === 'Escape') { setOpen(false, true); return; }
    if (e.key !== 'Tab') return;
    var items = Array.prototype.slice.call(sidebar.querySelectorAll('a[href], button:not([disabled])')).filter(function (n) { return n.offsetParent !== null; });
    if (!items.length) return;
    var first = items[0], last = items[items.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
    else if (!sidebar.contains(document.activeElement)) { e.preventDefault(); first.focus(); }
  });
  var reset = function () { if (desktop.matches && isOpen()) setOpen(false, false); };
  if (desktop.addEventListener) desktop.addEventListener('change', reset); else desktop.addListener(reset);
})();
