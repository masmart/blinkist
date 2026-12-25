// Turn each <textarea data-rich> into a right-to-left Quill editor.
document.querySelectorAll('textarea[data-rich]').forEach((field) => {
    const holder = document.createElement('div');
    holder.style.minHeight = '220px';
    field.after(holder);
    field.hidden = true;
    const editor = new Quill(holder, {
        theme: 'snow',
        modules: {
            toolbar: [
                [{ header: [2, 3, false] }], ['bold', 'italic', 'underline', 'blockquote'],
                [{ list: 'ordered' }, { list: 'bullet' }], ['link', 'clean'],
            ],
        },
    });
    editor.root.dir = 'rtl';
    editor.root.style.textAlign = 'right';
    editor.clipboard.dangerouslyPasteHTML(field.value);
    field.form.addEventListener('submit', () => {
        field.value = editor.getText().trim() ? editor.root.innerHTML : '';
    });
});
