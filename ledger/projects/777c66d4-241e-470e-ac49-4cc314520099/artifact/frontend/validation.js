document.addEventListener('DOMContentLoaded', function () {
  var form = document.getElementById('contact-form');
  if (!form) return;
  var successEl = document.getElementById('form-success');

  var fields = {
    name: {
      el: document.getElementById('name'),
      error: document.getElementById('name-error'),
      validate: function (value) {
        if (!value.trim()) return 'Please enter your name.';
        if (value.trim().length < 2) return 'Name must be at least 2 characters.';
        return '';
      }
    },
    email: {
      el: document.getElementById('email'),
      error: document.getElementById('email-error'),
      validate: function (value) {
        if (!value.trim()) return 'Please enter your email.';
        var pattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        if (!pattern.test(value.trim())) return 'Please enter a valid email address.';
        return '';
      }
    },
    message: {
      el: document.getElementById('message'),
      error: document.getElementById('message-error'),
      validate: function (value) {
        if (!value.trim()) return 'Please enter a message.';
        if (value.trim().length < 10) return 'Message must be at least 10 characters.';
        return '';
      }
    }
  };

  function showError(field, message) {
    field.error.textContent = message;
    field.el.closest('.form-group').classList.toggle('invalid', !!message);
  }

  Object.keys(fields).forEach(function (key) {
    var field = fields[key];
    field.el.addEventListener('input', function () {
      showError(field, field.validate(field.el.value));
    });
    field.el.addEventListener('blur', function () {
      showError(field, field.validate(field.el.value));
    });
  });

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    event.stopPropagation();
    if (successEl) successEl.textContent = '';

    var isValid = true;
    Object.keys(fields).forEach(function (key) {
      var field = fields[key];
      var message = field.validate(field.el.value);
      showError(field, message);
      if (message) isValid = false;
    });

    if (isValid) {
      if (successEl) successEl.textContent = 'Thanks! Your message has been sent.';
      form.reset();
      Object.keys(fields).forEach(function (key) {
        showError(fields[key], '');
      });
    }

    return false;
  });
});
