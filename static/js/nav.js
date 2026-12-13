document.addEventListener("DOMContentLoaded", function () {
  var toggle = document.getElementById("mobile-menu-toggle");
  var menu = document.getElementById("mobile-menu");
  if (!toggle || !menu) {
    return;
  }

  function closeMenu() {
    menu.hidden = true;
    toggle.setAttribute("aria-expanded", "false");
  }

  function openMenu() {
    menu.hidden = false;
    toggle.setAttribute("aria-expanded", "true");
    // Move focus into the menu on open, same as any standard disclosure
    // menu - otherwise a keyboard user's focus stays on the button while
    // visually the menu has opened below it, with no indication where
    // focus will land on the next Tab press. No focus trap is added: Tab
    // moves through the menu's own items, then naturally continues to
    // whatever follows the header in the page - this is not a modal
    // dialog, so trapping focus inside it would be incorrect.
    var firstFocusable = menu.querySelector("a, button");
    if (firstFocusable) {
      firstFocusable.focus();
    }
  }

  function isOpen() {
    return !menu.hidden;
  }

  toggle.addEventListener("click", function () {
    if (isOpen()) {
      closeMenu();
    } else {
      openMenu();
    }
  });

  // Close after a navigation link or the log-out button is activated
  // (mouse, touch, or keyboard Enter all fire a click event) - a direct
  // page navigation will discard this state anyway, but this also covers
  // same-page anchors and keeps the menu from reopening stale on
  // back/forward cache restores. The theme toggle is deliberately excluded
  // - switching theme isn't "selecting a navigation link", so the menu
  // should stay open for it.
  menu.querySelectorAll("a, button:not([data-theme-toggle])").forEach(function (el) {
    el.addEventListener("click", function () {
      if (el !== toggle) {
        closeMenu();
      }
    });
  });

  document.addEventListener("keydown", function (event) {
    if (event.key === "Escape" && isOpen()) {
      closeMenu();
      toggle.focus();
    }
  });

  // Click outside the menu/toggle closes it - without this, a mouse user
  // who clicks elsewhere on the page would otherwise have to find and
  // re-click the toggle button to dismiss it.
  document.addEventListener("click", function (event) {
    if (!isOpen()) {
      return;
    }
    if (menu.contains(event.target) || toggle.contains(event.target)) {
      return;
    }
    closeMenu();
  });

  // If the viewport is resized up to desktop width while the menu happens
  // to be open, close it so it can't be left open-but-irrelevant behind
  // the now-visible desktop nav.
  window.addEventListener("resize", function () {
    if (window.innerWidth >= 768 && isOpen()) {
      closeMenu();
    }
  });
});
