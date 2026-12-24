(function () {
    'use strict';

    const body = document.body;
    const text = document.getElementById('text');
    const token = document.querySelector('meta[name="csrf-token"]').content;
    const fa = (value) => String(value).replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[digit]);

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
    });

    const toast = document.getElementById('toast');
    let toastTimer;
    function say(message) {
        toast.textContent = message;
        toast.hidden = false;
        clearTimeout(toastTimer);
        toastTimer = setTimeout(() => { toast.hidden = true; }, 2500);
    }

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
        JSON.parse(document.getElementById('highlights').textContent).forEach(paint);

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
        });
        // Keep the selection alive while the button is pressed.
        button.addEventListener('pointerdown', (event) => event.preventDefault());
        button.addEventListener('click', async () => {
            const chosen = picked;
            if (chosen.length > 2000) { say('این بخش طولانی است. کوتاه‌تر انتخاب کنید.'); return; }
            try {
                const saved = await send(body.dataset.highlightUrl, { idea_id: Number(body.dataset.idea), text: chosen });
                window.getSelection().removeAllRanges();
                if (!text.querySelector(`mark[data-id="${saved.id}"]`)) paint(saved);
                say('هایلایت شد');
            } catch (error) {
                say('ذخیره نشد. دوباره تلاش کنید.');
            }
        });
        text.addEventListener('click', async (event) => {
            const mark = event.target.closest('mark');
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
        });
    }

    // Audio --------------------------------------------------------------
    const audio = document.getElementById('audio');
    const next = document.querySelector('a[rel="next"]');
    if (audio) {
        const play = document.getElementById('play');
        const seek = document.getElementById('seek');
        const speed = document.getElementById('speed');
        const speeds = [1, 1.25, 1.5, 1.75, 2, 0.75];
        const clock = (seconds) => {
            const whole = Math.floor(seconds || 0);
            return fa(Math.floor(whole / 60) + ':' + String(whole % 60).padStart(2, '0'));
        };
        const setSpeed = (value) => {
            audio.defaultPlaybackRate = value;
            audio.playbackRate = value;
            speed.textContent = fa(value).replace('.', '٫') + '×';
            save('speed', value);
        };
        setSpeed(speeds.includes(Number(load('speed', '1'))) ? Number(load('speed', '1')) : 1);
        speed.addEventListener('click', () => setSpeed(speeds[(speeds.indexOf(audio.playbackRate) + 1) % speeds.length]));

        const start = () => audio.play().catch(() => { /* the browser wants a tap first */ });
        play.addEventListener('click', () => (audio.paused ? start() : audio.pause()));
        audio.addEventListener('play', () => { play.textContent = '❚❚'; play.setAttribute('aria-label', 'توقف'); });
        audio.addEventListener('pause', () => { play.textContent = '▶'; play.setAttribute('aria-label', 'پخش'); });
        audio.addEventListener('error', () => say('صوت بارگذاری نشد.'));
        audio.addEventListener('loadedmetadata', () => { document.getElementById('total').textContent = clock(audio.duration); });
        audio.addEventListener('timeupdate', () => {
            document.getElementById('now').textContent = clock(audio.currentTime);
            if (audio.duration) seek.value = audio.currentTime * 100 / audio.duration;
        });
        seek.addEventListener('input', () => { if (audio.duration) audio.currentTime = seek.value * audio.duration / 100; });
        document.querySelectorAll('[data-skip]').forEach((button) => button.addEventListener('click', () => {
            audio.currentTime = Math.max(0, Math.min(audio.duration || 0, audio.currentTime + Number(button.dataset.skip)));
        }));
        audio.addEventListener('ended', () => {
            if (next) window.location.href = next.href + '?play=1';
        });
        if (new URLSearchParams(window.location.search).has('play')) start();
    }

    document.addEventListener('keydown', (event) => {
        if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest('input, button, a')) return;
        const previous = document.querySelector('a[rel="prev"]');
        // Persian pages turn from right to left.
        if (event.key === 'ArrowLeft' && next) window.location.href = next.href;
        if (event.key === 'ArrowRight' && previous) window.location.href = previous.href;
        if (event.key === ' ' && audio) { event.preventDefault(); document.getElementById('play').click(); }
        if (event.key === 'Escape') showList(false);
    });
}());
