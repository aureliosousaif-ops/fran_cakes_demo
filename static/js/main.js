/**
 * Comportamentos globais do site Fran Menezes Doceria.
 * Sem dependências obrigatórias: GSAP/ScrollTrigger são enhancements.
 */
(function () {
  "use strict";

  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var hasGsap = Boolean(window.gsap);
  var hasScrollTrigger = hasGsap && Boolean(window.ScrollTrigger);

  function getCookie(name) {
    var parts = document.cookie.split(";");
    for (var i = 0; i < parts.length; i += 1) {
      var part = parts[i].trim();
      if (part.indexOf(name + "=") === 0) return decodeURIComponent(part.slice(name.length + 1));
    }
    return "";
  }

  // Skeleton: remove o brilho quando a imagem termina de carregar (inclui cache).
  document.querySelectorAll("img[data-skeleton]").forEach(function (image) {
    var wrapper = image.closest("[data-skeleton-wrap]") || image.parentElement;
    if (!wrapper) return;
    function done() { wrapper.classList.add("is-loaded"); }
    if (image.complete && image.naturalWidth > 0) {
      done();
    } else {
      image.addEventListener("load", done);
      image.addEventListener("error", done);
    }
  });

  function showToast(message) {
    var toast = document.querySelector("[data-toast]");
    if (!toast) return;
    toast.textContent = message;
    toast.classList.add("is-visible");
    window.clearTimeout(showToast.timeout);
    showToast.timeout = window.setTimeout(function () {
      toast.classList.remove("is-visible");
    }, 3200);
  }

  function updateCartBadges(count) {
    document.querySelectorAll("[data-cart-count]").forEach(function (badge) {
      badge.textContent = String(count);
    });
  }

  // -------------------------------------------------------------------------
  // Header: fundo ao rolar
  // -------------------------------------------------------------------------
  var header = document.querySelector("[data-header]");
  if (header) {
    var onScroll = function () {
      header.classList.toggle("is-scrolled", window.scrollY > 28);
    };
    window.addEventListener("scroll", onScroll, { passive: true });
    onScroll();
  }

  // -------------------------------------------------------------------------
  // Menu mobile
  // -------------------------------------------------------------------------
  var menuToggle = document.querySelector("[data-menu-toggle]");
  var mobileMenu = document.querySelector("[data-mobile-menu]");
  if (menuToggle && mobileMenu) {
    var setMenu = function (open) {
      mobileMenu.hidden = !open;
      menuToggle.setAttribute("aria-expanded", String(open));
      menuToggle.setAttribute("aria-label", open ? "Fechar menu" : "Abrir menu");
      var iconOpen = menuToggle.querySelector("[data-menu-icon-open]");
      var iconClose = menuToggle.querySelector("[data-menu-icon-close]");
      if (iconOpen) iconOpen.classList.toggle("hidden", open);
      if (iconClose) iconClose.classList.toggle("hidden", !open);
    };
    menuToggle.addEventListener("click", function () {
      setMenu(mobileMenu.hidden);
    });
    mobileMenu.addEventListener("click", function (event) {
      if (event.target.closest("a")) setMenu(false);
    });
    document.addEventListener("keydown", function (event) {
      if (event.key === "Escape" && !mobileMenu.hidden) {
        setMenu(false);
        menuToggle.focus();
      }
    });
  }

  // -------------------------------------------------------------------------
  // Contador do carrinho
  // -------------------------------------------------------------------------
  var cartCountUrl = document.body.getAttribute("data-cart-count-url");
  if (cartCountUrl) {
    fetch(cartCountUrl, { headers: { "X-Requested-With": "XMLHttpRequest" } })
      .then(function (response) { return response.json(); })
      .then(function (data) { updateCartBadges(data.count || 0); })
      .catch(function () { /* silencioso: badge permanece no valor do servidor */ });
  }

  // -------------------------------------------------------------------------
  // Adicionar ao carrinho via AJAX (com fallback natural se falhar)
  // -------------------------------------------------------------------------
  var cartAddBase = document.body.getAttribute("data-cart-add-url") || "";
  document.querySelectorAll("[data-add-to-cart]").forEach(function (form) {
    form.addEventListener("submit", function (event) {
      if (cartAddBase.indexOf("0") === -1) return; // fallback: submit normal
      event.preventDefault();
      var button = form.querySelector('button[type="submit"]');
      var original = button ? button.textContent : "";
      if (button) { button.disabled = true; button.textContent = "Adicionando..."; }

      var url = cartAddBase.replace("/0/", "/" + form.action.match(/(\d+)\/$/)[1] + "/");
      var payload = new FormData(form);

      fetch(url, {
        method: "POST",
        body: payload,
        headers: {
          "X-Requested-With": "XMLHttpRequest",
          "X-CSRFToken": getCookie("csrftoken"),
        },
        credentials: "same-origin",
      })
        .then(function (response) {
          return response.json().then(function (data) {
            if (!response.ok) {
              var firstError = data.errors ? Object.values(data.errors)[0] : null;
              throw new Error(firstError || "Falha ao adicionar");
            }
            return data;
          });
        })
        .then(function (data) {
          updateCartBadges(data.count || 0);
          showToast(data.message || "Adicionado ao carrinho.");
          if (button) {
            button.classList.add("is-added");
            button.textContent = "Adicionado ✓";
            var badge = document.querySelector("[data-cart-count]");
            if (badge) {
              badge.classList.remove("is-bumping");
              void badge.offsetWidth;
              badge.classList.add("is-bumping");
            }
          }
        })
        .catch(function (error) {
          showToast(error.message || "Não foi possível adicionar. Tente novamente.");
        })
        .finally(function () {
          if (button) {
            button.disabled = false;
            window.setTimeout(function () {
              button.classList.remove("is-added");
              button.textContent = original;
            }, 1400);
          }
        });
    });
  });

  // Formulários internos do carrinho: recarrega para mostrar valores atualizados.
  document.querySelectorAll("[data-cart-inline-form]").forEach(function (form) {
    form.addEventListener("submit", function () {
      window.setTimeout(function () { window.location.reload(); }, 350);
    });
  });

  // -------------------------------------------------------------------------
  // Lightbox da galeria
  // -------------------------------------------------------------------------
  var lightbox = document.querySelector("[data-lightbox]");
  if (lightbox) {
    var lbImage = lightbox.querySelector("[data-lightbox-image]");
    var lbCaption = lightbox.querySelector("[data-lightbox-caption]");
    var lbCounter = lightbox.querySelector("[data-lightbox-counter]");
    var closeButton = lightbox.querySelector("[data-lightbox-close]");
    var prevButton = lightbox.querySelector("[data-lightbox-prev]");
    var nextButton = lightbox.querySelector("[data-lightbox-next]");
    var lbItems = Array.prototype.slice.call(document.querySelectorAll("[data-lightbox-trigger]"));
    var lbIndex = 0;
    var lastFocused = null;
    var touchStartX = 0;

    function renderLightbox() {
      var item = lbItems[lbIndex];
      if (!item) return;
      lbImage.classList.add("is-changing");
      var src = item.getAttribute("data-src");
      var caption = item.getAttribute("data-caption") || "";
      lbImage.src = src;
      lbImage.alt = caption;
      lbCaption.textContent = caption;
      if (lbCounter) lbCounter.textContent = (lbIndex + 1) + " / " + lbItems.length;
      if (prevButton) prevButton.hidden = lbItems.length < 2;
      if (nextButton) nextButton.hidden = lbItems.length < 2;
      window.setTimeout(function () { lbImage.classList.remove("is-changing"); }, 120);
    }

    function openLightbox(index) {
      lastFocused = document.activeElement;
      lbIndex = Math.max(0, Math.min(index, lbItems.length - 1));
      renderLightbox();
      lightbox.hidden = false;
      document.body.style.overflow = "hidden";
      if (closeButton) closeButton.focus();
    }

    function closeLightbox() {
      lightbox.hidden = true;
      lbImage.removeAttribute("src"); // evitar request quebrada para a página atual
      document.body.style.overflow = "";
      if (lastFocused) lastFocused.focus();
    }

    function stepLightbox(delta) {
      if (!lbItems.length) return;
      var attempted = 0;
      do {
        lbIndex = (lbIndex + delta + lbItems.length) % lbItems.length;
        attempted += 1;
      } while (
        attempted < lbItems.length &&
        (lbItems[lbIndex].hidden || lbItems[lbIndex].closest("[hidden]"))
      );
      renderLightbox();
    }

    lbItems.forEach(function (trigger, index) {
      trigger.addEventListener("click", function () { openLightbox(index); });
      if (!trigger.hasAttribute("tabindex")) trigger.setAttribute("tabindex", "0");
      trigger.addEventListener("keydown", function (event) {
        if (event.key === "Enter" || event.key === " ") {
          event.preventDefault();
          openLightbox(index);
        }
      });
    });
    if (closeButton) closeButton.addEventListener("click", closeLightbox);
    if (prevButton) prevButton.addEventListener("click", function () { stepLightbox(-1); });
    if (nextButton) nextButton.addEventListener("click", function () { stepLightbox(1); });
    lightbox.addEventListener("click", function (event) {
      if (event.target === lightbox) closeLightbox();
    });
    lightbox.addEventListener("touchstart", function (event) {
      touchStartX = event.changedTouches[0].clientX;
    }, { passive: true });
    lightbox.addEventListener("touchend", function (event) {
      var delta = event.changedTouches[0].clientX - touchStartX;
      if (Math.abs(delta) > 50) stepLightbox(delta < 0 ? 1 : -1);
    }, { passive: true });
    document.addEventListener("keydown", function (event) {
      if (lightbox.hidden) return;
      if (event.key === "Escape") closeLightbox();
      if (event.key === "ArrowRight") stepLightbox(1);
      if (event.key === "ArrowLeft") stepLightbox(-1);
      if (event.key === "Tab") {
        var focusable = Array.prototype.slice.call(
          lightbox.querySelectorAll("button:not([hidden])")
        ).filter(function (el) { return el.offsetParent !== null; });
        if (!focusable.length) return;
        var first = focusable[0];
        var last = focusable[focusable.length - 1];
        if (event.shiftKey && document.activeElement === first) {
          event.preventDefault();
          last.focus();
        } else if (!event.shiftKey && document.activeElement === last) {
          event.preventDefault();
          first.focus();
        }
      }
    });
  }

  // -------------------------------------------------------------------------
  // Filtros instantâneos da galeria e feedback tátil nos cards
  // -------------------------------------------------------------------------
  var filterButtons = Array.prototype.slice.call(document.querySelectorAll("[data-gallery-filter]"));
  var galleryCards = Array.prototype.slice.call(document.querySelectorAll("[data-gallery-card]"));
  filterButtons.forEach(function (button) {
    button.addEventListener("click", function () {
      var value = button.getAttribute("data-gallery-filter");
      filterButtons.forEach(function (other) {
        var active = other === button;
        other.classList.toggle("is-active", active);
        other.setAttribute("aria-pressed", active ? "true" : "false");
      });
      galleryCards.forEach(function (card) {
        var match = !value || card.getAttribute("data-gallery-category") === value || value === "all";
        card.hidden = !match;
      });
    });
  });

  document.querySelectorAll("[data-touch-card]").forEach(function (card) {
    ["touchstart", "touchend", "touchcancel"].forEach(function (type) {
      card.addEventListener(type, function () { card.classList.toggle("is-touched", type === "touchstart"); }, { passive: true });
    });
  });

  // Copiar código PIX (sem handler inline, compatível com CSP)
  document.querySelectorAll("[data-copy-pix]").forEach(function (button) {
    button.addEventListener("click", function () {
      var code = button.parentElement.querySelector("code");
      if (!code || !navigator.clipboard) return;
      navigator.clipboard.writeText(code.textContent).then(function () {
        button.textContent = "Copiado!";
      });
    });
  });

  // -------------------------------------------------------------------------
  // Prévia do preço na página do produto (o preço final é recalculado no backend)
  // -------------------------------------------------------------------------
  var productForm = document.querySelector("[data-product-form]");
  if (productForm) {
    var basePrice = parseFloat(productForm.getAttribute("data-price-base")) || 0;
    var displays = productForm.querySelectorAll("[data-price-display]");
    var qtyInput = productForm.querySelector('input[name="quantity"]');

    function formatBRL(value) {
      return "R$ " + value.toFixed(2).replace(".", ",").replace(/\B(?=(\d{3})+(?!\d))/g, ".");
    }
    function refreshPrice() {
      var delta = 0;
      productForm.querySelectorAll(".option-input:checked").forEach(function (input) {
        delta += parseFloat(input.getAttribute("data-delta")) || 0;
      });
      var quantity = qtyInput ? parseInt(qtyInput.value, 10) || 1 : 1;
      var text = formatBRL((basePrice + delta) * quantity);
      displays.forEach(function (display) { display.textContent = text; });
    }
    productForm.addEventListener("change", refreshPrice);
    productForm.addEventListener("input", refreshPrice);
    refreshPrice();
  }

  // -------------------------------------------------------------------------
  // Animações de scroll e parallax
  // -------------------------------------------------------------------------
  var reveals = Array.prototype.slice.call(document.querySelectorAll("[data-reveal]"));
  var parallax = Array.prototype.slice.call(document.querySelectorAll("[data-parallax]"));

  if (reducedMotion) {
    reveals.forEach(function (el) { el.style.opacity = "1"; el.style.transform = "none"; });
    return;
  }

  if (hasScrollTrigger) {
    window.gsap.registerPlugin(window.ScrollTrigger);
    reveals.forEach(function (el) {
      window.gsap.from(el, {
        opacity: 0,
        y: 34,
        duration: 0.9,
        ease: "power3.out",
        scrollTrigger: { trigger: el, start: "top 88%", once: true },
      });
    });
    parallax.forEach(function (el) {
      var depth = parseFloat(el.getAttribute("data-parallax")) || 0.1;
      window.gsap.to(el, {
        y: () => 90 * depth,
        ease: "none",
        scrollTrigger: { trigger: el, start: "top bottom", end: "bottom top", scrub: true },
      });
    });
  } else if ("IntersectionObserver" in window) {
    var observer = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (!entry.isIntersecting) return;
        entry.target.style.transition = "opacity .8s ease, transform .8s ease";
        entry.target.style.opacity = "1";
        entry.target.style.transform = "none";
        observer.unobserve(entry.target);
      });
    }, { threshold: 0.12 });
    reveals.forEach(function (el) {
      el.style.opacity = "0";
      el.style.transform = "translateY(28px)";
      observer.observe(el);
    });
  }
})();
