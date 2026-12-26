// The categories menu and the log-in window of the public pages.
(function () {
    'use strict';

    const menu = document.querySelector('[data-menu]');
    if (menu) {
        const button = menu.querySelector('[data-menu-button]');
        const panel = menu.querySelector('[data-menu-panel]');
        const groups = [...menu.querySelectorAll('[data-menu-group]')];
        const wide = window.matchMedia('(min-width: 768px)');
        const pick = (chosen) => groups.forEach((group) => {
            group.setAttribute('aria-expanded', group === chosen);
            group.nextElementSibling.hidden = group !== chosen;
        });
        const toggle = (isOpen) => {
            menu.style.setProperty('--menu-top', `${button.getBoundingClientRect().bottom + 8}px`);
            button.setAttribute('aria-expanded', isOpen);
            panel.hidden = !isOpen;
            if (!isOpen) pick(null);
        };
        button.addEventListener('click', () => toggle(panel.hidden));
        groups.forEach((group) => {
            group.addEventListener('pointerenter', (event) => { if (event.pointerType === 'mouse' && wide.matches) pick(group); });
            group.addEventListener('click', (event) => {
                // With a mouse the group is open already; a click must not close it.
                const isOpen = group.getAttribute('aria-expanded') === 'true';
                const byMouse = event.pointerType === 'mouse' && wide.matches;
                pick(isOpen && !byMouse ? null : group);
            });
        });
        document.addEventListener('click', (event) => { if (!menu.contains(event.target)) toggle(false); });
        menu.addEventListener('focusout', (event) => { if (event.relatedTarget && !menu.contains(event.relatedTarget)) toggle(false); });
        menu.addEventListener('keydown', (event) => {
            if (event.key !== 'Escape' || panel.hidden) return;
            toggle(false);
            button.focus();
        });
    }

    const door = document.querySelector('[data-door-dialog]');
    if (!door || !door.showModal) return;
    const email = door.querySelector('[name=email]');
    const secret = door.querySelector('[data-door-password]');
    const password = secret.querySelector('input');
    const next = door.querySelector('[data-door-next]');
    function proceed() {
        if (!email.reportValidity()) return;
        next.hidden = true;
        secret.hidden = false;
        password.required = true;
        password.focus();
    }
    document.addEventListener('click', (event) => {
        const link = event.target.closest('[data-door]');
        if (!link || event.ctrlKey || event.metaKey || event.shiftKey) return;
        event.preventDefault();
        door.showModal();
        (secret.hidden ? email : password).focus();
    });
    next.addEventListener('click', proceed);
    email.addEventListener('keydown', (event) => {
        if (event.key !== 'Enter' || !secret.hidden) return;
        event.preventDefault();
        proceed();
    });
    door.querySelector('[data-door-close]').addEventListener('click', () => door.close());
    // The dialog's own box has padding, so a click on the dim area is outside its rectangle.
    door.addEventListener('pointerdown', (event) => {
        const box = door.getBoundingClientRect();
        if (event.target === door && (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom)) door.close();
    });
}());
