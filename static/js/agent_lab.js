/** Laboratório do Agente IA — chat local, sem expor credenciais. */
(function () {
  "use strict";

  var chat = document.getElementById("lab-chat");
  if (!chat) return;

  var form = document.getElementById("lab-form");
  var input = document.getElementById("lab-input");
  var sendButton = document.getElementById("lab-send");
  var messages = document.getElementById("lab-messages");
  var processing = document.getElementById("lab-processing");
  var errorBox = document.getElementById("lab-error");
  var status = document.getElementById("lab-status");
  var counter = document.getElementById("lab-count");
  var clearButton = document.getElementById("lab-clear");
  var maxChars = parseInt(chat.dataset.maxChars, 10) || 1000;
  var busy = false;

  function cookie(name) {
    var parts = document.cookie.split(";");
    for (var i = 0; i < parts.length; i += 1) {
      var part = parts[i].trim();
      if (part.indexOf(name + "=") === 0) return decodeURIComponent(part.slice(name.length + 1));
    }
    return "";
  }

  function bubble(role, content, isError) {
    var div = document.createElement("div");
    div.className = "max-w-[85%] rounded-2xl px-4 py-3 text-sm " +
      (role === "user" ? "ml-auto bg-brand-cocoa text-brand-cream" : "bg-brand-blush text-brand-cocoa") +
      (isError ? " border border-brand-accent" : "");
    var label = document.createElement("p");
    label.className = "mb-1 text-[10px] uppercase tracking-wide opacity-60";
    label.textContent = role === "user" ? "Você" : "Assistente Fran";
    var body = document.createElement("p");
    body.style.whiteSpace = "pre-wrap";
    body.textContent = content;
    div.appendChild(label);
    div.appendChild(body);
    return div;
  }

  function setBusy(value) {
    busy = value;
    processing.classList.toggle("hidden", !value);
    sendButton.disabled = value;
    input.disabled = value;
    status.textContent = value ? "Consultando" : "Pronta";
  }

  function showError(text) {
    errorBox.textContent = text;
    errorBox.classList.remove("hidden");
  }

  function scrollToBottom() {
    messages.scrollTop = messages.scrollHeight;
  }

  input.addEventListener("input", function () {
    counter.textContent = String(input.value.length);
  });

  form.addEventListener("submit", function (event) {
    event.preventDefault();
    var text = input.value.trim();
    if (!text || busy) return;

    errorBox.classList.add("hidden");
    messages.appendChild(bubble("user", text, false));
    input.value = "";
    counter.textContent = "0";
    scrollToBottom();
    setBusy(true);

    fetch(chat.dataset.sendUrl, {
      method: "POST",
      headers: {
        "Content-Type": "application/json",
        "X-CSRFToken": cookie("csrftoken"),
      },
      credentials: "same-origin",
      body: JSON.stringify({ mensagem: text, conversa: chat.dataset.conversation }),
    })
      .then(function (response) {
        return response.json().then(function (data) {
          if (!response.ok) throw new Error(data.error || "Não foi possível enviar a mensagem.");
          return data;
        });
      })
      .then(function (data) {
        if (data.conversa) chat.dataset.conversation = data.conversa;
        messages.appendChild(bubble("assistant", data.reply, Boolean(data.error)));
        if (data.tools && data.tools.length) {
          var note = document.createElement("p");
          note.className = "mt-1 text-[11px] text-muted";
          note.textContent = "Ferramentas consultadas: " + data.tools.join(", ");
          messages.lastChild.appendChild(note);
        }
        scrollToBottom();
      })
      .catch(function (error) {
        showError(error.message || "Erro inesperado. Tente novamente.");
        scrollToBottom();
      })
      .finally(function () { setBusy(false); });
  });

  if (clearButton) {
    clearButton.addEventListener("click", function () {
      if (!window.confirm("Limpar o histórico desta conversa?")) return;
      fetch(clearButton.dataset.url, {
        method: "POST",
        headers: { "X-CSRFToken": cookie("csrftoken") },
        credentials: "same-origin",
      })
        .then(function (response) {
          if (!response.ok) throw new Error("Não foi possível limpar a conversa.");
          messages.innerHTML = "";
          errorBox.classList.add("hidden");
        })
        .catch(function (error) { showError(error.message); });
    });
  }

  scrollToBottom();
})();
