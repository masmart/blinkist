// Members' pages: the taking-turns suggestions, switches that save themselves,
// copying of highlights, small windows, and the connection check.
(function () {
    'use strict';

    const TURN = 7000;

    function setHero(hero) {
        const slides = [...hero.querySelectorAll('[data-hero-slide]')];
        const dots = [...hero.querySelectorAll('[data-hero-dot]')];
        const pause = hero.querySelector('[data-hero-pause]');
        if (!pause) return;
        let now = 0;
        let spent = 0;
        let last = performance.now();
        let stopped = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        let held = false;
        const show = (number) => {
            now = number % slides.length;
            spent = 0;
            slides.forEach((slide, place) => { slide.hidden = place !== now; });
            dots.forEach((dot, place) => {
                if (place === now) dot.setAttribute('aria-current', 'true');
                else dot.removeAttribute('aria-current');
                dot.firstElementChild.style.width = '';
            });
        };
        const mark = () => {
            pause.setAttribute('aria-pressed', stopped);
            pause.setAttribute('aria-label', stopped ? 'ادامهٔ نمایش' : 'نگه داشتن');
            if (stopped) dots[now].firstElementChild.style.width = '100%';
        };
        dots.forEach((dot, place) => dot.addEventListener('click', () => { show(place); mark(); }));
        pause.addEventListener('click', () => { stopped = !stopped; spent = 0; mark(); });
        hero.addEventListener('pointerenter', () => { held = true; });
        hero.addEventListener('pointerleave', () => { held = false; });
        hero.addEventListener('focusin', () => { held = true; });
        hero.addEventListener('focusout', () => { held = false; });
        const timer = setInterval(() => {
            if (!hero.isConnected) { clearInterval(timer); return; }
            const moment = performance.now();
            if (!stopped && !held && !document.hidden) {
                spent += moment - last;
                if (spent >= TURN) show(now + 1);
                dots[now].firstElementChild.style.width = `${Math.min(100, spent / TURN * 100)}%`;
            }
            last = moment;
        }, 200);
        mark();
    }

    // Each change is sent at once; the form still works without this file.
    function setSwitches(form) {
        const all = form.querySelector('[data-all]');
        const said = form.querySelector('[data-saved]');
        const boxes = [...form.querySelectorAll('.switch:not([data-all])')];
        let turn = Promise.resolve();
        const save = () => {
            const data = new FormData(form);
            turn = turn.then(async () => {
                const response = await fetch(form.getAttribute('action') || window.location.href, { method: 'POST', body: data }).catch(() => null);
                said.textContent = response && response.ok && !response.url.includes('/login') ? 'ذخیره شد.' : 'ذخیره نشد. اتصالتان را ببینید و دوباره امتحان کنید.';
            });
        };
        const arrange = () => {
            if (!all) return;
            form.querySelectorAll('[data-group]').forEach((group) => { group.disabled = !all.checked; });
            form.querySelector('[data-all-off]').hidden = all.checked;
        };
        form.addEventListener('change', (event) => {
            const box = event.target;
            if (box === all) {
                boxes.forEach((item) => { item.checked = all.checked; });
            } else if (!boxes.some((item) => item.checked)) {
                if ('leastOne' in form.dataset) {
                    box.checked = true;
                    said.textContent = 'دست‌کم یکی باید روشن بماند.';
                    return;
                }
                if (all) all.checked = false;
            }
            arrange();
            save();
        });
    }

    async function toClipboard(text, status) {
        let done = true;
        try { await navigator.clipboard.writeText(text); } catch (error) { done = false; }
        if (status) status.textContent = done ? 'کپی شد' : 'کپی نشد';
        return done;
    }

    function setCopy() {
        const status = document.querySelector('[data-copy-status]');
        document.querySelectorAll('[data-copy-icon]').forEach((button) => button.addEventListener('click', async () => {
            const done = await toClipboard(button.closest('li').querySelector('[data-copy-source]').textContent, status);
            button.classList.toggle('is-done', done);
            setTimeout(() => button.classList.remove('is-done'), 1500);
        }));
        const every = document.querySelector('[data-copy-all]');
        if (every) every.addEventListener('click', async () => {
            const text = [...document.querySelectorAll('[data-copy-source]')].map((item) => item.textContent).join('\n\n');
            const label = every.querySelector('span');
            label.textContent = await toClipboard(text, status) ? 'کپی شد' : 'کپی نشد';
            setTimeout(() => { label.textContent = 'کپی همه'; }, 1500);
        });
    }

    function listen(address) {
        return new Promise((resolve) => {
            const sound = new Audio();
            const finish = (answer) => { clearTimeout(timer); sound.removeAttribute('src'); sound.load(); resolve(answer); };
            const timer = setTimeout(() => finish('failed'), 10000);
            sound.addEventListener('loadedmetadata', () => finish('ok'), { once: true });
            sound.addEventListener('error', () => finish('failed'), { once: true });
            sound.preload = 'metadata';
            sound.src = address;
        });
    }

    function setCheck(part) {
        const button = part.querySelector('[data-check-go]');
        const box = part.querySelector('[data-check-result]');
        const say = (lines) => box.replaceChildren(...lines.map((line) => {
            const row = document.createElement('p');
            row.textContent = line;
            return row;
        }));
        button.addEventListener('click', async () => {
            button.disabled = true;
            box.hidden = false;
            say(['در حال بررسی…']);
            try {
                const start = performance.now();
                const plan = await (await fetch(part.dataset.check, { cache: 'no-store' })).json();
                const speed = Math.round(performance.now() - start);
                const sound = plan.sound ? await listen(plan.sound) : 'none';
                const response = await fetch(part.dataset.check, {
                    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-CSRFToken': part.dataset.token },
                    body: JSON.stringify({ server_ms: speed, sound }),
                });
                if (!response.ok) throw new Error(response.status);
                const { code } = await response.json();
                say([
                    `اتصال به ورق: برقرار (${new Intl.NumberFormat('fa').format(speed)} هزارم ثانیه)`,
                    plan.can_read ? 'حساب: به همهٔ کتاب‌ها دسترسی دارد' : 'حساب: فقط کتاب رایگان روز باز است',
                    { ok: 'صدا: پخش می‌شود', failed: 'صدا: باز نشد', none: 'صدا: نمونه‌ای برای امتحان نبود' }[sound],
                    `کد پیگیری: ${code}`,
                ]);
            } catch (error) {
                say(['اتصال به ورق برقرار نشد یا کار نیمه‌تمام ماند. اینترنتتان را ببینید و دوباره امتحان کنید.']);
            }
            button.disabled = false;
        });
    }

    // The top of a book's page takes a pale shade of its cover. Without it (an
    // old browser, or a storage that lets no other site read) the colour stays.
    function setTint(top) {
        if (!top.dataset.tint) return;
        const cover = new Image();
        cover.crossOrigin = 'anonymous';
        cover.addEventListener('load', () => {
            const side = 32;
            const canvas = document.createElement('canvas');
            canvas.width = canvas.height = side;
            const paper = canvas.getContext('2d', { willReadFrequently: true });
            paper.drawImage(cover, 0, 0, side, side);
            let dots;
            try { dots = paper.getImageData(0, 0, side, side).data; } catch (error) { return; }
            // Twelve groups of like colours; strong colours count for more.
            const groups = Array.from({ length: 12 }, () => ({ weight: 0, x: 0, y: 0 }));
            let all = 0;
            for (let at = 0; at < dots.length; at += 4) {
                if (dots[at + 3] < 200) continue;
                const [red, green, blue] = [dots[at] / 255, dots[at + 1] / 255, dots[at + 2] / 255];
                const strength = Math.max(red, green, blue) - Math.min(red, green, blue);
                all += 1;
                if (strength < 0.12) continue;
                const angle = Math.atan2(Math.sqrt(3) * (green - blue), 2 * red - green - blue);
                const group = groups[Math.floor((angle / Math.PI + 1) * 6) % 12];
                group.weight += strength;
                group.x += Math.cos(angle) * strength;
                group.y += Math.sin(angle) * strength;
            }
            const best = groups.reduce((one, other) => (other.weight > one.weight ? other : one));
            const hue = Math.round(Math.atan2(best.y, best.x) * 180 / Math.PI + 360) % 360;
            top.style.setProperty('--tint', best.weight > all * 0.02 ? `hsl(${hue} 62% 85%)` : '#DDE7E4');
        }, { once: true });
        cover.src = top.dataset.tint;
    }

    function setParts(section) {
        const tabs = [...section.querySelectorAll('[role=tab]')];
        const pick = (chosen) => tabs.forEach((tab) => {
            tab.setAttribute('aria-selected', tab === chosen);
            tab.tabIndex = tab === chosen ? 0 : -1;
            document.getElementById(tab.getAttribute('aria-controls')).hidden = tab !== chosen;
        });
        tabs.forEach((tab, place) => {
            tab.addEventListener('click', () => pick(tab));
            tab.addEventListener('keydown', (event) => {
                // Right to left: the left arrow goes on.
                const step = { ArrowLeft: 1, ArrowRight: -1 }[event.key];
                if (!step) return;
                const next = tabs[(place + step + tabs.length) % tabs.length];
                pick(next);
                next.focus();
            });
        });
    }

    function open() {
        document.querySelectorAll('[data-parts]').forEach(setParts);
        document.querySelectorAll('[data-tint]').forEach(setTint);
        document.querySelectorAll('[data-hero]').forEach(setHero);
        document.querySelectorAll('[data-switches]').forEach(setSwitches);
        document.querySelectorAll('[data-check]').forEach(setCheck);
        setCopy();
        document.querySelectorAll('[data-print]').forEach((button) => button.addEventListener('click', () => window.print()));
        document.querySelectorAll('[data-dialog]').forEach((button) => {
            const dialog = document.getElementById(button.dataset.dialog);
            button.addEventListener('click', () => dialog.showModal());
            dialog.querySelector('[data-dialog-close]').addEventListener('click', () => dialog.close());
        });
    }

    if (window.Turbo) document.addEventListener('turbo:load', open);
    else open();
}());
