document.addEventListener("DOMContentLoaded", function () {
  var form = document.getElementById("contact-form");
  var success = document.getElementById("form-success");

  var fields = {
    name: {
      input: document.getElementById("name"),
      error: document.getElementById("name-error"),
      validate: function (value) {
        if (value.trim().length === 0) return "Name is required.";
        if (value.trim().length < 2) return "Name must be at least 2 characters.";
        return "";
      },
    },
    email: {
      input: document.getElementById("email"),
      error: document.getElementById("email-error"),
      validate: function (value) {
        if (value.trim().length === 0) return "Email is required.";
        var pattern = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;
        if (!pattern.test(value.trim())) return "Enter a valid email address.";
        return "";
      },
    },
    message: {
      input: document.getElementById("message"),
      error: document.getElementById("message-error"),
      validate: function (value) {
        if (value.trim().length === 0) return "Message is required.";
        if (value.trim().length < 10) return "Message must be at least 10 characters.";
        return "";
      },
    },
  };

  function showError(key, msg) {
    var field = fields[key];
    field.error.textContent = msg;
    field.input.closest(".field").classList.toggle("invalid", !!msg);
  }

  function validateField(key) {
    var field = fields[key];
    var msg = field.validate(field.input.value);
    showError(key, msg);
    return msg === "";
  }

  Object.keys(fields).forEach(function (key) {
    fields[key].input.addEventListener("input", function () {
      validateField(key);
    });
  });

  form.addEventListener("submit", function (e) {
    e.preventDefault();
    success.classList.remove("visible");

    var isValid = true;
    Object.keys(fields).forEach(function (key) {
      if (!validateField(key)) isValid = false;
    });

    if (isValid) {
      success.classList.add("visible");
      form.reset();
      Object.keys(fields).forEach(function (key) {
        showError(key, "");
      });
    }
  });
});
