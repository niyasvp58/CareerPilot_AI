document.addEventListener("DOMContentLoaded", function () {
  var forms = document.querySelectorAll("[data-pending-submit]");
  if (!forms.length) {
    return;
  }

  forms.forEach(function (form) {
    form.addEventListener("submit", function () {
      var button = form.querySelector("button[type='submit']");
      if (!button || button.disabled) {
        return;
      }
      var pendingLabel = button.getAttribute("data-pending-label");
      if (pendingLabel) {
        button.textContent = pendingLabel;
      }
      // Disabled only after the browser has queued the submit - disabling
      // a submit button does not stop the in-flight form submission that
      // triggered this handler, only further clicks (no double-submits).
      button.disabled = true;
      button.setAttribute("aria-busy", "true");
    });
  });
});
