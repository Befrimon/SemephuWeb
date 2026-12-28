(function () {
  var root = document.documentElement;

  // версия для слабовидящих
  var a11y = document.getElementById("a11y-toggle");
  if (a11y) {
    a11y.setAttribute("aria-pressed", root.classList.contains("a11y"));
    a11y.addEventListener("click", function () {
      var on = root.classList.toggle("a11y");
      a11y.setAttribute("aria-pressed", on);
      try { localStorage.setItem("a11y", on ? "1" : "0"); } catch (e) {}
    });
  }

  // бургер-меню
  var burger = document.getElementById("menu-toggle");
  var nav = document.getElementById("main-nav");
  if (burger && nav) {
    var setMenu = function (open) {
      nav.classList.toggle("open", open);
      burger.setAttribute("aria-expanded", open);
    };
    burger.addEventListener("click", function () {
      setMenu(!nav.classList.contains("open"));
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") setMenu(false);
    });
  }
})();
document.addEventListener('click', event => {
  if (!event.target.closest('.header')) {
    document.querySelector('#main-nav').classList.remove('open');
    document.querySelector('#menu-toggle').setAttribute('aria-expanded', 'false');
  }
});

const filters = document.querySelector('#filters-body');
if (filters) {
  const trigger = document.querySelector('#filters-open');
  const close = filters.querySelector('[aria-label="Закрыть"]');
  const dialog = document.createElement('dialog');
  dialog.setAttribute('aria-label', 'Фильтры результатов');
  filters.before(dialog);
  dialog.append(filters);
  trigger.hidden = close.hidden = false;
  trigger.onclick = () => dialog.showModal();
  close.onclick = () => dialog.close();
  dialog.onclick = event => { if (event.target === dialog) dialog.close(); };
  dialog.onclose = () => trigger.focus();
}

for (const input of document.querySelectorAll('.auth input[type=password]')) {
  const toggle = document.createElement('button');
  toggle.type = 'button';
  toggle.className = 'square';
  toggle.setAttribute('aria-label', 'Показать пароль');
  toggle.setAttribute('aria-pressed', 'false');
  toggle.append(document.querySelector('#a11y-toggle svg').cloneNode(true));
  toggle.onclick = () => {
    input.type = input.type === 'password' ? 'text' : 'password';
    toggle.setAttribute('aria-pressed', String(input.type === 'text'));
  };
  input.after(toggle);
}
const password = document.querySelector('#id_password1');
if (password) {
  const confirmation = document.querySelector('#id_password2');
  const hint = document.createElement('div');
  hint.setAttribute('role', 'status');
  hint.className = 'help';
  confirmation.parentNode.after(hint);
  function validate() {
    const messages = [];
    if (password.value && password.value.length < 8) messages.push('Нужно минимум 8 символов.');
    if (/^\d+$/.test(password.value)) messages.push('Добавьте буквы или другие символы.');
    if (confirmation.value) messages.push(confirmation.value === password.value ? 'Пароли совпадают.' : 'Пароли различаются.');
    hint.textContent = messages.join(' ');
  }
  password.oninput = confirmation.oninput = validate;
}

const viewer = document.querySelector('#viewer');
for (const img of document.querySelectorAll('.preview img')) {
  const container = img.parentNode;
  const unavailable = () => {
    img.hidden = true;
    container.querySelector('span').hidden = false;
  };
  img.addEventListener('error', unavailable);
  if (img.complete && !img.naturalWidth) unavailable();
  if (!viewer) continue;
  const show = document.createElement('button');
  show.className = 'btn outline';
  show.textContent = 'Открыть на весь экран';
  show.hidden = true;
  container.after(show);
  img.addEventListener('load', () => show.hidden = false);
  if (img.naturalWidth) show.hidden = false;
  show.onclick = () => {
    const [minus, plus, close] = viewer.querySelectorAll('button');
    const image = viewer.querySelector('img');
    image.src = img.src;
    image.alt = img.alt;
    let zoom = 1;
    const resize = change => {
      const pane = image.parentElement;
      const x = (pane.scrollLeft + pane.clientWidth / 2) / zoom;
      const y = (pane.scrollTop + pane.clientHeight / 2) / zoom;
      zoom += change;
      image.style.width = image.style.height = zoom * 100 + '%';
      pane.scrollTo(x * zoom - pane.clientWidth / 2, y * zoom - pane.clientHeight / 2);
      minus.disabled = zoom <= 1;
      plus.disabled = zoom >= 6;
    };
    resize(0);
    minus.onclick = () => resize(-.5);
    plus.onclick = () => resize(.5);
    close.onclick = () => viewer.close();
    viewer.showModal();
    image.parentNode.scrollTo(0, 0);
  };
}

for (const form of document.querySelectorAll('.download')) {
  form.addEventListener('submit', async event => {
    event.preventDefault();
    const button = form.querySelector('button');
    if (button.disabled) return;
    button.disabled = true;
    const status = form.querySelector('[role=status]');
    status.textContent = 'Загружаем файл…';
    try {
      const response = await fetch(form.action, {method: 'POST', body: new FormData(form)});
      if (!response.ok || !response.headers.has('X-Download-Next')) throw Error();
      const blob = await response.blob();
      const {map, course, counter} = form.dataset;
      const variant = course ? 'route' : 'clean';
      const format = response.headers.get('X-File-Format');
      const link = document.createElement('a');
      link.href = URL.createObjectURL(blob);
      link.download = 'map-' + map + (course ? '-course-' + course : '') + '.' + format;
      document.body.append(link);
      link.click();
      link.remove();
      setTimeout(() => URL.revokeObjectURL(link.href), 60000);
      status.textContent = 'Файл передан браузеру.';
      form.elements.request_id.value = response.headers.get('X-Download-Next');
      if (counter && window.ym && response.headers.get('X-Download-New') === '1') {
        window.ym(Number(counter), 'reachGoal', 'map_download', {
          map_id: map, file_type: variant, format, ...(course ? {course_id: course} : {})
        });
      }
    } catch {
      status.textContent = 'Не удалось получить файл. Повторите попытку.';
    } finally {
      button.disabled = false;
    }
  });
}
