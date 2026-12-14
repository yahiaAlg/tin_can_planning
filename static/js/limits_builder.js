/* Machine limits as dynamic line items (pattern of the factory ERP formulation form): management form, empty-form
   template, add button, re-indexing, delete toggle. Each row is a parameter + a range (min, max) or a single value;
   the server rebuilds the `limits` JSON from the rows and validates it. The JSON shown below is only a preview. */
(function () {
  var tbody = document.getElementById('limits-tbody'), tpl = document.getElementById('limit-empty-row');
  if (!tbody || !tpl) return;
  var total = document.getElementById('id_limits-TOTAL_FORMS'), addBtn = document.getElementById('add-limit');
  var pre = document.getElementById('limits-json');

  function rows() { return tbody.querySelectorAll('tr.line-row'); }
  function reindex() {
    var i = 0;
    rows().forEach(function (row) {
      row.dataset.rowIndex = i;
      row.querySelectorAll('[name],[id]').forEach(function (el) {
        if (el.name) el.name = el.name.replace(/limits-(\d+|__prefix__)-/, 'limits-' + i + '-');
        if (el.id) el.id = el.id.replace(/limits-(\d+|__prefix__)-/, 'limits-' + i + '-');
      });
      i++;
    });
    total.value = i;
  }
  function field(row, name) { return row.querySelector('[name$="-' + name + '"]'); }
  function deleted(row) { var d = field(row, 'DELETE'); return row.classList.contains('marked-delete') || (d && d.checked); }

  /* range / value toggle and unit of the chosen parameter */
  function sync(row, fromParameter) {
    var sel = field(row, 'parameter'), kind = field(row, 'kind'), opt = sel.options[sel.selectedIndex];
    if (fromParameter && opt && opt.dataset.group) kind.value = opt.dataset.group;
    var isRange = kind.value !== 'value';
    row.querySelectorAll('.cell-range').forEach(function (c) { c.classList.toggle('is-off', !isRange); });
    row.querySelector('.cell-value').classList.toggle('is-off', isRange);
    row.querySelector('.limit-unit').textContent = opt && opt.dataset.extra ? opt.dataset.extra : '';
  }
  function num(v) { var n = parseFloat(String(v).replace(',', '.')); return isNaN(n) ? null : n; }
  function preview() {
    if (!pre) return;
    var out = {};
    rows().forEach(function (row) {
      if (deleted(row)) return;
      var p = field(row, 'parameter').value; if (!p) return;
      if (field(row, 'kind').value === 'value') { var v = num(field(row, 'value').value); if (v !== null) out[p] = v; }
      else { var a = num(field(row, 'min_value').value), b = num(field(row, 'max_value').value); if (a !== null && b !== null) out[p] = [a, b]; }
    });
    pre.textContent = JSON.stringify(out, null, 2);
  }
  function bind(row) {
    var sel = field(row, 'parameter'), kind = field(row, 'kind');
    sel.addEventListener('change', function () { sync(row, true); preview(); });
    kind.addEventListener('change', function () { sync(row, false); preview(); });
    row.querySelector('.btn-remove-line').addEventListener('click', function () {
      var d = field(row, 'DELETE'), isInitial = row.dataset.initial === '1';
      if (!isInitial) { row.remove(); reindex(); preview(); return; }
      var on = row.classList.toggle('marked-delete'); if (d) d.checked = on;
      this.innerHTML = on ? '<i class="bi bi-arrow-counterclockwise"></i>' : '<i class="bi bi-trash"></i>';
      preview();
    });
    sync(row, false);
  }
  var initial = parseInt((document.getElementById('id_limits-INITIAL_FORMS') || {}).value || '0', 10);
  rows().forEach(function (row, i) { if (i < initial) row.dataset.initial = '1'; bind(row); });

  addBtn.addEventListener('click', function () {
    var holder = document.createElement('tbody');
    holder.innerHTML = tpl.innerHTML.replace(/__prefix__/g, total.value);
    var row = holder.querySelector('tr'); tbody.appendChild(row);
    reindex(); bind(row); field(row, 'parameter').focus(); preview();
  });
  tbody.addEventListener('input', preview);
  reindex(); preview();
})();
