(function () {
  var flts = document.querySelectorAll("details.flt");
  flts.forEach(function (d) {
    d.addEventListener("toggle", function () {
      if (d.open) flts.forEach(function (o) { if (o !== d) o.open = false; });
    });
  });
  document.addEventListener("click", function (e) {
    flts.forEach(function (d) { if (d.open && !d.contains(e.target)) d.open = false; });
  });
  document.addEventListener("keydown", function (e) {
    if (e.key === "Escape") flts.forEach(function (d) { d.open = false; });
  });
})();