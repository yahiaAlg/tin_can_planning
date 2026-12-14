/* Printed Mise au Mille values as line items (same pattern as the machine limits and the ERP formulation lines):
   management form, empty-form template, add button, re-indexing, delete toggle for the saved lines. */
(function () {
  var tbody = document.getElementById('cal-tbody'), tpl = document.getElementById('cal-empty-row');
  if (!tbody || !tpl) return;
  var total = document.getElementById('id_lines-TOTAL_FORMS');
  function rows() { return tbody.querySelectorAll('tr.line-row'); }
  function reindex() {
    var i = 0;
    rows().forEach(function (row) {
      row.querySelectorAll('[name],[id]').forEach(function (el) {
        if (el.name) el.name = el.name.replace(/lines-(\d+|__prefix__)-/, 'lines-' + i + '-');
        if (el.id) el.id = el.id.replace(/lines-(\d+|__prefix__)-/, 'lines-' + i + '-');
      });
      i++;
    });
    total.value = i;
  }
  function bind(row, isInitial) {
    row.querySelector('.btn-remove-line').addEventListener('click', function () {
      if (!isInitial) { row.remove(); reindex(); return; }
      var on = row.classList.toggle('marked-delete'), d = row.querySelector('[name$="-DELETE"]');
      if (d) d.checked = on;
      this.innerHTML = on ? '<i class="bi bi-arrow-counterclockwise"></i>' : '<i class="bi bi-trash"></i>';
    });
  }
  var initial = parseInt((document.getElementById('id_lines-INITIAL_FORMS') || {}).value || '0', 10);
  rows().forEach(function (row, i) { bind(row, i < initial); });
  document.getElementById('add-cal').addEventListener('click', function () {
    var holder = document.createElement('tbody');
    holder.innerHTML = tpl.innerHTML.replace(/__prefix__/g, total.value);
    var row = holder.querySelector('tr'); tbody.appendChild(row); reindex(); bind(row, false);
    var first = row.querySelector('select'); if (first) first.focus();
  });
  reindex();
})();
