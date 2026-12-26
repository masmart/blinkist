// The welcome questions: which step shows, what the answers point to, and nothing sent before sign-up but the goals.
(function () {
    'use strict';

    const root = document.querySelector('[data-start]');
    if (!root) return;
    const KEY = 'start-answers';
    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
    const persian = (number) => String(number).replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[digit]);
    const wait = (time) => new Promise((done) => { setTimeout(done, calm ? 0 : time); });
    const steps = [...root.querySelectorAll('[data-step]')];
    const back = root.querySelector('[data-back]');
    const stages = root.querySelector('[data-stages]');
    const areas = [...root.querySelectorAll('[data-area]')];

    let saved = {};
    try { saved = JSON.parse(sessionStorage.getItem(KEY)) || {}; } catch (error) { /* start afresh */ }
    const answers = saved.answers || {};
    let reached = saved.reached || 0;
    let current = -1;
    let picks = []; // the books on offer
    let picksFor = null;
    let isBuilt = false;
    let isBuilding = false;

    function save() {
        try { sessionStorage.setItem(KEY, JSON.stringify({ answers, reached })); } catch (error) { /* private window */ }
    }
    const kind = (index) => steps[index].dataset.kind;
    const isEmptyBook = (index) => kind(index) === 'book' && !steps[index].querySelector('[data-book]');

    async function loadBooks() {
        const goals = answers.goals || [];
        if (picksFor === goals.join()) return;
        const query = new URLSearchParams(goals.map((goal) => ['goal', goal]));
        picks = [];
        try {
            const response = await fetch(`${root.dataset.books}?${query}`);
            if (!response.ok) throw new Error(response.status);
            const holder = document.createElement('template');
            holder.innerHTML = await response.text();
            picks = [...holder.content.querySelectorAll('[data-book]')];
            picksFor = goals.join();
        } catch (error) { /* without books, their steps are skipped */ }
        root.querySelectorAll('[data-cover]').forEach((holder, index) => {
            const book = picks[index];
            const old = holder.querySelector('[data-book]');
            if (old && book && old.dataset.book === book.dataset.book) return;
            holder.replaceChildren(...(book ? [book] : []));
        });
    }

    // Count how often the answers point to each category. Goals weigh the most.
    function suited() {
        const points = new Map();
        const add = (input, weight) => (input.dataset.leads || '').split(' ').filter(Boolean)
            .forEach((id) => points.set(id, (points.get(id) || 0) + weight));
        root.querySelectorAll('.start-option input:checked').forEach((input) => add(input, { goals: 4, motives: 3 }[input.name] || 1));
        root.querySelectorAll('[data-reply]').forEach((button) => { if (answers[button.dataset.reply] === button.value) add(button, 1); });
        return [...points].sort((a, b) => b[1] - a[1]).slice(0, 6).map(([id]) => id);
    }

    function prepare(step) {
        if (step.dataset.kind === 'pause') {
            const says = [...step.querySelectorAll('[data-says]')];
            const chosen = says.find((item) => item.dataset.says && item.dataset.says === answers[item.dataset.about]) || says[0];
            says.forEach((item) => { item.hidden = item !== chosen; });
        }
        if (step.dataset.kind === 'ready') {
            const ids = suited();
            // An area the visitor has removed stays removed.
            areas.forEach((input) => {
                input.closest('label').hidden = !ids.includes(input.value);
                input.checked = ids.includes(input.value) && !(answers.unwanted || []).includes(input.value);
            });
            step.querySelector('[data-picked]').hidden = !ids.length;
            celebrate();
        }
        if (step.dataset.kind === 'join') {
            step.querySelector('[data-liked]').replaceChildren(...steps
                .filter((item) => item.dataset.kind === 'book' && answers[item.dataset.step] === 'yes')
                .map((item) => item.querySelector('[data-book]')).filter(Boolean)
                .map((book) => {
                    const input = document.createElement('input');
                    input.type = 'hidden';
                    input.name = 'book';
                    input.value = book.dataset.book;
                    return input;
                }));
        }
    }

    function refresh() {
        const step = steps[current];
        const next = step.querySelector('[data-next]');
        const choice = answers[step.dataset.step];
        const tips = [...step.querySelectorAll('[data-tip]')];
        const tip = choice && (tips.find((item) => item.dataset.tip === choice) || tips.find((item) => !item.dataset.tip));
        tips.forEach((item) => { item.hidden = item !== tip; });
        if (!next) return;
        if (['rows', 'tiles'].includes(step.dataset.kind)) {
            // Most questions move on by themselves; the button is for tips and for coming back.
            next.hidden = !choice;
        } else {
            next.disabled = (step.dataset.kind === 'chips' && !(choice || []).length) || (step.dataset.kind === 'build' && !isBuilt);
        }
    }

    function show(index) {
        current = index;
        const step = steps[index];
        reached = Math.max(reached, index);
        save();
        steps.forEach((item) => { item.hidden = item !== step; });
        prepare(step);
        refresh();
        back.hidden = index === 0;
        const stage = step.dataset.in;
        stages.hidden = !stage;
        if (stage) {
            const together = steps.filter((item) => item.dataset.in === stage);
            const names = [...stages.children];
            const place = names.findIndex((item) => item.dataset.stage === stage);
            names.forEach((item, number) => {
                item.classList.toggle('is-reached', number <= place);
                item.classList.toggle('is-current', number === place);
                item.style.setProperty('--done', number < place ? 1 : number > place ? 0 : together.indexOf(step) / together.length);
            });
        }
        window.scrollTo(0, 0);
        step.focus({ preventScroll: true });
        if (step.dataset.kind === 'build') build(step);
    }

    let isMoving = false;
    async function go(from, way = 1) {
        if (isMoving) return;
        isMoving = true;
        let index = from + way;
        if (steps[index] && kind(index) === 'book') await loadBooks();
        while (steps[index] && isEmptyBook(index)) index += way;
        isMoving = false;
        if (!steps[index]) return;
        history.pushState({ step: index }, '', `#${steps[index].dataset.step}`);
        show(index);
    }

    function celebrate() {
        if (calm || root.querySelector('.start-confetti')) return;
        const holder = document.createElement('div');
        holder.className = 'start-confetti';
        holder.setAttribute('aria-hidden', 'true');
        const colours = ['#6DDC89', '#2367E9', '#F6B52B', '#EC5462', '#C1B2F7'];
        for (let number = 0; number < 70; number += 1) {
            const piece = document.createElement('i');
            piece.style.cssText = `--x:${Math.random() * 100}%;--colour:${colours[number % 5]};--time:${2.5 + Math.random() * 2}s;--wait:${Math.random()}s`;
            holder.append(piece);
        }
        root.append(holder);
        setTimeout(() => holder.remove(), 6000);
    }

    // The ring stops at each quarter for one short question.
    async function build(step) {
        if (isBuilt || isBuilding) return;
        isBuilding = true;
        const ring = step.querySelector('[data-ring]');
        const parts = step.querySelectorAll('[data-part]');
        const asks = step.querySelectorAll('[data-ask]');
        for (let percent = 0; percent <= 100; percent += 1) {
            if (steps[current] !== step) { isBuilding = false; return; }
            ring.style.setProperty('--percent', percent);
            ring.setAttribute('aria-valuenow', percent);
            ring.querySelector('[data-percent]').textContent = `${persian(percent)}٪`;
            parts.forEach((part, number) => part.classList.toggle('is-done', percent >= (number + 1) * 25));
            const ask = percent % 25 === 0 && percent > 0 && asks[percent / 25 - 1];
            await wait(35);
            if (ask && !answers[ask.querySelector('[data-reply]').dataset.reply]) {
                ask.showModal();
                await new Promise((done) => { ask.addEventListener('close', done, { once: true }); });
            }
        }
        isBuilt = true;
        isBuilding = false;
        refresh();
    }

    root.addEventListener('change', (event) => {
        const input = event.target;
        if (input.dataset.area !== undefined) {
            answers.unwanted = areas.filter((item) => !item.closest('label').hidden && !item.checked).map((item) => item.value);
            save();
            return;
        }
        const step = input.closest('[data-step]');
        if (!step || step.dataset.kind === 'join') return;
        answers[input.name] = input.type === 'checkbox'
            ? [...step.querySelectorAll('input:checked')].map((item) => item.value) : input.value;
        save();
        refresh();
    });

    // A pointer choice moves on at once. Arrow keys only choose, so nobody is carried off mid-list.
    root.addEventListener('click', (event) => {
        const reply = event.target.closest('[data-reply]');
        if (reply) {
            answers[reply.dataset.reply] = reply.value;
            save();
            reply.closest('dialog').close();
            return;
        }
        if (event.target.closest('[data-next]')) { go(current); return; }
        const input = event.target.closest('input[type=radio]');
        // Arrow keys also fire a click, at no point on the screen; labels pass on the real one.
        if (!input || !isPointer) return;
        isPointer = false;
        const step = steps[current];
        const from = current;
        setTimeout(() => { if (current === from && !step.querySelector('[data-tip]:not([hidden])')) go(from); }, calm ? 0 : 350);
    });
    let isPointer = false;
    root.addEventListener('pointerdown', () => { isPointer = true; });
    root.addEventListener('keydown', (event) => {
        isPointer = false;
        if (event.key === 'Enter' && event.target.type === 'radio' && event.target.checked) {
            event.preventDefault();
            go(current);
        }
    });

    root.querySelector('#start-join').addEventListener('submit', () => {
        try { sessionStorage.removeItem(KEY); } catch (error) { /* nothing was kept */ }
    });
    back.addEventListener('click', () => go(current, -1));
    window.addEventListener('popstate', () => {
        const index = steps.findIndex((step) => `#${step.dataset.step}` === location.hash);
        root.querySelectorAll('dialog[open]').forEach((dialog) => dialog.close());
        show(Math.min(Math.max(index, 0), reached));
    });

    async function begin() {
        root.querySelectorAll('.start-option input:not([data-area]), .start-age input').forEach((input) => {
            input.checked = [].concat(answers[input.name] || []).includes(input.value);
        });
        const wanted = Math.min(Math.max(steps.findIndex((step) => `#${step.dataset.step}` === location.hash), 0), reached);
        if (wanted >= steps.findIndex((step) => step.dataset.kind === 'book')) await loadBooks();
        let index = wanted;
        while (isEmptyBook(index)) index += 1;
        if (kind(index) === 'join') prepare(steps.find((step) => step.dataset.kind === 'ready'));
        history.replaceState({ step: index }, '', index ? `#${steps[index].dataset.step}` : location.pathname);
        show(index);
    }
    begin();
}());
