document.addEventListener("DOMContentLoaded", function () {
  var toggles = document.querySelectorAll("[data-password-toggle]");
  if (!toggles.length) {
    return;
  }

  toggles.forEach(function (toggle) {
    var wrapper = toggle.closest(".password-field-wrapper");
    var input = wrapper ? wrapper.querySelector("input") : null;
    if (!input) {
      return;
    }

    toggle.addEventListener("click", function () {
      var showing = input.type === "text";
      // Only ever switch between "password" and "text" - never anything
      // else about the input (name/id/value/required/autocomplete are
      // all left untouched, so form submission is unaffected either way.
      input.type = showing ? "password" : "text";
      wrapper.setAttribute("data-password-visible", showing ? "false" : "true");
      toggle.setAttribute("aria-pressed", showing ? "false" : "true");
      toggle.setAttribute("aria-label", showing ? "Show password" : "Hide password");
    });
  });
});
