/* PSF code builder: shows the nine-character code and its reading, computed by /api/psf/ (no rules here). */
(function () {
  var box = document.getElementById('psf-builder');
  if (!box) return;
  var ids = ['family', 'sheet', 'nature', 'ref_type', 'cut_code', 'phase', 'execution'];
  var field = function (n) { return document.getElementById('id_' + n); };
  var cells = box.querySelectorAll('[data-cell]'), desc = document.getElementById('psf-description'), msgs = document.getElementById('psf-messages');
  var timer, descField = field('description'), descTouched = !!(descField && descField.value);
  if (descField) descField.addEventListener('input', function () { descTouched = descField.value !== ''; });
  function show(code) {
    for (var i = 0; i < cells.length; i++) cells[i].textContent = code && code[i] ? code[i] : '·';
  }
  function message(level, icon, text) {
    var d = document.createElement('div'); d.className = 'alert-app alert-' + level;
    d.innerHTML = '<i class="bi ' + icon + '" aria-hidden="true"></i><div></div>'; d.lastChild.textContent = text; msgs.appendChild(d);
  }
  function refresh() {
    var q = new URLSearchParams(), complete = true;
    ids.forEach(function (n) { var v = field(n) && field(n).value; if (!v) complete = false; q.set(n, v || ''); });
    if (!complete || field('cut_code').value.length !== 2) { show(''); return; }
    fetch(box.dataset.url + '?' + q.toString(), { credentials: 'same-origin' }).then(function (r) { return r.json(); }).then(function (j) {
      msgs.innerHTML = '';
      if (j.error) { message('err', 'bi-x-octagon', j.error); show(''); return; }
      show(j.code); desc.textContent = j.description;
      if (descField && !descTouched) descField.value = j.description;
      j.errors.forEach(function (e) { message('err', 'bi-x-octagon', e); });
      if (j.exists) message('warn', 'bi-exclamation-triangle', interpolate(gettext('Le code %(code)s existe déjà.'), {code: j.code}, true));
    });
  }
  ids.forEach(function (n) {
    var el = field(n); if (!el) return;
    ['input', 'change'].forEach(function (ev) { el.addEventListener(ev, function () { clearTimeout(timer); timer = setTimeout(refresh, 150); }); });
    el.addEventListener('focus', function () {
      box.querySelectorAll('.psf-group').forEach(function (g) { g.classList.toggle('active', g.dataset.field.split(' ').indexOf(n) >= 0); });
    });
  });
  refresh();
})();
