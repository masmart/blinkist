(function () {
    'use strict';

    const body = document.body;
    const read = (root, id) => JSON.parse(root.getElementById(id).textContent);
    // These describe the idea on screen and change when a page is turned.
    let state = read(document, 'state');
    let text = document.getElementById('text');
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
        });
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
        });
    }

    // Audio --------------------------------------------------------------
    // One <audio> element plays the whole book. Phones let a playing element
    // move on to the next file by itself, but block a new page from starting.
    const audio = document.getElementById('audio');
    const player = document.getElementById('player');
    const session = audio && navigator.mediaSession;
    let loaded = null; // the order of the idea whose audio is in the player
    let startAt = 0;
    let savedAt = 0;

    function savePosition() {
        if (!audio || loaded !== state.order || !audio.duration || startAt) return;
        savedAt = audio.currentTime;
        fetch(body.dataset.positionUrl, {
            method: 'POST',
            keepalive: true,
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': token },
            body: JSON.stringify({ order: loaded, second: Math.floor(audio.currentTime) }),
        }).catch(() => { /* the next report will do */ });
    }

    function start() {
        // A dropped connection leaves the element broken until it reloads.
        if (audio.error) {
            startAt = audio.currentTime || startAt;
            audio.load();
        }
        return audio.play().catch(() => { /* the browser wants a tap first */ });
    }

    function loadAudio(source, order, second) {
        if (!audio) return;
        loaded = order;
        startAt = second || 0;
        savedAt = startAt;
        player.hidden = !source;
        if (source) {
            audio.src = source;
        } else {
            audio.pause();
            audio.removeAttribute('src');
            audio.load();
        }
    }

    function describe() {
        if (!session || typeof MediaMetadata === 'undefined') return;
        const info = read(document, 'media-info');
        session.metadata = new MediaMetadata({
            title: state.title, artist: info.author, album: info.book,
            artwork: [{ src: new URL(info.cover, window.location.href).href }],
        });
        control('previoustrack', () => {
            if (audio.currentTime > 5 || !state.previous) audio.currentTime = 0;
            else follow(state.previous);
        });
        control('nexttrack', state.following && (() => follow(state.following)));
    }
    function control(action, handler) {
        try { session.setActionHandler(action, handler); } catch (error) { /* not offered by this browser */ }
    }

    // Turning pages ------------------------------------------------------
    let turns = 0;
    // Until some time has passed, or sooner if the connection comes back.
    const wait = (time) => new Promise((resolve) => {
        setTimeout(resolve, time);
        window.addEventListener('online', resolve, { once: true });
    });

    async function fetchPage(url) {
        const response = await fetch(url, { cache: 'no-store' });
        const page = new DOMParser().parseFromString(await response.text(), 'text/html');
        // Signed out, or the subscription ended: this is some other page.
        return response.ok && page.getElementById('state') ? page : null;
    }

    function show(page) {
        state = read(page, 'state');
        document.title = page.title;
        ['.page', '.bar-progress', '.idea-list ol'].forEach((selector) => {
            document.querySelector(selector).replaceWith(document.adoptNode(page.querySelector(selector)));
        });
        text = document.getElementById('text');
        document.getElementById('mark').hidden = true;
        showList(false);
        state.highlights.forEach(paint);
        window.scrollTo(0, 0);
    }

    // ``known`` is a neighbour whose audio address we already have, so its
    // sound starts at once, even on a locked phone, while the text follows.
    async function go(url, { push = true, known = null, play = false } = {}) {
        turns += 1;
        const turn = turns;
        const playing = Boolean(audio) && (play || !audio.paused);
        savePosition();
        if (playing) {
            if (known && known.audio) {
                loadAudio(known.audio, known.order, 0);
                start();
            } else {
                audio.pause();
            }
        }
        let page;
        for (let attempt = 0; page === undefined; attempt += 1) {
            try {
                page = await fetchPage(url);
            } catch (error) {
                if (turn !== turns) return;
                // With sound already moving on, keep it and try the text again.
                if (!playing || !known || !known.audio) {
                    say('صفحه باز نشد. اتصال اینترنت را بررسی کنید.');
                    return;
                }
                if (attempt === 0) say('اتصال قطع است؛ متن بعدی کمی دیرتر می‌آید.');
                await wait(Math.min(15000, 3000 * (attempt + 1)));
            }
            if (turn !== turns) return;
        }
        if (page === null) { window.location.href = url; return; }
        show(page);
        if (push) window.history.pushState(null, '', url);
        if (!playing) document.querySelector('.page h1').focus({ preventScroll: true });
        if (!audio) return;
        if (loaded !== state.order) {
            loadAudio(state.audio, state.order, state.second);
            if (playing && state.audio) start();
        } else if (playing && audio.error) {
            start();
        }
        describe();
    }
    const follow = (item, play) => go(item.url, { known: item, play });

    document.addEventListener('click', (event) => {
        const link = event.target.closest('a[rel="next"], a[rel="prev"], .idea-list a');
        if (!link || event.button || event.ctrlKey || event.metaKey || event.shiftKey || event.altKey) return;
        event.preventDefault();
        const known = { next: state.following, prev: state.previous }[link.rel];
        if (known) follow(known);
        else if (!link.hasAttribute('aria-current')) go(link.href);
        else showList(false);
    });
    window.addEventListener('popstate', () => go(window.location.href, { push: false }));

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
        const jump = (seconds) => { audio.currentTime = Math.max(0, Math.min(audio.duration || 0, seconds)); };
        const refresh = () => {
            play.textContent = audio.paused ? '▶' : '❚❚';
            play.setAttribute('aria-label', audio.paused ? 'پخش' : 'توقف');
            document.getElementById('now').textContent = clock(audio.currentTime);
            document.getElementById('total').textContent = clock(audio.duration);
            seek.value = audio.duration ? audio.currentTime * 100 / audio.duration : 0;
        };
        // The lock screen moves its own bar between these reports.
        const report = () => {
            if (!session) return;
            session.playbackState = audio.paused ? 'paused' : 'playing';
            if (session.setPositionState && Number.isFinite(audio.duration)) {
                session.setPositionState({
                    duration: audio.duration, position: Math.min(audio.currentTime, audio.duration), playbackRate: audio.playbackRate,
                });
            }
        };
        setSpeed(speeds.includes(Number(load('speed', '1'))) ? Number(load('speed', '1')) : 1);
        speed.addEventListener('click', () => setSpeed(speeds[(speeds.indexOf(audio.playbackRate) + 1) % speeds.length]));

        play.addEventListener('click', () => (audio.paused ? start() : audio.pause()));
        seek.addEventListener('input', () => jump(seek.value * (audio.duration || 0) / 100));
        document.querySelectorAll('[data-skip]').forEach((button) => button.addEventListener('click', () => {
            jump(audio.currentTime + Number(button.dataset.skip));
        }));

        audio.addEventListener('loadedmetadata', () => {
            // Someone who stopped at the very end hears the idea again.
            if (startAt && startAt < audio.duration - 5) audio.currentTime = startAt;
            startAt = 0;
            refresh();
            report();
        });
        ['play', 'pause', 'emptied', 'timeupdate'].forEach((name) => audio.addEventListener(name, refresh));
        ['play', 'pause', 'seeked', 'ratechange'].forEach((name) => audio.addEventListener(name, report));
        ['pause', 'seeked'].forEach((name) => audio.addEventListener(name, savePosition));
        audio.addEventListener('timeupdate', () => { if (audio.currentTime - savedAt >= 10) savePosition(); });
        audio.addEventListener('error', () => say('صوت بارگذاری نشد.'));
        audio.addEventListener('ended', () => {
            // While the text is still on its way, the neighbours are not known.
            if (loaded === state.order && state.following) follow(state.following, true);
        });
        window.addEventListener('pagehide', savePosition);
        document.addEventListener('visibilitychange', () => { if (document.hidden) savePosition(); });

        if (session) {
            control('play', start);
            control('pause', () => audio.pause());
            control('seekto', (details) => jump(details.seekTime));
        }
        loadAudio(state.audio, state.order, state.second);
        describe();
        if (state.audio && new URLSearchParams(window.location.search).has('play')) start();
    }

    document.addEventListener('keydown', (event) => {
        if (event.ctrlKey || event.metaKey || event.altKey || event.target.closest('input, button, a')) return;
        // Persian pages turn from right to left.
        if (event.key === 'ArrowLeft' && state.following) follow(state.following);
        if (event.key === 'ArrowRight' && state.previous) follow(state.previous);
        if (event.key === ' ' && audio && !player.hidden) { event.preventDefault(); document.getElementById('play').click(); }
        if (event.key === 'Escape') showList(false);
    });
}());
