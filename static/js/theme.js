(function () {
  // Runs synchronously, before the stylesheet/body render, so the correct
  // theme is set on <html> before first paint - avoiding a flash of the
  // wrong theme. Must stay a plain blocking <script> (no defer/async).
  try {
    var stored = localStorage.getItem("theme");
    var theme =
      stored === "light" || stored === "dark"
        ? stored
        : window.matchMedia && window.matchMedia("(prefers-color-scheme: dark)").matches
        ? "dark"
        : "light";
    document.documentElement.setAttribute("data-theme", theme);
  } catch (e) {
    // localStorage can throw (private browsing, blocked storage) - fall
    // back to light rather than leaving data-theme unset.
    document.documentElement.setAttribute("data-theme", "light");
  }
})();

document.addEventListener("DOMContentLoaded", function () {
  // There can be more than one toggle button on the page at once (the
  // desktop nav's and the mobile menu's) - all of them must stay in sync.
  var toggles = document.querySelectorAll("[data-theme-toggle]");
  if (!toggles.length) {
    return;
  }

  function syncToggleState() {
    var isDark = document.documentElement.getAttribute("data-theme") === "dark";
    toggles.forEach(function (toggle) {
      // aria-pressed reflects "dark mode is currently on", so a screen
      // reader announces the toggle's actual state, not just its label.
      toggle.setAttribute("aria-pressed", isDark ? "true" : "false");
      toggle.setAttribute(
        "aria-label",
        isDark ? "Switch to light theme" : "Switch to dark theme"
      );
    });
  }

  function toggleTheme() {
    var isDark = document.documentElement.getAttribute("data-theme") === "dark";
    var next = isDark ? "light" : "dark";
    document.documentElement.setAttribute("data-theme", next);
    try {
      localStorage.setItem("theme", next);
    } catch (e) {
      // Ignore - theme still applies for this page view, just won't persist.
    }
    syncToggleState();
  }

  toggles.forEach(function (toggle) {
    toggle.addEventListener("click", toggleTheme);
  });

  syncToggleState();
});
