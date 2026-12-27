(function () {
    'use strict';

    const { Turbo } = window;
    if (Turbo) {
        // Only forms marked data-turbo="true" keep the page, and the player.
        Turbo.config.forms.mode = 'optin';
    }
    const visit = (url) => (Turbo ? Turbo.visit(url) : window.location.assign(url));
    if ('serviceWorker' in navigator) navigator.serviceWorker.register('/sw.js').catch(() => { /* offline use is extra */ });

    // Covers hosted elsewhere can disappear; show the placeholder instead.
    const placeholder = '/static/images/cover-placeholder.svg';
    function repair(image) {
        if (!image.src.endsWith(placeholder)) image.src = placeholder;
    }
    document.addEventListener('error', (event) => {
        if (event.target.tagName === 'IMG') repair(event.target);
    }, true);

    // Search suggestions. Text is set as text, never as HTML.
    function row(book) {
        const link = document.createElement('a');
        link.href = book.url;
        link.className = 'flex gap-4 p-3 rounded hover:bg-pale-mint-grey';
        const image = document.createElement('img');
        image.src = book.image;
        image.alt = '';
        image.className = 'w-16 h-16 rounded object-contain shrink-0';
        const words = document.createElement('span');
        [[book.title, 'block font-bold text-midnight'], [book.author, 'block text-mid-grey text-caption'],
            [`${book.read_time} دقیقه`, 'block text-mid-grey text-caption']].forEach(([value, style]) => {
            const line = document.createElement('span');
            line.className = style;
            line.textContent = value;
            words.append(line);
        });
        link.append(image, words);
        return link;
    }
    async function copy(value, button) {
        const label = button.textContent;
        try {
            await navigator.clipboard.writeText(value);
            button.textContent = 'کپی شد';
        } catch (error) {
            button.textContent = 'کپی نشد';
        }
        setTimeout(() => { button.textContent = label; }, 1500);
    }

    let install = null;
    window.addEventListener('beforeinstallprompt', (event) => {
        event.preventDefault();
        install = event;
        document.querySelectorAll('[data-install]').forEach((button) => { button.hidden = false; });
    });

    function open() {
        document.querySelectorAll('img').forEach((image) => {
            if (image.complete && image.src && !image.naturalWidth) repair(image);
        });

        document.querySelectorAll('[data-search]').forEach((input) => {
            let scope = input.parentElement;
            while (scope && !scope.querySelector('[data-results]')) scope = scope.parentElement;
            const box = scope && scope.querySelector('[data-results]');
            if (!box) return;
            const target = box.firstElementChild || box;
            let timer;
            let latest = 0;
            const close = () => box.classList.add('hidden');
            async function run() {
                const query = input.value.trim();
                latest += 1;
                const mine = latest;
                if (query.length < 2) { close(); return; }
                const response = await fetch('/api/search?q=' + encodeURIComponent(query)).catch(() => null);
                if (!response || !response.ok || mine !== latest) return;
                const books = await response.json();
                if (mine !== latest) return;
                const all = document.createElement('a');
                all.href = '/dashboard/search?q=' + encodeURIComponent(query);
                all.className = 'block pt-4 text-blue text-sm';
                all.textContent = books.length ? 'مشاهدهٔ همهٔ نتایج' : 'چیزی پیدا نشد؛ جست‌وجوی کامل';
                target.replaceChildren(...books.map(row), all);
                box.classList.remove('hidden');
            }
            input.addEventListener('input', () => { clearTimeout(timer); timer = setTimeout(run, 300); });
            input.addEventListener('focus', run);
            input.addEventListener('blur', () => setTimeout(close, 200));
            input.addEventListener('keydown', (event) => {
                if (event.key === 'Enter' && input.value.trim()) {
                    visit('/dashboard/search?q=' + encodeURIComponent(input.value.trim()));
                }
                if (event.key === 'Escape') close();
            });
        });

        // Arrows beside the horizontal shelves.
        document.querySelectorAll('[data-test-id="slideRight"], [data-test-id="slideLeft"]').forEach((button) => {
            button.addEventListener('click', () => {
                const shelf = button.parentElement.querySelector('.overflow-x-auto');
                const way = button.dataset.testId === 'slideRight' ? 1 : -1;
                shelf.scrollBy({ left: way * shelf.clientWidth * 0.8, behavior: 'smooth' });
            });
        });

        document.querySelectorAll('[data-copy]').forEach((button) => button.addEventListener('click', () => {
            copy(button.closest('li').querySelector('[data-copy-source]').textContent, button);
        }));
        document.querySelectorAll('[data-share]').forEach((button) => button.addEventListener('click', () => {
            if (navigator.share) {
                navigator.share({ title: document.title, url: window.location.href }).catch(() => {});
            } else if (navigator.clipboard) {
                navigator.clipboard.writeText(window.location.href).then(() => window.alert('لینک کپی شد.'), () => {});
            }
        }));

        document.querySelectorAll('[data-copy-link]').forEach((button) => button.addEventListener('click', () => {
            copy(document.querySelector('[data-link]').value, button);
        }));

        // One book menu at a time; a click elsewhere closes it.
        const menus = [...document.querySelectorAll('[data-more]')];
        if (menus.length) {
            const close = (inside) => menus.forEach((menu) => { if (menu !== inside) menu.open = false; });
            document.body.addEventListener('click', (event) => close(event.target.closest('[data-more]')));
            document.body.addEventListener('keydown', (event) => { if (event.key === 'Escape') close(); });
        }

        // The clock of the day's free book. The server says how much is left.
        const clock = document.querySelector('[data-left]');
        if (clock) {
            const end = Date.now() + Number(clock.dataset.left) * 1000;
            const digits = new Intl.NumberFormat('fa', { minimumIntegerDigits: 2 });
            const timer = setInterval(() => {
                const left = Math.max(0, Math.round((end - Date.now()) / 1000));
                if (!clock.isConnected || !left) clearInterval(timer);
                if (!clock.isConnected) return;
                clock.textContent = [left / 3600, left / 60 % 60, left % 60].map((part) => digits.format(Math.floor(part))).join(':');
                if (!left) window.location.reload();
            }, 1000);
        }

        // Admin helpers.
        document.querySelectorAll('[data-confirm]').forEach((form) => form.addEventListener('submit', (event) => {
            if (!window.confirm(form.dataset.confirm)) event.preventDefault();
        }));
        const preview = document.querySelector('[data-preview]');
        if (preview) {
            preview.closest('form').querySelector('input[type="file"]').addEventListener('change', (event) => {
                if (event.target.files[0]) preview.src = URL.createObjectURL(event.target.files[0]);
            });
        }
        const authors = document.querySelector('[data-authors]');
        if (authors) {
            let timer;
            authors.addEventListener('input', () => {
                clearTimeout(timer);
                timer = setTimeout(async () => {
                    if (authors.value.trim().length < 2) return;
                    const response = await fetch('/api/search/author?q=' + encodeURIComponent(authors.value.trim()));
                    if (!response.ok) return;
                    const found = await response.json();
                    document.getElementById('author-options').replaceChildren(...found.map((author) => {
                        const option = document.createElement('option');
                        option.value = author.name;
                        option.label = author.original_name;
                        return option;
                    }));
                }, 250);
            });
        }

        document.querySelectorAll('[data-install]').forEach((button) => {
            button.hidden = !install;
            button.addEventListener('click', async () => {
                install.prompt();
                await install.userChoice;
                install = null;
                button.hidden = true;
            });
        });

        // Nothing personal stays on the device after signing out.
        document.querySelectorAll('[data-sign-out]').forEach((form) => form.addEventListener('submit', async (event) => {
            event.preventDefault();
            if (window.Player) window.Player.close();
            if (window.Offline) await window.Offline.clear().catch(() => {});
            form.submit();
        }));
        if (window.Offline) window.Offline.open();
    }

    if (Turbo) document.addEventListener('turbo:load', open);
    else open();
}());
