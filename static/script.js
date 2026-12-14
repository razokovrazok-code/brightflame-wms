// Открытие/закрытие бокового меню на телефоне
document.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-toggle]');
  const side = document.getElementById('side');
  if (btn) side.classList.toggle('open');
  else if (side && !e.target.closest('#side')) side.classList.remove('open');
});

// Окно по центру: закрытие по Esc
const modal = document.querySelector('.modal-wrap');
if (modal) {
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') window.location.href = modal.dataset.close;
  });
}

// Форма приёмки и отгрузки
const form = document.querySelector('form[data-op]');
if (form) {
  const text = (el) => (el && el.value ? el.options[el.selectedIndex].text : '');
  const src = form.elements.src;
  const hint = document.getElementById('avail');

  // Сколько товара в наличии на выбранном месте (сервер всё равно проверяет)
  if (src && hint) {
    const stock = JSON.parse(document.getElementById('stock-data').textContent);
    const update = () => {
      const product = form.elements.product.value;
      if (!product || !src.value) return;
      const n = stock[product + ':' + src.value] || 0;
      hint.textContent = 'В наличии на этом месте: ' + n + ' шт.';
      hint.classList.toggle('bad', n === 0);
      form.elements.qty.max = n;
    };
    form.addEventListener('change', update);
    update();
  }

  // Подтверждение операции
  form.addEventListener('submit', (e) => {
    const route = [text(src), text(form.elements.dst)].filter(Boolean).join(' → ');
    const msg = form.dataset.op + ': ' + form.elements.qty.value + ' шт.\n' +
      text(form.elements.product) + '\n' + route + '\n\nПодтвердить операцию?';
    if (!confirm(msg)) e.preventDefault();
  });
}
