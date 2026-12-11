/** Gráfico de faturamento do dashboard (Chart.js local, sem CDN). */
(function () {
  "use strict";

  var canvas = document.getElementById("salesChart");
  if (!canvas || !canvas.dataset.labels || !window.Chart) return;

  var labels = JSON.parse(canvas.dataset.labels);
  var values = JSON.parse(canvas.dataset.values);

  var style = getComputedStyle(document.documentElement);
  var rose = style.getPropertyValue("--brand-rose").trim() || "200 128 144";
  var cocoa = style.getPropertyValue("--brand-cocoa").trim() || "96 64 56";
  var line = style.getPropertyValue("--brand-line").trim() || "232 214 208";

  new window.Chart(canvas, {
    type: "line",
    data: {
      labels: labels,
      datasets: [{
        label: "Faturamento (R$)",
        data: values,
        borderColor: `rgb(${rose})`,
        backgroundColor: `rgb(${rose} / 0.12)`,
        borderWidth: 2.5,
        pointBackgroundColor: `rgb(${rose})`,
        pointRadius: 2.5,
        tension: 0.35,
        fill: true,
      }],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      interaction: { intersect: false, mode: "index" },
      plugins: {
        legend: { display: false },
        tooltip: {
          callbacks: {
            label: function (context) {
              return " R$ " + Number(context.parsed.y).toFixed(2).replace(".", ",");
            },
          },
        },
      },
      scales: {
        x: {
          grid: { color: `rgb(${line} / 0.5)`, drawBorder: false },
          ticks: { color: `rgb(${cocoa} / 0.7)`, maxTicksLimit: 10 },
        },
        y: {
          beginAtZero: true,
          grid: { color: `rgb(${line} / 0.5)`, drawBorder: false },
          ticks: {
            color: `rgb(${cocoa} / 0.7)`,
            callback: function (value) { return "R$ " + value; },
          },
        },
      },
    },
  });
})();
