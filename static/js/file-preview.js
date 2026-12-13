document.addEventListener("DOMContentLoaded", function () {
  var inputs = document.querySelectorAll("[data-filename-preview]");
  if (!inputs.length) {
    return;
  }

  inputs.forEach(function (input) {
    var target = document.getElementById(input.getAttribute("data-filename-preview"));
    if (!target) {
      return;
    }
    input.addEventListener("change", function () {
      var file = input.files && input.files[0];
      target.textContent = file ? "Selected: " + file.name : "";
    });
  });
});
