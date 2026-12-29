// Puts the latest totals into the page. The numbers built into the HTML stay if this fails.
(function () {
  var all = function (attr) { return [].slice.call(document.querySelectorAll("[" + attr + "]")); };
  if (!all("data-total").length) return;
  var lang = document.documentElement.lang || "en";
  fetch("/blog/dashboard/totals.json").then(function (r) { if (!r.ok) throw r.status; return r.json(); }).then(function (t) {
    var get = function (el, attr) {
      return el.getAttribute(attr).split(".").reduce(function (o, k) { return o && o[k]; }, t);
    };
    all("data-total").forEach(function (el) {
      var n = get(el, "data-total");
      if (typeof n === "number") el.textContent = n.toLocaleString(lang);
    });
    all("data-total-grow").forEach(function (el) {
      var n = get(el, "data-total-grow");
      el.style.flexGrow = n;
      el.title = el.title.replace(/\d+$/, n);
    });
    var max = Math.max.apply(null, Object.keys(t.platforms).map(function (k) { return t.platforms[k]; }).concat(1));
    all("data-total-width").forEach(function (el) {
      var n = get(el, "data-total-width");
      el.style.width = (80 * n) / max + "%";
      el.closest("tr").hidden = !n;
    });
    all("data-total-time").forEach(function (el) {
      el.dateTime = t.updated;
      el.textContent = new Date(t.updated).toLocaleString(lang, { day: "numeric", month: "long", year: "numeric", hour: "2-digit", minute: "2-digit", hour12: false, timeZone: "UTC" }) + " UTC";
    });
  }).catch(function () {});
})();
