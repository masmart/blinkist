(function () {
    'use strict';

    const calm = window.matchMedia('(prefers-reduced-motion: reduce)').matches;

    // The book carousel. Without this script it is a plain row that scrolls.
    const carousel = document.querySelector('[data-carousel]');
    if (carousel) {
        const list = carousel.querySelector('[data-cards]');
        const [back, next] = [carousel.querySelector('[data-back]'), carousel.querySelector('[data-next]')];
        let cards = [];
        let middle = 0;

        const silence = () => list.querySelectorAll('audio').forEach((audio) => audio.pause());
        function arrange() {
            cards.forEach((card, index) => {
                const away = index - middle;
                const side = Math.sign(away);
                // The large card is 15.75rem wide and its neighbours 62% of that.
                card.style.setProperty('--shift', `${-side * (14.5 + (Math.abs(away) - 1) * 11.5)}rem`);
                card.classList.toggle('is-middle', away === 0);
                card.classList.toggle('is-near', Math.abs(away) <= 2);
            });
            back.disabled = middle <= 0;
            next.disabled = middle >= cards.length - 1;
        }
        function go(index) {
            if (index < 0 || index >= cards.length || index === middle) return;
            silence();
            middle = index;
            arrange();
        }
        function fill() {
            cards = [...list.querySelectorAll('[data-card]')];
            middle = Math.min(2, Math.floor(cards.length / 2));
            carousel.classList.toggle('is-live', cards.length > 0);
            arrange();
        }
        back.addEventListener('click', () => go(middle - 1));
        next.addEventListener('click', () => go(middle + 1));

        list.addEventListener('click', (event) => {
            const card = event.target.closest('[data-card]');
            if (!card) return;
            if (cards.indexOf(card) !== middle) {
                event.preventDefault();
                go(cards.indexOf(card));
            } else if (event.target.closest('[data-play]')) {
                const audio = card.querySelector('audio');
                if (audio.paused) audio.play().catch(() => {}); else audio.pause();
            }
        });
        // Keep the card that has the keyboard's focus in view.
        list.addEventListener('focusin', (event) => {
            if (event.target.matches(':focus-visible')) go(cards.indexOf(event.target.closest('[data-card]')));
        });
        // Media events do not bubble, so they are caught on the way down.
        ['play', 'pause', 'ended'].forEach((name) => list.addEventListener(name, ({ target }) => {
            target.closest('[data-card]').classList.toggle('is-playing', !target.paused && !target.ended);
        }, true));
        list.addEventListener('timeupdate', ({ target }) => {
            const share = target.duration ? target.currentTime / target.duration : 0;
            target.closest('[data-card]').querySelector('[data-progress]').style.width = `${share * 100}%`;
        }, true);

        let from = null;
        list.addEventListener('touchstart', (event) => { from = event.touches[0]; }, { passive: true });
        list.addEventListener('touchend', (event) => {
            const to = event.changedTouches[0];
            const across = to.clientX - from.clientX;
            // The page reads from right to left: dragging right brings the next book.
            if (Math.abs(across) > 40 && Math.abs(across) > Math.abs(to.clientY - from.clientY)) go(middle + Math.sign(across));
        });

        const chips = document.querySelector('[data-chips]');
        let latest = 0;
        chips.addEventListener('click', async (event) => {
            const chip = event.target.closest('a');
            if (!chip || event.ctrlKey || event.metaKey || event.shiftKey) return;
            event.preventDefault();
            latest += 1;
            const mine = latest;
            chips.querySelectorAll('a').forEach((item) => {
                item.classList.toggle('is-chosen', item === chip);
                if (item === chip) item.setAttribute('aria-current', 'true'); else item.removeAttribute('aria-current');
            });
            carousel.classList.add('is-loading');
            const response = await fetch(chip.dataset.shelf).catch(() => null);
            const html = response && response.ok ? await response.text().catch(() => null) : null;
            if (mine !== latest) return;
            carousel.classList.remove('is-loading');
            if (html === null) {
                // The category has a page of its own to fall back on.
                window.location.assign(chip.href);
                return;
            }
            silence();
            list.innerHTML = html;
            fill();
        });
        fill();
    }

    // The three wide slides scroll by themselves; the buttons only help.
    document.querySelectorAll('[data-slides]').forEach((section) => {
        const track = section.querySelector('[data-track]');
        const slides = [...track.children];
        const dots = [...section.querySelectorAll('[data-go]')];
        const [back, next] = [section.querySelector('[data-back]'), section.querySelector('[data-next]')];
        const centre = (box) => box.left + box.width / 2;
        const offset = (slide) => centre(slide.getBoundingClientRect()) - centre(track.getBoundingClientRect());
        let current = 0;

        function show() {
            const distances = slides.map((slide) => Math.abs(offset(slide)));
            current = distances.indexOf(Math.min(...distances));
            dots.forEach((dot, index) => {
                if (index === current) dot.setAttribute('aria-current', 'true'); else dot.removeAttribute('aria-current');
            });
            back.disabled = current === 0;
            next.disabled = current === slides.length - 1;
        }
        const go = (index) => slides[index] && track.scrollBy({ left: offset(slides[index]), behavior: calm ? 'auto' : 'smooth' });
        dots.forEach((dot, index) => dot.addEventListener('click', () => go(index)));
        back.addEventListener('click', () => go(current - 1));
        next.addEventListener('click', () => go(current + 1));
        let waiting = false;
        track.addEventListener('scroll', () => {
            if (waiting) return;
            waiting = true;
            requestAnimationFrame(() => { waiting = false; show(); });
        }, { passive: true });
        show();
    });
}());
