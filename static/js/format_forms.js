/* Formset plumbing of the consumables page: add a row, switch to estimated mode. No business logic. */
(function () {
  var form = document.getElementById('consumables-form');
  if (form) {
    var prefix = form.dataset.prefix, total = form.querySelector('[name="' + prefix + '-TOTAL_FORMS"]');
    document.getElementById('add-consumable').addEventListener('click', function () {
      var n = parseInt(total.value, 10), html = document.getElementById('consumable-empty').innerHTML.replace(/__prefix__/g, n);
      document.getElementById('consumable-rows').insertAdjacentHTML('beforeend', html);
      total.value = n + 1;
    });
  }
  var est = document.getElementById('mode-estimated'), mf = document.getElementById('estimate-form');
  if (est && mf) est.addEventListener('change', function () { if (est.checked) mf.submit(); });
})();
