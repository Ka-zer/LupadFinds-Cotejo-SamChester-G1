// Mobile sidebar toggle
(function () {
  var btn = document.getElementById("menu-btn");
  var sidebar = document.getElementById("sidebar");
  if (!btn || !sidebar) return;
  btn.addEventListener("click", function () {
    sidebar.classList.toggle("open");
  });
  document.addEventListener("click", function (e) {
    if (!sidebar.classList.contains("open")) return;
    if (!sidebar.contains(e.target) && e.target !== btn) {
      sidebar.classList.remove("open");
    }
  });
})();