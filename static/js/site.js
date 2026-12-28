(function () {
  var root = document.documentElement;

  // версия для слабовидящих
  var a11y = document.getElementById("a11y-toggle");
  if (a11y) {
    a11y.setAttribute("aria-pressed", root.classList.contains("a11y"));
    a11y.addEventListener("click", function () {
      var on = root.classList.toggle("a11y");
      a11y.setAttribute("aria-pressed", on);
      try { localStorage.setItem("a11y", on ? "1" : "0"); } catch (e) {}
    });
  }

  // бургер-меню
  var burger = document.getElementById("menu-toggle");
  var nav = document.getElementById("main-nav");
  if (burger && nav) {
    var setMenu = function (open) {
      nav.classList.toggle("open", open);
      burger.setAttribute("aria-expanded", open);
    };
    burger.addEventListener("click", function () {
      setMenu(!nav.classList.contains("open"));
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape") setMenu(false);
    });
  }
})();