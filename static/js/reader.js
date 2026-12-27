// Everything a reader page needs. It runs once for each such page, and the
// signal removes its document-wide listeners when Turbo leaves the page.
function openReader(signal) {
    'use strict';

    const { body } = document;
    const { Player } = window;
    const { say } = Player;
    const state = JSON.parse(document.getElementById('state').textContent);
    const isMember = body.dataset.member === '1';
    const sections = [...document.querySelectorAll('.idea')];
    const token = document.querySelector('meta[name="csrf-token"]').content;

    // Settings live in this browser only; private windows may refuse storage.
    function load(key, fallback) {
        try { return localStorage.getItem('reader.' + key) || fallback; } catch (error) { return fallback; }
    }
    function save(key, value) {
        try { localStorage.setItem('reader.' + key, value); } catch (error) { /* keep the default next time */ }
    }

    // A row of buttons, one of which is on.
    function choice(key, attribute, options) {
        const buttons = [...document.querySelectorAll(`[${attribute}]`)];
        const apply = (value) => {
            body.dataset[key] = value;
            buttons.forEach((button) => button.setAttribute('aria-pressed', String(button.getAttribute(attribute) === value)));
        };
        const set = (value) => { save(key === 'size' ? 'text' : key, value); apply(value); };
        const kept = load(key === 'size' ? 'text' : key, options[0]);
        apply(options.includes(kept) ? kept : options[0]);
        buttons.forEach((button) => button.addEventListener('click', () => set(button.getAttribute(attribute))));
        return () => set(options[0]);
    }
    const resets = [
        choice('size', 'data-size', ['small', 'medium', 'large']),
        choice('theme', 'data-theme-pick', ['light', 'sepia', 'dark']),
    ];
    document.querySelector('[data-reset]').addEventListener('click', () => resets.forEach((reset) => reset()));

    // Tools beside the page. On a small screen they lie over the text, closed at first.
    const wide = window.matchMedia('(min-width: 1024px)');
    const toggle = document.querySelector('.tools-toggle');
    function fold(isFolded) {
        body.classList.toggle('is-folded', isFolded);
        toggle.setAttribute('aria-expanded', String(!isFolded));
    }
    const settle = () => fold(!wide.matches || load('tools', 'open') === 'closed');
    settle();
    wide.addEventListener('change', settle, { signal });
    document.querySelectorAll('[data-tools-toggle]').forEach((button) => button.addEventListener('click', () => {
        fold(!body.classList.contains('is-folded'));
        if (wide.matches) save('tools', body.classList.contains('is-folded') ? 'closed' : 'open');
    }));
    const folds = [...document.querySelectorAll('[data-fold]')];
    folds.forEach((button) => button.addEventListener('click', () => folds.forEach((item) => {
        const isOpen = item === button && item.getAttribute('aria-expanded') !== 'true';
        item.setAttribute('aria-expanded', String(isOpen));
        document.getElementById(item.getAttribute('aria-controls')).hidden = !isOpen;
    })));

    // Highlights ---------------------------------------------------------
    // A saved highlight is plain text, so find it again by comparing letters
    // with every run of whitespace ignored, then wrap the matching nodes.
    const texts = new Map([...document.querySelectorAll('.text')].map((item) => [Number(item.dataset.idea), item]));
    function paint(highlight) {
        const text = texts.get(highlight.idea);
        if (!text) return;
        const walker = document.createTreeWalker(text, NodeFilter.SHOW_TEXT);
        const letters = [];
        let joined = '';
        for (let node = walker.nextNode(); node; node = walker.nextNode()) {
            for (let index = 0; index < node.data.length; index += 1) {
                if (!/\s/.test(node.data[index])) {
                    letters.push([node, index]);
                    joined += node.data[index];
                }
            }
        }
        const wanted = highlight.text.replace(/\s+/g, '');
        const start = wanted ? joined.indexOf(wanted) : -1;
        if (start < 0) return;
        const parts = new Map();
        letters.slice(start, start + wanted.length).forEach(([node, index]) => {
            const range = parts.get(node) || [index, index];
            parts.set(node, [range[0], index]);
        });
        parts.forEach(([from, to], node) => {
            const range = document.createRange();
            range.setStart(node, from);
            range.setEnd(node, to + 1);
            const mark = document.createElement('mark');
            mark.dataset.id = highlight.id;
            mark.title = 'برای حذف هایلایت بزنید';
            range.surroundContents(mark);
        });
    }

    async function send(url, data) {
        const response = await fetch(url, {
            method: 'POST',
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token },
            body: JSON.stringify(data || {}),
        });
        if (!response.ok) throw new Error(String(response.status));
        return response.json();
    }

    if (isMember) {
        state.highlights.forEach(paint);

        const button = document.getElementById('mark');
        let picked = '';
        let pickedIdea = 0;
        document.addEventListener('selectionchange', () => {
            const selection = window.getSelection();
            const parent = (node) => node && (node.nodeType === Node.TEXT_NODE ? node.parentElement : node).closest('.text');
            const text = selection.rangeCount && !selection.isCollapsed ? parent(selection.anchorNode) : null;
            // One highlight belongs to one idea.
            picked = text && text === parent(selection.focusNode) ? selection.toString().trim() : '';
            pickedIdea = text ? Number(text.dataset.idea) : 0;
            button.hidden = !picked;
            if (!picked) return;
            const box = selection.getRangeAt(0).getBoundingClientRect();
            button.style.top = (window.scrollY + box.bottom + 12) + 'px';
            button.style.left = Math.min(window.innerWidth - 60, Math.max(60, box.left + box.width / 2)) + 'px';
        }, { signal });
        // Keep the selection alive while the button is pressed.
        button.addEventListener('pointerdown', (event) => event.preventDefault());
        button.addEventListener('click', async () => {
            const chosen = picked;
            const idea = pickedIdea;
            if (chosen.length > 2000) { say('این بخش طولانی است. کوتاه‌تر انتخاب کنید.'); return; }
            try {
                const saved = await send(body.dataset.highlightUrl, { idea_id: idea, text: chosen });
                window.getSelection().removeAllRanges();
                if (!document.querySelector(`mark[data-id="${saved.id}"]`)) paint({ ...saved, idea });
                say('هایلایت شد');
            } catch (error) {
                say('ذخیره نشد. دوباره تلاش کنید.');
            }
        });
        document.addEventListener('click', async (event) => {
            const mark = event.target.closest('.text mark');
            if (!mark || !window.getSelection().isCollapsed || !window.confirm('این هایلایت حذف شود؟')) return;
            try {
                await send(`/book/highlight/${mark.dataset.id}/remove`);
                const text = mark.closest('.text');
                text.querySelectorAll(`mark[data-id="${mark.dataset.id}"]`).forEach((item) => {
                    item.replaceWith(...item.childNodes);
                });
                text.normalize();
            } catch (error) {
                say('حذف نشد. دوباره تلاش کنید.');
            }
        }, { signal });
    }

    // Moving through the page ---------------------------------------------
    let order = state.order;
    let quietUntil = 0; // while the page scrolls by itself

    function show(next) {
        if (next === order) return;
        order = next;
        const chapter = state.chapters.find((item) => item.order === order);
        document.title = `${chapter.title} - ${state.book.title}`;
        document.querySelectorAll('.idea-list a').forEach((link) => {
            if (Number(link.dataset.go) === order) link.setAttribute('aria-current', 'true');
            else link.removeAttribute('aria-current');
        });
        // So that a reload, or a shared address, opens the same idea.
        window.Turbo.navigator.history.replace(new URL(chapter.url, window.location.href));
    }
    function scrollTo(next, smooth) {
        const section = document.getElementById('idea-' + next);
        if (!section) return;
        quietUntil = Date.now() + (smooth ? 1200 : 200);
        const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;
        section.scrollIntoView({ behavior: smooth && !calm ? 'smooth' : 'instant' });
        show(next);
    }
    function go(next) {
        scrollTo(next, true);
        // Sound that belongs to this book moves along with the text.
        if (Player.order(state) !== null) Player.play(next);
        report();
        document.querySelector(`#idea-${next} h1`).focus({ preventScroll: true });
    }

    let timer;
    function report() {
        clearTimeout(timer);
        if (!isMember) return;
        // While this book plays, the player says where the reader is.
        if (Player.order(state) !== null && !Player.audio.paused) return;
        timer = setTimeout(() => Player.mark(state.book, order), 1500);
    }
    window.addEventListener('scroll', () => {
        if (Date.now() < quietUntil) return;
        const line = window.innerHeight * 0.4;
        const above = sections.filter((section) => section.getBoundingClientRect().top <= line);
        const next = Number((above.pop() || sections[0]).dataset.order);
        if (next !== order) { show(next); report(); }
    }, { signal, passive: true });
    signal.addEventListener('abort', () => clearTimeout(timer));

    document.querySelector('.idea-list').addEventListener('click', (event) => {
        const link = event.target.closest('a');
        if (!link || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        if (!wide.matches) fold(true);
        go(Number(link.dataset.go));
    });

    document.addEventListener('keydown', (event) => {
        if (event.key === 'Escape' && !wide.matches) fold(true);
        if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest('input, button, a, select, summary')) return;
        const place = state.chapters.findIndex((item) => item.order === order);
        // Persian pages turn from right to left.
        const next = { ArrowLeft: state.chapters[place + 1], ArrowRight: state.chapters[place - 1] }[event.key];
        if (next) go(next.order);
        if (event.key === ' ' && Player.order(state) !== null) {
            event.preventDefault();
            if (Player.audio.paused) Player.start();
            else Player.audio.pause();
        }
    }, { signal });

    // Sound --------------------------------------------------------------
    Player.setViewer({
        state,
        order: () => order,
        // The next idea started: turn to it, unless the reader has scrolled elsewhere.
        follow(from, to) { if (from === order) scrollTo(to, true); },
    });
    if (isMember) Player.mark(state.book, state.order, true);
    const play = new URLSearchParams(window.location.search).has('play');
    const playing = Player.order(state);
    if (playing !== null && !Player.audio.paused && !play) {
        // This very book is being played: the sound says where we are.
        Player.mark(state.book, playing);
    } else if (isMember && playing !== state.order && (play || playing !== null || Player.audio.paused)) {
        // Another book that is playing keeps playing until this one is asked for.
        Player.load(state, state.order, state.second);
    }
    if (play && Player.order(state) !== null && Player.audio.paused) Player.start();
    if (state.order !== state.chapters[0].order) scrollTo(state.order, false);
}

(function () {
    'use strict';
    let leave = null;
    document.addEventListener('turbo:load', () => {
        if (leave) leave.abort();
        leave = null;
        window.Player.setViewer(null);
        window.Player.bind(document.getElementById('player'));
        if (document.body.classList.contains('reader')) {
            leave = new AbortController();
            openReader(leave.signal);
        } else if (document.getElementById('player')) {
            window.Player.restore();
        }
        window.Player.render();
    });
}());
