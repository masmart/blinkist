// On a phone the menu is one long line: show where we are in it.
(() => {
    const here = document.querySelector('.admin-nav .border-green');
    if (here) here.scrollIntoView({ block: 'nearest', inline: 'center' });
})();

// Lists in the admin forms that are filled by searching instead of typing ids.
document.querySelectorAll('[data-picker]').forEach((picker) => {
    'use strict';
    const input = picker.querySelector('input');
    const found = picker.querySelector('.picker-found');
    const chosen = picker.querySelector('.picker-chosen');
    const single = 'single' in picker.dataset;
    let timer;
    let latest = 0;
    let active = -1;

    function button(text, label, action) {
        const item = document.createElement('button');
        item.type = 'button';
        item.textContent = text;
        item.setAttribute('aria-label', label);
        item.addEventListener('click', action);
        return item;
    }
    function words(title, note) {
        const box = document.createElement('span');
        const name = document.createElement('strong');
        const small = document.createElement('small');
        name.textContent = title;
        small.textContent = note || '';
        box.append(name, small);
        return box;
    }
    function fill(row, { id, title, note }) {
        const value = document.createElement('input');
        value.type = 'hidden';
        value.name = picker.dataset.name;
        value.value = id;
        row.dataset.id = id;
        row.replaceChildren(value, words(title, note));
        if ('ordered' in picker.dataset) {
            row.append(
                button('↑', `بالا بردن ${title}`, () => { if (row.previousElementSibling) row.previousElementSibling.before(row); }),
                button('↓', `پایین بردن ${title}`, () => { if (row.nextElementSibling) row.nextElementSibling.after(row); }),
            );
        }
        row.append(button('×', `برداشتن ${title}`, () => { row.remove(); input.focus(); }));
    }
    function close() {
        latest += 1;
        active = -1;
        found.hidden = true;
        input.setAttribute('aria-expanded', 'false');
    }
    function add(item) {
        if (single) chosen.replaceChildren();
        if (![...chosen.children].some((row) => row.dataset.id === String(item.id))) {
            const row = document.createElement('li');
            fill(row, item);
            chosen.append(row);
        }
        input.value = '';
        close();
    }
    async function run() {
        const query = input.value.trim();
        latest += 1;
        const mine = latest;
        if (query.length < 2) { close(); return; }
        const mark = picker.dataset.picker.includes('?') ? '&' : '?';
        const response = await fetch(`${picker.dataset.picker}${mark}q=${encodeURIComponent(query)}`).catch(() => null);
        if (mine !== latest) return;
        const items = response && response.ok ? await response.json() : null;
        if (mine !== latest) return;
        active = -1;
        found.replaceChildren(...(items || []).map((item) => {
            const row = document.createElement('li');
            row.setAttribute('role', 'option');
            row.append(words(item.title, item.note));
            // Before the input loses focus, which closes the list.
            row.addEventListener('mousedown', (event) => { event.preventDefault(); add(item); });
            row.pick = () => add(item);
            return row;
        }));
        if (!found.children.length) {
            const empty = document.createElement('li');
            empty.className = 'is-empty';
            empty.textContent = items ? 'چیزی پیدا نشد.' : 'جست‌وجو انجام نشد. دوباره بنویسید.';
            found.append(empty);
        }
        found.hidden = false;
        input.setAttribute('aria-expanded', 'true');
    }

    [...chosen.children].forEach((row) => fill(row, row.dataset));
    input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 250); });
    input.addEventListener('blur', close);
    input.addEventListener('keydown', (event) => {
        const rows = [...found.querySelectorAll('[role=option]')];
        if (event.key === 'Enter') {
            // Never send the form from here: the name typed is not a choice yet.
            event.preventDefault();
            if (!found.hidden && rows.length) rows[Math.max(0, active)].pick();
        } else if (event.key === 'Escape') {
            close();
        } else if ((event.key === 'ArrowDown' || event.key === 'ArrowUp') && rows.length) {
            event.preventDefault();
            active = (active + (event.key === 'ArrowDown' ? 1 : -1) + rows.length) % rows.length;
            rows.forEach((row, place) => row.setAttribute('aria-selected', String(place === active)));
        }
    });
});
