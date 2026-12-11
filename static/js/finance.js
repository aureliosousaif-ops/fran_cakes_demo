/** Gráfico de fluxo de caixa — Chart.js local. */
(function () {
  "use strict";

  var canvas = document.getElementById("cashFlowChart");
  if (!canvas || !window.Chart) return;

  var labels = JSON.parse(canvas.dataset.labels);
  var income = JSON.parse(canvas.dataset.income);
  var expenses = JSON.parse(canvas.dataset.expenses);

  var style = getComputedStyle(document.documentElement);
  var rose = style.getPropertyValue("--brand-rose").trim() || "200 128 144";
  var cocoa = style.getPropertyValue("--brand-cocoa").trim() || "96 64 56";
  var peach = style.getPropertyValue("--brand-peach").trim() || "232 182 167";

  new window.Chart(canvas, {
    type: "bar",
    data: {
      labels: labels,
      datasets: [
        { label: "Entradas", data: income, backgroundColor: `rgb(${rose} / 0.75)`, borderRadius: 4 },
        { label: "Saídas", data: expenses, backgroundColor: `rgb(${peach} / 0.9)`, borderRadius: 4 },
      ],
    },
    options: {
      responsive: true,
      maintainAspectRatio: false,
      plugins: {
        tooltip: {
          callbacks: {
            label: function (context) {
              return " " + context.dataset.label + ": R$ " + Number(context.parsed.y).toFixed(2).replace(".", ",");
            },
          },
        },
      },
      scales: {
        x: { grid: { display: false }, ticks: { color: `rgb(${cocoa} / 0.7)`, maxTicksLimit: 10 } },
        y: {
          beginAtZero: true,
          ticks: {
            color: `rgb(${cocoa} / 0.7)`,
            callback: function (value) { return "R$ " + value; },
          },
        },
      },
    },
  });
})();
