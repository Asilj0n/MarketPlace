// Shows the chosen photo before the form is submitted.
// Works on any element with data-photo-preview that contains a file input and an <img>.
document.querySelectorAll('[data-photo-preview]').forEach(function (picker) {
    var input = picker.querySelector('input[type="file"]');
    var img = picker.querySelector('.photo-preview img');
    var empty = picker.querySelector('.photo-preview-empty');
    if (!input || !img) {
        return;
    }
    var originalSrc = img.getAttribute('src');
    var objectUrl = null;

    function show(src) {
        img.hidden = !src;
        if (empty) {
            empty.hidden = !!src;
        }
        if (src) {
            img.src = src;
        }
    }

    input.addEventListener('change', function () {
        if (objectUrl) {
            URL.revokeObjectURL(objectUrl);
            objectUrl = null;
        }
        var file = input.files && input.files[0];
        if (file && file.type.indexOf('image/') === 0) {
            objectUrl = URL.createObjectURL(file);
            show(objectUrl);
        } else {
            // Nothing chosen (or not an image): go back to the current photo, if any.
            show(originalSrc);
        }
    });

    // Ticking Django's "Clear" checkbox on the edit form hides the current photo.
    var clear = picker.querySelector('input[type="checkbox"]');
    if (clear) {
        clear.addEventListener('change', function () {
            if (!input.files.length) {
                show(clear.checked ? '' : originalSrc);
            }
        });
    }
});
