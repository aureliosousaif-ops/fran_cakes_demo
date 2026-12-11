/** Confirmações da área do cliente (sem handlers inline, compatível com CSP). */
(function () {
  "use strict";

  document.querySelectorAll("form[data-confirm]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var message = form.getAttribute("data-confirm") || "Confirmar esta ação?";
      if (!window.confirm(message)) event.preventDefault();
    });
  });

  // Feedback imediato ao alternar favoritos via AJAX.
  document.querySelectorAll('form[action*="favoritos"]').forEach(function (form) {
    form.addEventListener("submit", function (event) {
      var button = form.querySelector('button[type="submit"]');
      if (!button) return;
      event.preventDefault();
      fetch(form.action, {
        method: "POST",
        credentials: "same-origin",
        headers: {
          "X-Requested-With": "XMLHttpRequest",
          "X-CSRFToken": (document.cookie.match(/csrftoken=([^;]+)/) || [])[1] || "",
        },
        body: new FormData(form),
      })
        .then(function (response) { return response.json(); })
        .then(function (data) {
          button.textContent = data.favorite ? "♥ Nos favoritos" : "♡ Adicionar aos favoritos";
          button.setAttribute("aria-pressed", data.favorite ? "true" : "false");
          var toast = document.querySelector("[data-toast]");
          if (toast) {
            toast.textContent = data.favorite ? "Adicionado aos favoritos." : "Removido dos favoritos.";
            toast.classList.add("is-visible");
            window.setTimeout(function () { toast.classList.remove("is-visible"); }, 2600);
          }
        })
        .catch(function () { form.submit(); });
    });
  });
})();
