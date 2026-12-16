// Открытие/закрытие бокового меню на телефоне
document.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-toggle]');
  const side = document.getElementById('side');
  if (btn) side.classList.toggle('open');
  else if (side && !e.target.closest('#side')) side.classList.remove('open');
});

// Кнопки с подтверждением (например, «Удалить»)
document.addEventListener('click', (e) => {
  const btn = e.target.closest('[data-confirm]');
  if (btn && !confirm(btn.dataset.confirm)) e.preventDefault();
});

// Окно по центру: закрытие по Esc
const modal = document.querySelector('.modal-wrap');
if (modal) {
  document.addEventListener('keydown', (e) => {
    if (e.key === 'Escape') window.location.href = modal.dataset.close;
  });
}

// Форма приёмки и отгрузки
// Тексты на текущем языке (RU/UZ) приходят из шаблона
const T = JSON.parse((document.getElementById('i18n') || {}).textContent || '{}');

const form = document.querySelector('form[data-op]');
if (form) {
  const text = (el) => (el && el.value ? el.options[el.selectedIndex].text : '');
  const src = form.elements.src;
  const qty = form.elements.qty;
  const hint = document.getElementById('avail');
  const picked = document.getElementById('picked');
  const chosen = () => form.querySelector('input[name="product"]:checked');
  const stock = JSON.parse(document.getElementById('stock-data').textContent);

  const update = () => {
    const p = chosen();
    if (p && picked) {
      picked.classList.add('on');
      picked.querySelector('b').textContent = p.dataset.name;
      picked.querySelector('small').textContent = T.product + ' · ' + p.dataset.sku;
    }
    // Сколько товара в наличии на выбранном месте (сервер всё равно проверяет)
    if (src && hint && p && src.value) {
      const n = stock[p.value + ':' + src.value] || 0;
      hint.textContent = T.avail.replace('{n}', n);
      hint.classList.toggle('bad', n === 0);
      qty.max = n;
    }
  };
  form.addEventListener('change', update);
  update();

  // Кнопки − / + и быстрые количества
  form.addEventListener('click', (e) => {
    const step = e.target.closest('[data-step]');
    const fixed = e.target.closest('[data-qty]');
    if (!step && !fixed) return;
    const n = fixed ? Number(fixed.dataset.qty) : (Number(qty.value) || 0) + Number(step.dataset.step);
    qty.value = Math.max(1, Math.min(n, Number(qty.max) || n));
  });

  // Подтверждение операции
  form.addEventListener('submit', (e) => {
    const p = chosen();
    const route = [text(src), text(form.elements.dst)].filter(Boolean).join(' → ');
    const msg = form.dataset.op + ': ' + qty.value + ' ' + T.pcs + '\n' +
      (p ? p.dataset.name + ' · ' + p.dataset.sku : '') + '\n' + route + '\n\n' + T.confirm;
    if (!confirm(msg)) e.preventDefault();
  });
}
