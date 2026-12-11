/** Reordenação das fotografias da galeria no painel (drag & drop + teclado). */
(function () {
  "use strict";

  var container = document.querySelector("[data-sortable-container]");
  if (!container) return;

  function cookie(name) {
    var parts = document.cookie ? document.cookie.split("; ") : [];
    for (var i = 0; i < parts.length; i += 1) {
      if (parts[i].indexOf(name + "=") === 0) return decodeURIComponent(parts[i].slice(name.length + 1));
    }
    return "";
  }

  function saveOrder() {
    var ids = Array.prototype.slice.call(container.querySelectorAll("[data-sortable]"))
      .map(function (item) { return Number(item.getAttribute("data-id")); });
    fetch(container.getAttribute("data-reorder-url"), {
      method: "POST",
      credentials: "same-origin",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": cookie("csrftoken"),
        "X-Requested-With": "XMLHttpRequest",
      },
      body: JSON.stringify({ ids: ids }),
    }).then(function (response) {
      if (!response.ok) throw new Error("falha ao salvar");
      window.location.reload();
    }).catch(function () {
      window.location.reload();
    });
  }

  var dragged = null;
  container.addEventListener("dragstart", function (event) {
    dragged = event.target.closest("[data-sortable]");
    if (dragged) dragged.style.opacity = ".45";
  });
  container.addEventListener("dragend", function () {
    if (dragged) dragged.style.opacity = "";
    dragged = null;
  });
  container.addEventListener("dragover", function (event) {
    event.preventDefault();
    var target = event.target.closest("[data-sortable]");
    if (!dragged || !target || target === dragged) return;
    var rect = target.getBoundingClientRect();
    var after = event.clientX > rect.left + rect.width / 2;
    container.insertBefore(dragged, after ? target.nextSibling : target);
  });
  container.addEventListener("drop", function (event) {
    event.preventDefault();
    if (dragged) saveOrder();
  });

  // Alternativa por teclado: Alt + setas move o cartão focado.
  container.addEventListener("keydown", function (event) {
    if (!event.altKey || (event.key !== "ArrowLeft" && event.key !== "ArrowRight")) return;
    var card = event.target.closest("[data-sortable]");
    if (!card) return;
    event.preventDefault();
    if (event.key === "ArrowLeft" && card.previousElementSibling) {
      container.insertBefore(card, card.previousElementSibling);
    } else if (event.key === "ArrowRight" && card.nextElementSibling) {
      container.insertBefore(card.nextElementSibling, card);
    }
    saveOrder();
  });
})();
