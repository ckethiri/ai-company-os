document.addEventListener('DOMContentLoaded', function () {
  var form = document.getElementById('contact-form');
  var successMessage = document.getElementById('form-success');

  var fields = [
    {
      input: document.getElementById('name'),
      error: document.getElementById('name-error'),
      messages: {
        valueMissing: 'Please enter your name.',
        tooShort: 'Name must be at least 2 characters.'
      }
    },
    {
      input: document.getElementById('email'),
      error: document.getElementById('email-error'),
      messages: {
        valueMissing: 'Please enter your email address.',
        typeMismatch: 'Please enter a valid email address.'
      }
    },
    {
      input: document.getElementById('phone'),
      error: document.getElementById('phone-error'),
      messages: {
        patternMismatch: 'Please enter a valid phone number.'
      }
    },
    {
      input: document.getElementById('message'),
      error: document.getElementById('message-error'),
      messages: {
        valueMissing: 'Please enter a message.',
        tooShort: 'Message must be at least 10 characters.',
        tooLong: 'Message must be under 500 characters.'
      }
    }
  ];

  function getErrorMessage(field) {
    var validity = field.input.validity;
    if (validity.valid) {
      return '';
    }
    for (var key in field.messages) {
      if (validity[key]) {
        return field.messages[key];
      }
    }
    return 'This field is invalid.';
  }

  function validateField(field) {
    var message = getErrorMessage(field);
    field.error.textContent = message;
    field.input.classList.toggle('invalid', !!message);
    return message === '';
  }

  fields.forEach(function (field) {
    field.input.addEventListener('input', function () {
      validateField(field);
    });
    field.input.addEventListener('blur', function () {
      validateField(field);
    });
  });

  form.addEventListener('submit', function (event) {
    event.preventDefault();
    successMessage.textContent = '';

    var isFormValid = true;
    fields.forEach(function (field) {
      if (!validateField(field)) {
        isFormValid = false;
      }
    });

    if (!isFormValid) {
      var firstInvalid = fields.find(function (field) {
        return field.input.classList.contains('invalid');
      });
      if (firstInvalid) {
        firstInvalid.input.focus();
      }
      return;
    }

    successMessage.textContent = 'Thanks for reaching out! We\'ll get back to you soon.';
    form.reset();
    fields.forEach(function (field) {
      field.input.classList.remove('invalid');
      field.error.textContent = '';
    });
  });
});
