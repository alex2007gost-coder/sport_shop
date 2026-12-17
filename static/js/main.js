document.querySelectorAll('[data-qty]').forEach(function (box) {
    var input = box.querySelector('input');

    function getMax() {
        var form = box.closest('form');
        var checked = form ? form.querySelector('input[type="radio"]:checked') : null;
        if (checked && checked.dataset.stock) {
            return parseInt(checked.dataset.stock, 10);
        }
        if (box.dataset.max) {
            return parseInt(box.dataset.max, 10);
        }
        return parseInt(input.max || '99', 10);
    }

    function setValue(value) {
        var min = parseInt(input.min || '1', 10);
        var max = Math.max(getMax(), min);
        input.value = Math.min(Math.max(value, min), max);
    }

    box.querySelectorAll('[data-step]').forEach(function (button) {
        button.addEventListener('click', function () {
            setValue((parseInt(input.value, 10) || 1) + parseInt(button.dataset.step, 10));
        });
    });

    var form = box.closest('form');
    if (form) {
        form.querySelectorAll('input[type="radio"]').forEach(function (radio) {
            radio.addEventListener('change', function () {
                setValue(parseInt(input.value, 10) || 1);
            });
        });
    }
});

// Фильтры каталога: на телефоне свёрнуты, если ни один фильтр не применён; на компьютере всегда открыты
(function () {
    var filters = document.querySelector('details.filters');
    if (!filters) {
        return;
    }
    var mobile = window.matchMedia('(max-width: 1000px)');

    function sync() {
        filters.open = !mobile.matches || filters.hasAttribute('data-active');
    }

    sync();
    mobile.addEventListener('change', sync);
    filters.querySelector('summary').addEventListener('click', function (event) {
        if (!mobile.matches) {
            event.preventDefault();
        }
    });
})();
