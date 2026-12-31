// The header of every page: categories menu, log-in window and the members' side bar.
(function () {
    'use strict';

    const wide = window.matchMedia('(min-width: 768px)');

    function setMenu(menu) {
        const button = menu.querySelector('[data-menu-button]');
        const panel = menu.querySelector('[data-menu-panel]');
        const groups = [...menu.querySelectorAll('[data-menu-group]')];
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
        // On the body, which goes away with the page when Turbo moves on.
        document.body.addEventListener('click', (event) => { if (!menu.contains(event.target)) toggle(false); });
        menu.addEventListener('focusout', (event) => { if (event.relatedTarget && !menu.contains(event.relatedTarget)) toggle(false); });
        menu.addEventListener('keydown', (event) => {
            if (event.key !== 'Escape' || panel.hidden) return;
            toggle(false);
            button.focus();
        });
    }

    function setDoor(door) {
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
        document.querySelectorAll('[data-door]').forEach((link) => link.addEventListener('click', (event) => {
            if (event.ctrlKey || event.metaKey || event.shiftKey) return;
            event.preventDefault();
            door.showModal();
            (secret.hidden ? email : password).focus();
        }));
        next.addEventListener('click', proceed);
        email.addEventListener('keydown', (event) => {
            if (event.key !== 'Enter' || !secret.hidden) return;
            event.preventDefault();
            proceed();
        });
        door.querySelector('[data-door-close]').addEventListener('click', () => door.close());
        closeOutside(door);
    }

    // The dialog's own box has padding, so a click on the dim area is outside its rectangle.
    function closeOutside(dialog) {
        dialog.addEventListener('pointerdown', (event) => {
            const box = dialog.getBoundingClientRect();
            if (event.target === dialog && (event.clientX < box.left || event.clientX > box.right || event.clientY < box.top || event.clientY > box.bottom)) dialog.close();
        });
    }

    function setDialog(button) {
        button.addEventListener('click', () => document.getElementById(button.dataset.dialog).showModal());
    }

    function setOffer(offer) {
        offer.querySelectorAll('[data-offer-close]').forEach((button) => button.addEventListener('click', () => offer.close()));
        closeOutside(offer);
        offer.showModal();
    }

    function setDrawer(drawer) {
        const button = document.querySelector('[data-drawer-open]');
        const shade = document.querySelector('.shell-shade');
        const toggle = (isOpen) => {
            drawer.classList.toggle('is-open', isOpen);
            shade.hidden = !isOpen;
            button.setAttribute('aria-expanded', isOpen);
            (isOpen ? drawer.querySelector('[data-drawer-close]') : button).focus();
        };
        button.addEventListener('click', () => toggle(true));
        document.querySelectorAll('[data-drawer-close]').forEach((item) => item.addEventListener('click', () => toggle(false)));
        drawer.addEventListener('keydown', (event) => { if (event.key === 'Escape' && !shade.hidden) toggle(false); });
    }

    function open() {
        const menu = document.querySelector('[data-menu]');
        const door = document.querySelector('[data-door-dialog]');
        const drawer = document.querySelector('[data-drawer]');
        document.querySelectorAll('[data-dialog]').forEach(setDialog);
        document.querySelectorAll('[data-dialog-close]').forEach((button) => {
            const dialog = button.closest('dialog');
            button.addEventListener('click', () => dialog.close());
            closeOutside(dialog);
        });
        if (menu) setMenu(menu);
        if (door && door.showModal) setDoor(door);
        const offer = document.querySelector('[data-offer]');
        if (offer && offer.showModal && !offer.open) setOffer(offer);
        if (drawer) setDrawer(drawer);
    }

    if (window.Turbo) document.addEventListener('turbo:load', open);
    else open();
}());
