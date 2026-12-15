/* Selects fed by the value lists (catalog/references.py).
   1. dependent filtering: <select data-depends="id_family"> shows only the options whose data-parent equals the value of
      the select it depends on (phase / execution by family, cut code by reference type, grade by nature);
   2. « + » quick-add: for the roles that may edit the list, a button opens a small form and the new value appears in
      every select of that list at once;
   3. a sheet select (data-sheet-select) drives the nature select (data-follows-sheet).
   No business rule here: the server validates every value again. */
(function () {
  var metaEl = document.getElementById('ref-meta');
  var META = metaEl ? JSON.parse(metaEl.textContent) : {};
  var $ = function (id) { return document.getElementById(id); };
  var csrf = function () { var t = document.querySelector('[name=csrfmiddlewaretoken]'); return t ? t.value : ''; };

  /* ---- 1. dependent filtering ------------------------------------------------------------------ */
  function filter(sel) {
    var dep = $(sel.dataset.depends); if (!dep) return;
    var parent = dep.value, current = sel.value, opts = sel.querySelectorAll('option');
    opts.forEach(function (o) {
      var hide = !!parent && !!o.dataset.parent && o.dataset.parent !== parent;
      o.hidden = hide; o.disabled = hide;
    });
    sel.querySelectorAll('optgroup').forEach(function (g) {
      var any = Array.prototype.some.call(g.querySelectorAll('option'), function (o) { return !o.hidden; });
      g.hidden = !any; g.disabled = !any;
    });
    var chosen = sel.options[sel.selectedIndex];
    if (chosen && chosen.hidden) {
      var alt = Array.prototype.find.call(opts, function (o) { return !o.hidden && o.value === current && o.value !== ''; });
      sel.value = alt ? alt.value : '';
      if (alt) alt.selected = true;
    }
  }
  function bindDepends(sel) {
    var dep = $(sel.dataset.depends); if (!dep || sel.dataset.depBound) return;
    sel.dataset.depBound = '1';
    dep.addEventListener('change', function () { filter(sel); sel.dispatchEvent(new Event('change', { bubbles: true })); });
    filter(sel);
  }
  document.querySelectorAll('select[data-depends]').forEach(bindDepends);

  /* ---- 3. sheet drives nature -------------------------------------------------------------------- */
  document.querySelectorAll('select[data-follows-sheet]').forEach(function (nat) {
    var sheet = document.querySelector('select[data-sheet-select]'); if (!sheet) return;
    function sync() {
      var o = sheet.options[sheet.selectedIndex]; if (!o || !o.dataset.natureDigit) return;
      nat.value = o.dataset.natureDigit; nat.dispatchEvent(new Event('change', { bubbles: true }));
    }
    sheet.addEventListener('change', sync); if (!nat.value) sync();
  });

  /* ---- 2. quick-add ------------------------------------------------------------------------------- */
  var modalEl = null, modal = null, state = null;
  function build() {
    modalEl = document.createElement('div');
    modalEl.className = 'modal fade'; modalEl.tabIndex = -1; modalEl.setAttribute('aria-hidden', 'true');
    modalEl.innerHTML = '<div class="modal-dialog modal-dialog-centered"><div class="modal-content">' +
      '<div class="modal-header"><h2 class="modal-title fs-6" id="qa-title"></h2><button type="button" class="btn-close" data-bs-dismiss="modal" aria-label="' + gettext('Fermer') + '"></button></div>' +
      '<div class="modal-body d-grid gap-3"><div id="qa-error" class="alert-app alert-err" hidden></div>' +
      '<div id="qa-parent" class="help-text" hidden></div>' +
      '<div><label class="form-label-app" for="qa-code">' + gettext('Code') + ' <span class="req">*</span></label><input id="qa-code" class="form-control" autocomplete="off"><div class="help-text" id="qa-hint"></div></div>' +
      '<div><label class="form-label-app" for="qa-label">' + gettext('Libellé (français)') + ' <span class="req">*</span></label><input id="qa-label" class="form-control" autocomplete="off"></div>' +
      '<div id="qa-group-wrap" hidden><label class="form-label-app" for="qa-group"></label><input id="qa-group" class="form-control" list="qa-group-list" autocomplete="off"><datalist id="qa-group-list"></datalist></div>' +
      '<div id="qa-extra-wrap" hidden><label class="form-label-app" for="qa-extra"></label><input id="qa-extra" class="form-control" autocomplete="off"><div class="help-text" id="qa-extra-hint"></div></div>' +
      '</div><div class="modal-footer"><button type="button" class="btn-app" data-bs-dismiss="modal">' + gettext('Annuler') + '</button>' +
      '<button type="button" class="btn-app btn-primary-app" id="qa-save"><i class="bi bi-check2"></i>' + gettext('Ajouter') + '</button></div></div></div>';
    document.body.appendChild(modalEl);
    modal = new bootstrap.Modal(modalEl);
    $('qa-save').addEventListener('click', save);
    modalEl.addEventListener('keydown', function (e) { if (e.key === 'Enter' && e.target.tagName === 'INPUT') { e.preventDefault(); save(); } });
    modalEl.addEventListener('shown.bs.modal', function () { $('qa-code').focus(); });
  }
  function fail(text) { var b = $('qa-error'); b.textContent = text; b.hidden = !text; }
  function open(sel) {
    var m = META[sel.dataset.refList]; if (!m) return;
    if (!modal) build();
    state = { sel: sel, meta: m };
    var dep = sel.dataset.depends ? $(sel.dataset.depends) : null;
    state.parentCode = dep ? dep.value : '';
    $('qa-title').textContent = 'Ajouter ' + m.singular + ' — ' + m.title;
    ['qa-code', 'qa-label', 'qa-group', 'qa-extra'].forEach(function (i) { $(i).value = ''; });
    $('qa-hint').textContent = m.hint; fail('');
    var pw = $('qa-parent');
    if (m.parent) {
      if (!state.parentCode) { pw.hidden = true; fail(m.parentLabel + gettext(' : choisissez d’abord une valeur dans le champ correspondant du formulaire.')); }
      else { pw.hidden = false; pw.textContent = m.parentLabel + ' : ' + state.parentCode; }
    } else pw.hidden = true;
    $('qa-group-wrap').hidden = !m.groupLabel; $('qa-extra-wrap').hidden = !m.extraLabel;
    if (m.groupLabel) {
      $('qa-group-wrap').querySelector('label').textContent = m.groupLabel;
      $('qa-group-list').innerHTML = ''; m.groupChoices.forEach(function (g) { var o = document.createElement('option'); o.value = g; $('qa-group-list').appendChild(o); });
    }
    if (m.extraLabel) { $('qa-extra-wrap').querySelector('label').textContent = m.extraLabel; $('qa-extra-hint').textContent = m.extraHint; }
    $('qa-save').disabled = !!(m.parent && !state.parentCode);
    modal.show();
  }
  function addOption(sel, j, select) {
    var o = document.createElement('option');
    o.value = j.code; o.textContent = j.option;
    if (j.parent) o.dataset.parent = j.parent;
    if (j.extra) o.dataset.extra = j.extra;
    var host = sel;
    if (j.group) {
      host = Array.prototype.find.call(sel.querySelectorAll('optgroup'), function (g) { return g.label === j.group; });
      if (!host) { host = document.createElement('optgroup'); host.label = j.group; sel.appendChild(host); }
    }
    host.appendChild(o);
    if (select) sel.value = j.code;
  }
  function save() {
    var m = state.meta, body = { code: $('qa-code').value.trim(), label: $('qa-label').value.trim(),
      group: $('qa-group').value.trim(), extra: $('qa-extra').value.trim(), parent_code: state.parentCode };
    if (!body.code || !body.label) return fail(gettext('Le code et le libellé sont obligatoires.'));
    $('qa-save').disabled = true;
    fetch(m.url, { method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': csrf() }, body: JSON.stringify(body) })
      .then(function (r) { return r.json().then(function (j) { return { ok: r.ok, j: j }; }); })
      .then(function (res) {
        $('qa-save').disabled = false;
        if (!res.ok) return fail(res.j.error || gettext('Enregistrement impossible.'));
        document.querySelectorAll('select[data-ref-list="' + state.sel.dataset.refList + '"]').forEach(function (s) {
          if (s.dataset.refNoadd) return;
          addOption(s, res.j, s === state.sel);
        });
        state.sel.dispatchEvent(new Event('change', { bubbles: true }));
        modal.hide();
      })
      .catch(function () { $('qa-save').disabled = false; fail(gettext('Le serveur ne répond pas.')); });
  }
  function decorate(sel) {
    if (sel.dataset.refDone || sel.dataset.refBare) return; sel.dataset.refDone = '1';
    var m = META[sel.dataset.refList], manage = sel.dataset.manageUrl;
    if ((!m || sel.dataset.refNoadd) && !manage) return;
    var wrap = document.createElement('div'); wrap.className = 'ref-select-wrap';
    sel.parentNode.insertBefore(wrap, sel); wrap.appendChild(sel);
    if (m && !sel.dataset.refNoadd) {
      var b = document.createElement('button'); b.type = 'button'; b.className = 'btn-app btn-icon ref-add';
      b.title = 'Ajouter ' + m.singular; b.setAttribute('aria-label', b.title); b.innerHTML = '<i class="bi bi-plus-lg"></i>';
      b.addEventListener('click', function () { open(sel); }); wrap.appendChild(b);
    }
    var url = manage || (m && m.manage);
    if (url) {
      var a = document.createElement('a'); a.className = 'btn-app btn-icon ref-manage'; a.href = url; a.target = '_blank'; a.rel = 'noopener';
      a.title = gettext('Gérer cette liste (nouvel onglet)'); a.setAttribute('aria-label', a.title); a.innerHTML = '<i class="bi bi-gear"></i>';
      wrap.appendChild(a);
    }
  }
  document.querySelectorAll('select[data-ref-list], select[data-manage-url]').forEach(decorate);
})();
