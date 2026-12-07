// Profile page: open the edit form in place, preview the new photo, switch chart currency.
(function () {
    var editBtn = document.querySelector('[data-pf-edit]');
    var view = document.querySelector('[data-pf-view]');
    var form = document.querySelector('[data-pf-form]');
    var cancel = document.querySelector('[data-pf-cancel]');

    function setEditing(on) {
        form.classList.toggle('d-none', !on);
        view.classList.toggle('d-none', on);
        editBtn.classList.toggle('d-none', on);
        if (on) {
            var first = form.querySelector('select, input:not([type=file]):not([type=hidden])');
            if (first) first.focus();
        }
    }

    if (editBtn && form) {
        editBtn.addEventListener('click', function () { setEditing(true); });
        cancel.addEventListener('click', function (event) {
            event.preventDefault();
            form.reset();
            showPhoto(originalSrc);
            setEditing(false);
        });
    }

    // Photo preview
    var picker = document.querySelector('[data-pf-photo]');
    var input = picker && picker.querySelector('input[type=file]');
    var img = picker && picker.querySelector('img');
    var initial = picker && picker.querySelector('.avatar-initial');
    var remove = picker && picker.querySelector('input[name=remove_photo]');
    var originalSrc = img ? img.getAttribute('src') : '';

    function showPhoto(src) {
        if (!img) return;
        img.hidden = !src;
        initial.hidden = !!src;
        if (src) img.src = src;
    }

    if (input) {
        input.addEventListener('change', function () {
            var file = input.files && input.files[0];
            if (file && file.type.indexOf('image/') === 0) {
                showPhoto(URL.createObjectURL(file));
                if (remove) remove.checked = false;
            } else {
                showPhoto(originalSrc);
            }
        });
    }
    if (remove) {
        remove.addEventListener('change', function () {
            if (remove.checked) {
                input.value = '';
                showPhoto('');
            } else {
                showPhoto(originalSrc);
            }
        });
    }

    // Chart currency buttons (only when the user has traded in more than one currency)
    document.querySelectorAll('[data-pf-currency]').forEach(function (button) {
        button.addEventListener('click', function () {
            document.querySelectorAll('[data-pf-currency]').forEach(function (b) { b.classList.toggle('active', b === button); });
            document.querySelectorAll('[data-pf-chart]').forEach(function (chart) {
                chart.hidden = chart.dataset.pfChart !== button.dataset.pfCurrency;
            });
        });
    });
})();
