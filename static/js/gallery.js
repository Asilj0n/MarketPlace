// Photos on the listing page.
// - Several photos: < and > buttons, the thumbnails, arrow keys and swiping on phones.
// - Clicking a photo opens it full screen; there the arrows (and arrow keys) move through the photos too.
document.querySelectorAll('[data-photo-stage]').forEach(function (stage) {
    var track = stage.querySelector('.gallery-track');
    var slides = stage.querySelectorAll('.gallery-slide');
    var photos = stage.querySelectorAll('.listing-detail-photo');
    var counter = stage.querySelector('[data-gallery-current]');
    var thumbs = stage.parentElement.querySelectorAll('[data-gallery-thumbs] .gallery-thumb');
    var current = 0;

    if (!photos.length) {
        return;
    }

    function show(index) {
        current = (index + slides.length) % slides.length;  // wraps around at both ends
        track.style.transform = 'translateX(' + (-100 * current) + '%)';
        slides.forEach(function (slide, i) { slide.setAttribute('aria-hidden', i === current ? 'false' : 'true'); });
        thumbs.forEach(function (thumb, i) { thumb.classList.toggle('is-active', i === current); });
        if (counter) {
            counter.textContent = current + 1;
        }
        showInLightbox();
    }

    // ---- Full-screen view ----
    var lightbox = stage.parentElement.querySelector('[data-lightbox]');
    var bigImg = lightbox && lightbox.querySelector('[data-lightbox-img]');
    var bigCounter = lightbox && lightbox.querySelector('[data-lightbox-current]');

    function showInLightbox() {
        if (!bigImg) {
            return;
        }
        bigImg.src = photos[current].getAttribute('src');
        if (bigCounter) {
            bigCounter.textContent = current + 1;
        }
    }

    if (lightbox && typeof lightbox.showModal === 'function') {
        photos.forEach(function (photo) {
            photo.addEventListener('click', function () {
                showInLightbox();
                lightbox.showModal();
            });
        });
        lightbox.querySelector('[data-lightbox-close]').addEventListener('click', function () { lightbox.close(); });
        // A click on the dark area around the photo closes it.
        lightbox.addEventListener('click', function (event) {
            if (event.target === lightbox) {
                lightbox.close();
            }
        });
        var prev = lightbox.querySelector('[data-lightbox-prev]');
        var next = lightbox.querySelector('[data-lightbox-next]');
        if (prev && next) {
            prev.addEventListener('click', function () { show(current - 1); });
            next.addEventListener('click', function () { show(current + 1); });
            lightbox.addEventListener('keydown', function (event) {
                if (event.key === 'ArrowLeft') { show(current - 1); event.preventDefault(); }
                if (event.key === 'ArrowRight') { show(current + 1); event.preventDefault(); }
            });
        }
    }

    // ---- Several photos: arrows, thumbnails, keys, swipe ----
    if (!stage.hasAttribute('data-gallery')) {
        return;
    }
    stage.querySelector('[data-gallery-prev]').addEventListener('click', function () { show(current - 1); });
    stage.querySelector('[data-gallery-next]').addEventListener('click', function () { show(current + 1); });
    thumbs.forEach(function (thumb) {
        thumb.addEventListener('click', function () { show(Number(thumb.dataset.index)); });
    });
    stage.addEventListener('keydown', function (event) {
        if (event.key === 'ArrowLeft') { show(current - 1); event.preventDefault(); }
        if (event.key === 'ArrowRight') { show(current + 1); event.preventDefault(); }
    });

    var startX = null;
    stage.addEventListener('touchstart', function (event) { startX = event.touches[0].clientX; }, { passive: true });
    stage.addEventListener('touchend', function (event) {
        if (startX === null) {
            return;
        }
        var distance = event.changedTouches[0].clientX - startX;
        if (Math.abs(distance) > 40) {
            show(current + (distance < 0 ? 1 : -1));
        }
        startX = null;
    });
});
