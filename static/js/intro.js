/**
 * Intro cinematográfica — Fran Menezes Doceria
 *
 * Um único plano contínuo: o bolo é montado no suporte (massas, recheio,
 * cobertura com espátula, ganache, rosetas com saco de confeitar, morangos e
 * flores), gira suavemente e se transforma na identidade da marca.
 * Nenhuma foto é usada: todas as peças são elementos independentes em SVG/CSS.
 *
 * Princípios:
 * - Funciona sem GSAP e sem JS: links reais de pular/entrar.
 * - Respeita prefers-reduced-motion e pausa quando a aba não está visível.
 * - Ao entrar, marca a sessão no servidor e remove o overlay SEM recarregar a página.
 */
(function () {
  "use strict";

  var intro = document.querySelector("[data-intro]");
  if (!intro) return;

  var gsapLib = window.gsap;
  var reducedMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var cakeScene = intro.querySelector('[data-intro-scene="cake"]');
  var brandScene = intro.querySelector('[data-intro-scene="brand"]');
  var brandItems = brandScene
    ? Array.prototype.slice.call(brandScene.querySelectorAll("[data-intro-brand]"))
    : [];
  var enterLinks = Array.prototype.slice.call(intro.querySelectorAll("[data-intro-enter], [data-intro-skip]"));
  var navigated = false;
  var loops = [];
  var onPointerMove = null;
  var onKeyDown = null;
  var onVisibilityChange = null;
  var exitUrl = enterLinks.length ? enterLinks[0].href : null;

  function revealAll() {
    intro.classList.add("intro-static");
    brandItems.forEach(function (el) {
      el.style.opacity = "1";
      el.style.transform = "none";
      el.style.filter = "none";
      el.style.visibility = "visible";
    });
    if (brandScene) {
      brandScene.style.opacity = "1";
      brandScene.style.visibility = "visible";
    }
    if (cakeScene) cakeScene.style.display = "none";
    var skip = intro.querySelector(".intro-skip");
    if (skip) skip.style.opacity = "1";
  }

  function stopLoops() {
    loops.forEach(function (tween) { tween.kill(); });
    loops = [];
  }

  /** Marca a intro como vista e remove o overlay sem recarregar a homepage. */
  function dismiss() {
    stopLoops();
    if (onPointerMove) intro.removeEventListener("pointermove", onPointerMove);
    if (onKeyDown) document.removeEventListener("keydown", onKeyDown);
    if (onVisibilityChange) document.removeEventListener("visibilitychange", onVisibilityChange);
    intro.style.display = "none";
    intro.setAttribute("aria-hidden", "true");
    document.body.classList.remove("intro-active");
    document.body.style.overflow = "";
    if (window.ScrollTrigger) window.ScrollTrigger.refresh();
  }

  function finish(url, animateExit) {
    if (navigated || !url) return;
    navigated = true;

    // Persiste a sessão com GET (keepalive). sendBeacon faria POST sem CSRF e
    // seria respondido com 403; se o fetch falhar, a navegação ainda prossegue.
    fetch(url, { credentials: "same-origin", keepalive: true }).catch(function () {});

    if (animateExit && gsapLib) {
      var bloom = intro.querySelector("[data-intro-bloom]");
      var tl = gsapLib.timeline({ onComplete: dismiss });
      tl.to(enterLinks[0], { scale: 0.94, duration: 0.18, ease: "power2.out" }, 0)
        .to(intro, { scale: 1.06, duration: 0.9, ease: "power2.inOut" }, 0)
        .to(brandScene, {
          scale: 1.1, filter: "blur(9px)", opacity: 0, duration: 0.7, ease: "power2.inOut",
        }, 0.08)
        .to(bloom, { opacity: 1, duration: 0.55, ease: "power2.in" }, 0.18)
        .to(intro, { opacity: 0, duration: 0.5, ease: "power2.in" }, 0.45);
    } else {
      dismiss();
    }
  }

  function bindNavigation(animateExit) {
    enterLinks.forEach(function (link) {
      link.addEventListener("click", function (event) {
        event.preventDefault();
        var isSkip = link.hasAttribute("data-intro-skip");
        finish(link.href, animateExit && !isSkip);
      });
    });
    onKeyDown = function (event) {
      if (event.key === "Escape" && !navigated) {
        event.preventDefault();
        finish(exitUrl, false);
      }
    };
    document.addEventListener("keydown", onKeyDown);
  }

  // Sem GSAP ou com movimento reduzido: cena final estática, botões funcionando.
  if (reducedMotion || !gsapLib || !cakeScene || !brandScene) {
    revealAll();
    bindNavigation(false);
    return;
  }

  var gsap = gsapLib;
  var q = function (selector) { return intro.querySelector(selector); };
  var all = function (selector) { return Array.prototype.slice.call(intro.querySelectorAll(selector)); };

  var camera = q("[data-intro-camera]");
  var world = q("[data-intro-world]");
  var cake = q("[data-intro-cake]");
  var stand = q(".intro-stand");
  var sponges = all("[data-intro-sponge]");
  var filling = q("[data-intro-filling]");
  var coat = q("[data-intro-coat]");
  var ganache = q("[data-intro-ganache]");
  var rosettes = all("[data-intro-rosette]");
  var rosettesBase = all("[data-intro-rosette-base]");
  var fruits = all("[data-intro-fruit]");
  var flowers = all("[data-intro-flower]");
  var spatula = q("[data-intro-spatula]");
  var piping = q("[data-intro-piping]");
  var crumbs = all("[data-intro-crumb]");
  var sparkles = all("[data-intro-sparkle]");
  var bokeh = all(".intro-bokeh span");
  var bgFlowers = all(".intro-bg-flower");
  var silk = q(".intro-silk");
  var orbs = all(".intro-ambience-orb");
  var bloom = q("[data-intro-bloom]");
  var finePointer = window.matchMedia("(pointer: fine)").matches;

  gsap.set(brandItems, { opacity: 0, y: 26, scale: 0.96 });
  gsap.set(brandScene, { autoAlpha: 0 });
  gsap.set(cakeScene, { autoAlpha: 1 });
  gsap.set(silk, { opacity: 0, scale: 1.06, transformOrigin: "50% 50%" });
  gsap.set(bgFlowers, { opacity: 0 });
  gsap.set(bokeh, { opacity: 0, scale: 0.4 });
  gsap.set(orbs, { opacity: 0 });
  gsap.set(stand, { opacity: 0, y: 30 });
  gsap.set(camera, { scale: 0.84, z: -180, transformOrigin: "50% 45%" });
  gsap.set(world, { y: 20 });
  gsap.set(sponges[0], { opacity: 0, y: -240, rotation: -7 });
  gsap.set(sponges[1], { opacity: 0, y: -240, rotation: 6 });
  gsap.set(filling, { opacity: 0, scaleX: 0.15 });
  gsap.set(coat, { opacity: 0, scaleY: 0 });
  gsap.set(ganache, { opacity: 0, scaleY: 0 });
  gsap.set(rosettes.concat(rosettesBase, fruits, flowers), { opacity: 0, scale: 0 });
  gsap.set(spatula, { opacity: 0, x: -40, y: 30, rotation: -18 });
  gsap.set(piping, { opacity: 0, x: 60, y: -60, rotation: 20 });
  gsap.set(crumbs, { opacity: 0, scale: 0.4 });
  gsap.set(sparkles, { opacity: 0, scale: 0 });
  gsap.set(bloom, { opacity: 0 });

  var tl = gsap.timeline({ defaults: { ease: "power2.out" } });

  // --- Fundo e câmera: um único movimento contínuo desde o primeiro quadro ---
  tl.to(orbs, { opacity: 0.5, duration: 1.6 }, 0)
    .to(silk, { opacity: 0.9, scale: 1, duration: 1.8, ease: "power1.inOut" }, 0)
    .to(bgFlowers, { opacity: 0.55, duration: 1.6, stagger: 0.2 }, 0)
    .to(bokeh, {
      opacity: 0.8, scale: 1, duration: 1.5,
      stagger: { each: 0.05, from: "random" },
    }, 0)
    .to(camera, { scale: 1, z: 0, duration: 6.6, ease: "power1.inOut" }, 0)
    .to(world, { y: 0, duration: 1.4 }, 0)
    .to(stand, { opacity: 1, y: 0, duration: 0.9 }, 0.1)

  // --- Montagem: primeira massa pousa no suporte e solta farelos ---
    .to(sponges[0], { y: 0, opacity: 1, rotation: 0, duration: 1.05, ease: "bounce.out" }, 0.4)
    .to(crumbs, {
      opacity: 0.85,
      x: "random(-46, 46)",
      y: "random(-58, -12)",
      duration: 1.1,
      stagger: 0.04,
    }, 0.9)

  // --- Recheio se espalha e a segunda massa se encaixa ---
    .to(filling, { opacity: 1, scaleX: 1, duration: 0.9 }, 1.15)
    .to(sponges[1], { y: 0, opacity: 1, rotation: 0, duration: 1.05, ease: "bounce.out" }, 1.75)

  // --- Espátula espalha a cobertura enquanto ela envolve o bolo ---
    .to(spatula, { opacity: 1, x: 0, y: 0, rotation: -8, duration: 0.5 }, 2.5)
    .to(spatula, { x: 70, y: 8, rotation: 14, duration: 0.55, ease: "sine.inOut" }, 3.0)
    .to(spatula, { x: 20, y: -6, rotation: -10, duration: 0.55, ease: "sine.inOut" }, 3.55)
    .to(spatula, { x: -30, y: 4, rotation: 8, duration: 0.5, ease: "sine.inOut" }, 4.1)
    .to(spatula, { opacity: 0, x: -80, y: -30, rotation: -24, duration: 0.55 }, 4.6)
    .to(coat, { opacity: 1, scaleY: 1, duration: 1.7, ease: "power2.inOut" }, 2.65)

  // --- Ganache desce em fios ---
    .to(ganache, { opacity: 1, scaleY: 1, duration: 1.1, ease: "power2.in" }, 3.8)

  // --- Saco de confeitar cria as rosetas, uma ação começando antes da anterior ---
    .to(piping, { opacity: 1, x: 0, y: 0, rotation: -12, duration: 0.5 }, 4.6);

  var pipingStops = [
    { x: -92, y: -8, rot: -22, items: [0, 1] },
    { x: -24, y: -30, rot: 6, items: [2, 3] },
    { x: 54, y: -22, rot: 20, items: [4, 5] },
    { x: 108, y: 4, rot: 34, items: [6, 7] },
  ];
  pipingStops.forEach(function (stop, i) {
    tl.to(piping, {
      x: stop.x, y: stop.y, rotation: stop.rot, duration: 0.55, ease: "sine.inOut",
    }, 4.9 + i * 0.55);
    stop.items.forEach(function (idx, j) {
      tl.to(rosettes[idx], {
        opacity: 1, scale: 1, duration: 0.5, ease: "back.out(2.2)",
      }, 5.0 + i * 0.55 + j * 0.12);
    });
  });
  tl.to(piping, { opacity: 0, y: -70, rotation: 40, duration: 0.5 }, 7.25)

  // --- Morangos, flores e a fileira inferior de rosetas ---
    .to(fruits, { opacity: 1, scale: 1, duration: 0.6, stagger: 0.12, ease: "back.out(2)" }, 5.6)
    .to(flowers, { opacity: 1, scale: 1, duration: 0.6, stagger: 0.15, ease: "back.out(2)" }, 6.0)
    .to(rosettesBase, { opacity: 1, scale: 1, duration: 0.55, stagger: 0.08, ease: "back.out(2)" }, 5.9)
    .to(sparkles, {
      opacity: 0.9, scale: 1, duration: 1.2,
      stagger: { each: 0.07, from: "random" }, ease: "back.out(2)",
    }, 2.4)

  // --- O bolo gira suavemente, valorizando a composição ---
    .to(cake, { rotationY: 12, rotationX: -2, duration: 1.5, ease: "sine.inOut" }, 6.2)
    .to(cake, { rotationY: -10, rotationX: 2, duration: 1.7, ease: "sine.inOut" }, 7.7)

  // --- Transformação contínua: o bolo se dissolve na seda e a marca emerge ---
    .to(cake, {
      scale: 0.86, y: -30, opacity: 0, filter: "blur(12px)",
      rotationY: 0, rotationX: 0, duration: 1.2, ease: "power2.inOut",
    }, 8.0)
    .to(stand, { opacity: 0, y: -24, duration: 1.2, ease: "power2.inOut" }, 8.0)
    .to(camera, { scale: 1.08, x: -10, duration: 2.2, ease: "power1.inOut" }, 7.8)
    .to(silk, { scale: 1.14, opacity: 1, duration: 2.2, ease: "power1.inOut" }, 7.8)
    .to(bloom, { opacity: 0.65, duration: 0.8, ease: "power2.in" }, 8.1)
    .to(bloom, { opacity: 0, duration: 1.1 }, 8.9)
    .to(cakeScene, { autoAlpha: 0, duration: 0.6 }, 9.0)
    .to(brandScene, { autoAlpha: 1, duration: 0.8 }, 8.6)
    .to(".intro-logo", { opacity: 1, y: 0, scale: 1, duration: 1.3, ease: "back.out(1.4)" }, 8.7)
    .to(".intro-name", { opacity: 1, y: 0, scale: 1, duration: 1.1, letterSpacing: "0.12em" }, 9.2)
    .to(".intro-script", { opacity: 1, y: 0, scale: 1, duration: 1 }, 9.6)
    .to(".intro-divider", { opacity: 1, y: 0, scale: 1, duration: 0.9 }, 9.85)
    .to(".intro-slogan", { opacity: 1, y: 0, scale: 1, duration: 1.1 }, 10.1)
    .to(".intro-enter", { opacity: 1, y: 0, scale: 1, duration: 0.9 }, 10.5);

  // Movimentos ambientes contínuos (sem cortes)
  loops.push(gsap.to(orbs[0], {
    x: 40, y: -30, scale: 1.12, duration: 9, repeat: -1, yoyo: true, ease: "sine.inOut", delay: 2,
  }));
  if (orbs[1]) {
    loops.push(gsap.to(orbs[1], {
      x: -36, y: 26, scale: 1.1, duration: 11, repeat: -1, yoyo: true, ease: "sine.inOut", delay: 2,
    }));
  }
  bokeh.forEach(function (dot) {
    loops.push(gsap.to(dot, {
      x: "random(-26, 26)", y: "random(-34, 34)", duration: "random(4, 7)",
      repeat: -1, yoyo: true, ease: "sine.inOut", delay: "random(0, 1.5)",
    }));
  });
  sparkles.forEach(function (dot) {
    loops.push(gsap.to(dot, {
      x: "random(-18, 18)", y: "random(-26, -8)", duration: "random(2.6, 4.4)",
      repeat: -1, yoyo: true, ease: "sine.inOut", delay: "random(0, 1.2)",
    }));
  });

  // Parallax sutil com o ponteiro (somente dispositivos com mouse).
  if (finePointer) {
    var depthItems = [
      { el: world, depth: 1 },
      { el: bgFlowers[0], depth: 0.35 },
      { el: bgFlowers[1], depth: 0.35 },
    ].filter(function (item) { return item.el; });
    var setters = depthItems.map(function (item) {
      return {
        depth: item.depth,
        x: gsap.quickTo(item.el, "x", { duration: 1, ease: "power2.out" }),
        y: gsap.quickTo(item.el, "y", { duration: 1, ease: "power2.out" }),
      };
    });
    onPointerMove = function (event) {
      var dx = event.clientX / window.innerWidth - 0.5;
      var dy = event.clientY / window.innerHeight - 0.5;
      setters.forEach(function (setter) {
        setter.x(dx * 20 * setter.depth);
        setter.y(dy * 14 * setter.depth);
      });
    };
    intro.addEventListener("pointermove", onPointerMove);
  }

  // Pausa a animação quando a aba não está visível.
  onVisibilityChange = function () {
    var paused = document.hidden;
    if (paused) {
      tl.pause();
      loops.forEach(function (tween) { tween.pause(); });
    } else if (!navigated) {
      tl.resume();
      loops.forEach(function (tween) { tween.resume(); });
    }
  };
  document.addEventListener("visibilitychange", onVisibilityChange);

  bindNavigation(true);

  // Rede de segurança: se algo falhar, revela a marca e libera os controles.
  window.setTimeout(function () {
    if (navigated) return;
    revealAll();
    gsap.set(".intro-skip", { opacity: 1 });
  }, 16000);
})();
