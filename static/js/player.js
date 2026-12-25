// The one audio player of the site. It lives outside the page, so it keeps
// going while Turbo swaps pages; each page only shows controls for it.
(function () {
    'use strict';
    if (window.Player) return;

    const audio = new Audio();
    audio.preload = 'metadata';
    const session = navigator.mediaSession;
    const speeds = [1, 1.25, 1.5, 1.75, 2, 0.75];
    const fa = (value) => String(value).replace(/\d/g, (digit) => '۰۱۲۳۴۵۶۷۸۹'[digit]);
    const meta = (name) => (document.querySelector(`meta[name="${name}"]`) || {}).content || '';
    const wait = (time) => new Promise((resolve) => {
        // Until some time has passed, or sooner if the connection comes back.
        setTimeout(resolve, time);
        window.addEventListener('online', resolve, { once: true });
    });

    let track = null; // the server's description of the idea being played
    let startAt = 0;
    let savedAt = 0;
    let turns = 0;
    let sleep = null; // a time in milliseconds, or 'idea'
    let root = null; // the controls on the current page
    let viewer = null; // the reader page, when one is open

    const same = (one, other) => Boolean(one && other && one.url === other.url);
    // A saved book plays from this device even when there is a connection.
    const source = (url) => (window.Offline && window.Offline.hasMedia(url) ? url + '?offline=1' : url);

    function say(message) {
        const toast = document.getElementById('toast');
        if (!toast) return;
        toast.textContent = message;
        toast.hidden = false;
        clearTimeout(say.timer);
        say.timer = setTimeout(() => { toast.hidden = true; }, 2500);
    }

    function remember() {
        try {
            if (track && !track.provisional) {
                sessionStorage.setItem('player', JSON.stringify({ member: meta('member'), track, second: audio.currentTime || startAt }));
            }
        } catch (error) { /* a reload will then start without the player */ }
    }

    function savePosition() {
        if (!track || track.provisional || !audio.duration || startAt) return;
        savedAt = audio.currentTime;
        remember();
        fetch(track.book.position, {
            method: 'POST',
            keepalive: true,
            headers: { 'Content-Type': 'application/json', 'X-CSRFToken': meta('csrf-token') },
            body: JSON.stringify({ order: track.order, second: Math.floor(audio.currentTime) }),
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

    function load(state, second) {
        track = state;
        startAt = second || 0;
        savedAt = startAt;
        if (state && state.audio) {
            audio.src = source(state.audio);
        } else {
            audio.pause();
            audio.removeAttribute('src');
            audio.load();
        }
        describe();
        render();
    }

    function close() {
        savePosition();
        turns += 1;
        sleep = null;
        load(null);
        try { sessionStorage.removeItem('player'); } catch (error) { /* nothing was kept */ }
    }

    const jump = (seconds) => { audio.currentTime = Math.max(0, Math.min(audio.duration || 0, seconds)); };

    // Moving through a book ------------------------------------------------
    const read = (page) => JSON.parse(page.getElementById('state').textContent);

    async function fetchPage(url) {
        const response = await fetch(url, { cache: 'no-store' });
        const page = new DOMParser().parseFromString(await response.text(), 'text/html');
        // Signed out, or the subscription ended: this is some other page.
        return response.ok && page.getElementById('state') ? page : null;
    }

    // ``item`` is {url, order, audio}; a neighbour's audio address is known, so
    // its sound starts at once, even on a locked phone, while the text follows.
    async function advance(item, play) {
        turns += 1;
        const turn = turns;
        const playing = play || !audio.paused;
        const reader = viewer && same(viewer.state(), track) ? viewer : null;
        savePosition();
        if (playing) {
            if (item.audio) {
                load({ ...track, ...item, title: track.book.title, provisional: true }, 0);
                start();
            } else {
                audio.pause();
            }
        }
        let page;
        for (let attempt = 0; page === undefined; attempt += 1) {
            try {
                page = await fetchPage(item.url);
            } catch (error) {
                if (turn !== turns) return;
                // With sound already moving on, keep it and try the text again.
                if (!playing || !item.audio) {
                    say('صفحه باز نشد. اتصال اینترنت را بررسی کنید.');
                    return;
                }
                if (attempt === 0) say('اتصال قطع است؛ متن بعدی کمی دیرتر می‌آید.');
                await wait(Math.min(15000, 3000 * (attempt + 1)));
            }
            if (turn !== turns) return;
        }
        if (page === null) { window.location.href = item.url; return; }
        const state = read(page);
        if (track.order !== state.order) {
            load(state, state.second);
            if (playing && state.audio) start();
        } else {
            track = state;
            if (playing && audio.error) start();
            describe();
            render();
        }
        remember();
        if (reader && reader === viewer) reader.show(page, item.url, playing);
    }

    // Lock screen ----------------------------------------------------------
    function control(action, handler) {
        try { session.setActionHandler(action, handler); } catch (error) { /* not offered by this browser */ }
    }
    function describe() {
        if (!session || typeof MediaMetadata === 'undefined') return;
        session.metadata = track && track.audio ? new MediaMetadata({
            title: track.title, artist: track.book.author, album: track.book.title,
            artwork: [{ src: new URL(track.book.cover, window.location.href).href }],
        }) : null;
        control('previoustrack', track && (() => {
            if (audio.currentTime > 5 || !track.previous) jump(0);
            else advance(track.previous);
        }));
        control('nexttrack', track && track.following && (() => { advance(track.following); }));
    }
    function report() {
        if (!session) return;
        session.playbackState = audio.paused ? 'paused' : 'playing';
        if (session.setPositionState && Number.isFinite(audio.duration)) {
            session.setPositionState({
                duration: audio.duration, position: Math.min(audio.currentTime, audio.duration), playbackRate: audio.playbackRate,
            });
        }
    }
    if (session) {
        control('play', start);
        control('pause', () => audio.pause());
        control('seekto', (details) => jump(details.seekTime));
    }

    // Controls -------------------------------------------------------------
    const clock = (seconds) => {
        const whole = Math.floor(seconds || 0);
        return fa(Math.floor(whole / 60) + ':' + String(whole % 60).padStart(2, '0'));
    };
    const part = (name) => root.querySelector(`[data-part="${name}"]`);

    function setSpeed(value) {
        audio.defaultPlaybackRate = value;
        audio.playbackRate = value;
        try { localStorage.setItem('reader.speed', value); } catch (error) { /* keep the default next time */ }
        render();
    }

    function render() {
        if (!root) return;
        const here = viewer && viewer.state();
        const attached = same(here, track);
        root.hidden = !(track && track.audio);
        document.body.classList.toggle('has-player', !root.hidden);
        if (root.hidden) return;
        part('play').textContent = audio.paused ? '▶' : '❚❚';
        part('play').setAttribute('aria-label', audio.paused ? 'پخش' : 'توقف');
        part('now').textContent = clock(audio.currentTime);
        part('total').textContent = clock(audio.duration);
        part('seek').value = audio.duration ? audio.currentTime * 100 / audio.duration : 0;
        part('speed').textContent = fa(audio.defaultPlaybackRate).replace('.', '٫') + '×';
        part('title').hidden = attached;
        part('title').href = track.url;
        part('title').textContent = `${track.title} · ${track.book.title}`;
        part('here').hidden = attached || !here || !here.audio;
        if (document.activeElement !== part('sleep')) {
            const left = typeof sleep === 'number' ? Math.max(1, Math.ceil((sleep - Date.now()) / 60000)) : 0;
            part('sleep').value = sleep === 'idea' ? 'idea' : '';
            part('sleep').options[0].textContent = left ? `${fa(left)} دقیقه مانده` : 'تایمر خواب';
        }
    }

    function bind(element) {
        root = element;
        if (!root) return;
        part('play').addEventListener('click', () => (audio.paused ? start() : audio.pause()));
        part('seek').addEventListener('input', (event) => jump(event.target.value * (audio.duration || 0) / 100));
        part('speed').addEventListener('click', () => setSpeed(speeds[(speeds.indexOf(audio.defaultPlaybackRate) + 1) % speeds.length]));
        part('close').addEventListener('click', close);
        part('here').addEventListener('click', () => {
            savePosition();
            turns += 1;
            load(viewer.state(), viewer.state().second);
            start();
        });
        part('sleep').addEventListener('change', (event) => {
            const chosen = event.target.value;
            sleep = chosen === 'idea' ? 'idea' : (Number(chosen) && Date.now() + Number(chosen) * 60000) || null;
            event.target.blur();
            render();
        });
        root.querySelectorAll('[data-skip]').forEach((button) => button.addEventListener('click', () => {
            jump(audio.currentTime + Number(button.dataset.skip));
        }));
        render();
    }

    audio.addEventListener('loadedmetadata', () => {
        // Someone who stopped at the very end hears the idea again.
        if (startAt && startAt < audio.duration - 5) audio.currentTime = startAt;
        startAt = 0;
        render();
        report();
    });
    ['play', 'pause', 'emptied', 'timeupdate'].forEach((name) => audio.addEventListener(name, render));
    ['play', 'pause', 'seeked', 'ratechange'].forEach((name) => audio.addEventListener(name, report));
    ['pause', 'seeked'].forEach((name) => audio.addEventListener(name, savePosition));
    audio.addEventListener('timeupdate', () => {
        // Checked here because phones hold back ordinary timers when locked.
        if (typeof sleep === 'number' && Date.now() >= sleep) {
            sleep = null;
            audio.pause();
        }
        if (audio.currentTime - savedAt >= 10) savePosition();
    });
    audio.addEventListener('error', () => { if (track && track.audio) say('صوت بارگذاری نشد.'); });
    audio.addEventListener('ended', () => {
        if (sleep === 'idea') {
            sleep = null;
            render();
        // While the text is still on its way, the neighbours are not known.
        } else if (track && !track.provisional && track.following) {
            advance(track.following, true);
        }
    });
    window.addEventListener('pagehide', savePosition);
    document.addEventListener('visibilitychange', () => { if (document.hidden) savePosition(); });
    document.addEventListener('click', (event) => {
        // Safari lets a player start later only if a tap has touched it before.
        const link = event.target.closest('a[href*="play=1"]');
        if (link && !track) audio.load();
    });

    let speed = 1;
    try { speed = Number(localStorage.getItem('reader.speed')) || 1; } catch (error) { /* keep the default */ }
    setSpeed(speeds.includes(speed) ? speed : 1);

    window.Player = {
        audio, advance, fetchPage, read, load, start, close, say, bind, render,
        track: () => track,
        attached: () => Boolean(viewer) && same(viewer.state(), track),
        setViewer: (reader) => { viewer = reader; },
        restore() {
            // After a full page load the player comes back paused where it was.
            if (track) return;
            try {
                const kept = JSON.parse(sessionStorage.getItem('player'));
                if (kept && kept.member && kept.member === meta('member')) load(kept.track, kept.second);
            } catch (error) { /* start without it */ }
        },
    };
}());
