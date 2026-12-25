// Everything a reader page needs. It runs once for each such page, and the
// signal removes its document-wide listeners when Turbo leaves the page.
function openReader(signal) {
    'use strict';

    const body = document.body;
    const { Player } = window;
    const read = (root, id) => JSON.parse(root.getElementById(id).textContent);
    // These describe the idea on screen and change when a page is turned.
    let state = read(document, 'state');
    let text = document.getElementById('text');
    const token = document.querySelector('meta[name="csrf-token"]').content;

    // Settings live in this browser only; private windows may refuse storage.
    function load(key, fallback) {
        try { return localStorage.getItem('reader.' + key) || fallback; } catch (error) { return fallback; }
    }
    function save(key, value) {
        try { localStorage.setItem('reader.' + key, value); } catch (error) { /* keep the default next time */ }
    }

    const sizes = [16, 18, 20, 23, 26];
    let size = Math.min(sizes.length - 1, Math.max(0, parseInt(load('size', '1'), 10) || 0));
    const applySize = () => body.style.setProperty('--size', sizes[size] + 'px');
    applySize();
    document.querySelectorAll('[data-size]').forEach((button) => button.addEventListener('click', () => {
        size = Math.min(sizes.length - 1, Math.max(0, size + Number(button.dataset.size)));
        save('size', size);
        applySize();
    }));

    const themes = ['light', 'sepia', 'dark'];
    body.dataset.theme = themes.includes(load('theme', 'light')) ? load('theme', 'light') : 'light';
    document.querySelector('[data-theme-toggle]').addEventListener('click', () => {
        body.dataset.theme = themes[(themes.indexOf(body.dataset.theme) + 1) % themes.length];
        save('theme', body.dataset.theme);
    });

    const list = document.getElementById('idea-list');
    const toggle = document.querySelector('[data-list-toggle]');
    function showList(open) {
        list.hidden = !open;
        toggle.setAttribute('aria-expanded', String(open));
    }
    toggle.addEventListener('click', () => showList(list.hidden));
    document.addEventListener('click', (event) => {
        if (!list.contains(event.target) && event.target !== toggle) showList(false);
    }, { signal });

    const { say } = Player;

    // Highlights ---------------------------------------------------------
    // A saved highlight is plain text, so find it again by comparing letters
    // with every run of whitespace ignored, then wrap the matching nodes.
    function paint(highlight) {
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

    if (body.dataset.member === '1') {
        state.highlights.forEach(paint);

        const button = document.getElementById('mark');
        let picked = '';
        document.addEventListener('selectionchange', () => {
            const selection = window.getSelection();
            const inside = selection.rangeCount && !selection.isCollapsed
                && text.contains(selection.anchorNode) && text.contains(selection.focusNode);
            picked = inside ? selection.toString().trim() : '';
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
            const idea = state.idea;
            if (chosen.length > 2000) { say('این بخش طولانی است. کوتاه‌تر انتخاب کنید.'); return; }
            try {
                const saved = await send(body.dataset.highlightUrl, { idea_id: idea, text: chosen });
                if (state.idea !== idea) { say('هایلایت شد'); return; }
                window.getSelection().removeAllRanges();
                if (!text.querySelector(`mark[data-id="${saved.id}"]`)) paint(saved);
                say('هایلایت شد');
            } catch (error) {
                say('ذخیره نشد. دوباره تلاش کنید.');
            }
        });
        document.addEventListener('click', async (event) => {
            const mark = event.target.closest('#text mark');
            if (!mark || !window.getSelection().isCollapsed || !window.confirm('این هایلایت حذف شود؟')) return;
            try {
                await send(`/book/highlight/${mark.dataset.id}/remove`);
                text.querySelectorAll(`mark[data-id="${mark.dataset.id}"]`).forEach((item) => {
                    item.replaceWith(...item.childNodes);
                });
                text.normalize();
            } catch (error) {
                say('حذف نشد. دوباره تلاش کنید.');
            }
        }, { signal });
    }

    // Turning pages ------------------------------------------------------
    function show(page, url, quiet) {
        state = read(page, 'state');
        document.title = page.title;
        ['.page', '.bar-progress', '.idea-list ol', '#state'].forEach((selector) => {
            document.querySelector(selector).replaceWith(document.adoptNode(page.querySelector(selector)));
        });
        text = document.getElementById('text');
        document.getElementById('mark').hidden = true;
        showList(false);
        state.highlights.forEach(paint);
        window.scrollTo(0, 0);
        window.Turbo.navigator.history.push(new URL(url, window.location.href));
        if (!quiet) document.querySelector('.page h1').focus({ preventScroll: true });
        Player.render();
    }

    let turns = 0;
    async function go(item) {
        // Sound that belongs to this page moves along with the text.
        if (Player.attached()) { Player.advance(item); return; }
        turns += 1;
        const turn = turns;
        let page;
        try {
            page = await Player.fetchPage(item.url);
        } catch (error) {
            if (turn === turns) say('صفحه باز نشد. اتصال اینترنت را بررسی کنید.');
            return;
        }
        if (turn !== turns || signal.aborted) return;
        if (page) show(page, item.url);
        else window.location.href = item.url;
    }

    document.addEventListener('click', (event) => {
        const link = event.target.closest('a[rel="next"], a[rel="prev"], .idea-list a');
        if (!link || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        const known = { next: state.following, prev: state.previous }[link.rel];
        if (link.hasAttribute('aria-current')) showList(false);
        else go(known || { url: link.href });
    }, { signal, capture: true });

    document.addEventListener('keydown', (event) => {
        if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest('input, button, a, select')) return;
        // Persian pages turn from right to left.
        if (event.key === 'ArrowLeft' && state.following) go(state.following);
        if (event.key === 'ArrowRight' && state.previous) go(state.previous);
        if (event.key === ' ' && Player.track() && Player.track().audio) {
            event.preventDefault();
            if (Player.audio.paused) Player.start();
            else Player.audio.pause();
        }
        if (event.key === 'Escape') showList(false);
    }, { signal });

    // Sound --------------------------------------------------------------
    Player.setViewer({ state: () => state, show });
    const play = new URLSearchParams(window.location.search).has('play');
    const track = Player.track();
    const elsewhere = track && track.url !== state.url && !Player.audio.paused;
    // Another idea that is playing keeps playing until this one is asked for.
    if (body.dataset.member === '1' && !(track && track.url === state.url) && (play || !elsewhere)) {
        Player.load(state, state.second);
    }
    if (play && state.audio && Player.audio.paused) Player.start();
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
