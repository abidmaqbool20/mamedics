(function () {
  "use strict";
  var doc = document.documentElement;
  var body = document.body;
  doc.classList.add("js");

  var reduceMotion = window.matchMedia("(prefers-reduced-motion: reduce)").matches;
  var finePointer = window.matchMedia("(hover: hover) and (pointer: fine)").matches;

  /* Header state, scroll progress and back to top */
  var header = document.querySelector(".site-header");
  var progress = document.querySelector(".progress");
  var toTop = document.querySelector(".to-top");
  var ticking = false;
  function onScroll() {
    var y = window.scrollY;
    if (header) header.classList.toggle("is-scrolled", y > 8);
    if (toTop) toTop.classList.toggle("is-visible", y > 700);
    if (progress) {
      var max = doc.scrollHeight - window.innerHeight;
      progress.style.transform = "scaleX(" + (max > 0 ? Math.min(y / max, 1) : 0) + ")";
    }
    ticking = false;
  }
  window.addEventListener("scroll", function () {
    if (!ticking) { ticking = true; window.requestAnimationFrame(onScroll); }
  }, { passive: true });
  onScroll();
  if (toTop) toTop.addEventListener("click", function (e) {
    e.preventDefault();
    window.scrollTo({ top: 0, behavior: reduceMotion ? "auto" : "smooth" });
  });

  /* Cursor spotlight on cards */
  if (finePointer) {
    document.addEventListener("pointermove", function (e) {
      var card = e.target.closest && e.target.closest(".card, .product-card");
      if (!card) return;
      var r = card.getBoundingClientRect();
      card.style.setProperty("--mx", (e.clientX - r.left) + "px");
      card.style.setProperty("--my", (e.clientY - r.top) + "px");
    }, { passive: true });
  }

  /* Gentle 3D tilt on the hero scan display */
  var scan = document.querySelector(".scan-card");
  var hero = document.querySelector(".hero");
  if (scan && hero && finePointer && !reduceMotion) {
    hero.addEventListener("pointermove", function (e) {
      var r = hero.getBoundingClientRect();
      var x = (e.clientX - r.left) / r.width - 0.5;
      var y = (e.clientY - r.top) / r.height - 0.5;
      scan.style.transform = "rotateY(" + (x * 8).toFixed(2) + "deg) rotateX(" + (-y * 8).toFixed(2) + "deg)";
    });
    hero.addEventListener("pointerleave", function () { scan.style.transform = ""; });
  }

  /* Animated counters: the final value is in the HTML for crawlers and no-JS visitors */
  function countUp(el) {
    var target = parseFloat(el.getAttribute("data-count"));
    var suffix = el.getAttribute("data-suffix") || "";
    if (reduceMotion || isNaN(target)) return;
    var start = null;
    function step(ts) {
      if (start === null) start = ts;
      var t = Math.min((ts - start) / 1400, 1);
      var eased = 1 - Math.pow(1 - t, 3);
      el.textContent = Math.round(target * eased) + suffix;
      if (t < 1) window.requestAnimationFrame(step);
    }
    el.textContent = "0" + suffix;
    window.requestAnimationFrame(step);
  }

  /* Mobile navigation */
  var toggle = document.querySelector(".nav-toggle");
  if (toggle && header) {
    toggle.addEventListener("click", function () {
      var open = !body.classList.contains("nav-open");
      doc.style.setProperty("--header-bottom", header.getBoundingClientRect().bottom + "px");
      body.classList.toggle("nav-open", open);
      toggle.setAttribute("aria-expanded", String(open));
      toggle.setAttribute("aria-label", open ? "Close menu" : "Open menu");
    });
    document.addEventListener("keydown", function (e) {
      if (e.key === "Escape" && body.classList.contains("nav-open")) toggle.click();
    });
  }

  /* Reveal on scroll */
  var reveals = document.querySelectorAll(".reveal");
  /* Stagger siblings that reveal together, such as cards in a grid */
  reveals.forEach(function (el) {
    var parent = el.parentElement;
    if (!parent || parent.hasAttribute("data-staggered")) return;
    parent.setAttribute("data-staggered", "");
    var kids = Array.prototype.filter.call(parent.children, function (c) { return c.classList.contains("reveal"); });
    if (kids.length < 2) return;
    kids.forEach(function (c, i) { c.style.setProperty("--d", Math.min(i * 90, 450) + "ms"); });
  });
  var counters = document.querySelectorAll("[data-count]");
  if ("IntersectionObserver" in window && counters.length) {
    var co = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) { countUp(entry.target); co.unobserve(entry.target); }
      });
    }, { threshold: 0.6 });
    counters.forEach(function (el) { co.observe(el); });
  }
  if ("IntersectionObserver" in window) {
    var io = new IntersectionObserver(function (entries) {
      entries.forEach(function (entry) {
        if (entry.isIntersecting) {
          entry.target.classList.add("in");
          io.unobserve(entry.target);
        }
      });
    }, { rootMargin: "0px 0px -60px 0px" });
    reveals.forEach(function (el) { io.observe(el); });
  } else {
    reveals.forEach(function (el) { el.classList.add("in"); });
  }

  /* A fragment can point inside two closed FAQ disclosures. */
  function revealAnswer() {
    var target = document.getElementById(window.location.hash.slice(1));
    if (!target || !target.closest(".faq-library")) return;
    for (var item = target.closest("details"); item; item = item.parentElement.closest("details")) {
      item.open = true;
    }
    target.scrollIntoView({ block: "start" });
  }
  if (document.querySelector(".faq-library")) {
    revealAnswer();
    window.addEventListener("hashchange", revealAnswer);
  }

  /* Catalogue filters */
  document.querySelectorAll("[data-filter-group]").forEach(function (bar) {
    var target = document.getElementById(bar.getAttribute("data-filter-group"));
    if (!target) return;
    bar.addEventListener("click", function (e) {
      var btn = e.target.closest(".filter-btn");
      if (!btn) return;
      var value = btn.getAttribute("data-filter");
      bar.querySelectorAll(".filter-btn").forEach(function (b) {
        var active = b === btn;
        b.classList.toggle("is-active", active);
        b.setAttribute("aria-pressed", String(active));
      });
      var shown = 0;
      target.querySelectorAll("[data-tags]").forEach(function (card) {
        var tags = card.getAttribute("data-tags").split(" ");
        card.hidden = value !== "all" && tags.indexOf(value) === -1;
        if (!card.hidden) {
          /* Replay the entrance animation with a short stagger */
          card.style.animation = "none";
          void card.offsetWidth;
          card.style.animation = "";
          card.style.animationDelay = Math.min(shown++ * 60, 360) + "ms";
        }
      });
    });
  });

  /* Available products: filters, search and sorting on the listing */
  document.querySelectorAll("[data-stock-tools]").forEach(function (tools) {
    var grid = document.getElementById(tools.getAttribute("data-stock-tools"));
    if (!grid) return;
    var cards = Array.prototype.slice.call(grid.querySelectorAll(".stock-card"));
    var original = cards.slice();
    var search = tools.querySelector("[data-stock-search]");
    var sort = tools.querySelector("[data-stock-sort]");
    var empty = document.querySelector("[data-stock-empty]");
    var filter = "all";
    function apply() {
      var q = search ? search.value.trim().toLowerCase() : "";
      var words = q ? q.split(/\s+/) : [];
      var shown = 0;
      cards.forEach(function (card) {
        var tags = card.getAttribute("data-tags").split(" ");
        var text = card.getAttribute("data-search");
        var ok = (filter === "all" || tags.indexOf(filter) !== -1) &&
          words.every(function (w) { return text.indexOf(w) !== -1; });
        card.hidden = !ok;
        if (ok) shown++;
      });
      if (empty) empty.hidden = shown > 0;
    }
    tools.addEventListener("click", function (e) {
      var btn = e.target.closest(".filter-btn");
      if (!btn) return;
      filter = btn.getAttribute("data-filter");
      tools.querySelectorAll(".filter-btn").forEach(function (b) {
        b.classList.toggle("is-active", b === btn);
        b.setAttribute("aria-pressed", String(b === btn));
      });
      apply();
    });
    if (search) search.addEventListener("input", apply);
    if (sort) sort.addEventListener("change", function () {
      var v = sort.value;
      var price = function (c) { return Number(c.getAttribute("data-price")) || (v === "price-asc" ? Infinity : 0); };
      cards = original.slice();
      if (v === "price-asc") cards.sort(function (a, b) { return price(a) - price(b); });
      if (v === "price-desc") cards.sort(function (a, b) { return price(b) - price(a); });
      if (v === "newest") cards.sort(function (a, b) { return b.getAttribute("data-date").localeCompare(a.getAttribute("data-date")); });
      cards.forEach(function (c) { grid.appendChild(c); });
    });
  });

  /* Product page gallery: thumbnails swap the main picture, which opens full size */
  document.querySelectorAll("[data-gallery]").forEach(function (gallery) {
    var mainBtn = gallery.querySelector("[data-zoom]");
    var main = mainBtn && mainBtn.querySelector("img");
    var dialog = gallery.querySelector("dialog");
    var dialogImg = gallery.querySelector("[data-dialog-img]");
    gallery.querySelectorAll(".pd-thumb").forEach(function (thumb) {
      thumb.addEventListener("click", function () {
        if (!main) return;
        main.srcset = thumb.getAttribute("data-srcset");
        main.src = thumb.getAttribute("data-src");
        main.alt = thumb.getAttribute("data-alt");
        main.width = thumb.getAttribute("data-w");
        main.height = thumb.getAttribute("data-h");
        mainBtn.setAttribute("data-full", thumb.getAttribute("data-full"));
        gallery.querySelectorAll(".pd-thumb").forEach(function (t) {
          t.classList.toggle("is-active", t === thumb);
          if (t === thumb) t.setAttribute("aria-current", "true"); else t.removeAttribute("aria-current");
        });
      });
    });
    if (mainBtn && dialog && dialog.showModal) {
      mainBtn.addEventListener("click", function () {
        dialogImg.src = mainBtn.getAttribute("data-full");
        dialogImg.alt = main ? main.alt : "";
        dialog.showModal();
      });
      dialog.addEventListener("click", function (e) { if (e.target === dialog) dialog.close(); });
    }
  });

  /* YouTube videos load only when played (privacy-enhanced mode) */
  document.querySelectorAll("[data-yt]").forEach(function (btn) {
    btn.addEventListener("click", function () {
      var frame = document.createElement("iframe");
      frame.src = "https://www.youtube-nocookie.com/embed/" + encodeURIComponent(btn.getAttribute("data-yt")) + "?autoplay=1&rel=0";
      frame.title = btn.getAttribute("data-title") || "Product video";
      frame.allow = "accelerometer; autoplay; encrypted-media; gyroscope; picture-in-picture; fullscreen";
      frame.allowFullscreen = true;
      frame.loading = "lazy";
      btn.replaceWith(frame);
    });
  });

  /* Measure product enquiries sent to WhatsApp */
  document.addEventListener("click", function (e) {
    var link = e.target.closest && e.target.closest("[data-wa-product]");
    if (!link) return;
    window.dataLayer = window.dataLayer || [];
    window.dataLayer.push({ event: "whatsapp_product_click", product_name: link.getAttribute("data-wa-product") });
  });

  /* Retain old inbound quote links. New selections stay local to the browser. */
  var params = new URLSearchParams(window.location.search);
  if (window.location.hash.indexOf("#prefill=") === 0) {
    new URLSearchParams(window.location.hash.slice("#prefill=".length)).forEach(function (value, key) {
      if (["sector", "service", "plan", "category", "product", "condition"].includes(key)) {
        params.set(key, value);
      }
    });
  }
  params.forEach(function (value, key) {
    var field = document.querySelector('form [name="' + CSS.escape(key) + '"]');
    if (!field) return;
    if (field.tagName === "SELECT") {
      var match = Array.prototype.find.call(field.options, function (o) { return o.value === value; });
      if (match) field.value = value;
    } else {
      field.value = value;
    }
  });

  /* Enquiry forms: submit to the MA Medics enquiry service (emailed to the
     team and stored with a reference); WhatsApp remains an alternative. */
  var SKIP_FIELDS = { "website": 1, "cf-turnstile-response": 1 };

  function eachField(form, fn) {
    Array.prototype.forEach.call(form.elements, function (el) {
      if (!el.name || SKIP_FIELDS[el.name] || el.type === "submit" || el.type === "button") return;
      if ((el.type === "radio" || el.type === "checkbox") && !el.checked) return;
      var value = (el.value || "").trim();
      if (value) fn(el.getAttribute("data-label") || el.name, value);
    });
  }

  function compose(form) {
    var lines = [form.getAttribute("data-subject") || "Website enquiry", ""];
    eachField(form, function (label, value) { lines.push(label + ": " + value); });
    return lines.join("\n");
  }

  var turnstileKey = body.getAttribute("data-turnstile");
  var turnstileReady = null;
  function loadTurnstile() {
    if (!turnstileReady) {
      turnstileReady = new Promise(function (resolve) {
        window.maTurnstileLoaded = function () { resolve(window.turnstile); };
        var script = document.createElement("script");
        script.src = "https://challenges.cloudflare.com/turnstile/v0/api.js?render=explicit&onload=maTurnstileLoaded";
        script.async = true;
        script.onerror = function () { resolve(null); };
        document.head.appendChild(script);
      });
    }
    return turnstileReady;
  }

  document.querySelectorAll("form[data-enquiry]").forEach(function (form) {
    var status = form.querySelector(".form-status");
    var statusText = status ? status.querySelector("p") : null;
    var submitBtn = form.querySelector('[type="submit"]');
    var slot = form.querySelector(".turnstile-slot");
    var widgetId = null;

    if (turnstileKey && slot) {
      loadTurnstile().then(function (ts) {
        if (ts) widgetId = ts.render(slot, { sitekey: turnstileKey, theme: "light", size: "flexible", action: form.getAttribute("data-form") });
      });
    }

    function show(kind, message) {
      if (!status) return;
      status.classList.add("is-visible");
      status.classList.toggle("is-error", kind === "error");
      if (statusText) statusText.textContent = message;
      status.scrollIntoView({ block: "nearest", behavior: reduceMotion ? "auto" : "smooth" });
    }

    form.addEventListener("submit", function (e) {
      e.preventDefault();
      if (!form.reportValidity()) return;
      var token = widgetId !== null && window.turnstile ? window.turnstile.getResponse(widgetId) : "";
      if (!token) {
        show("error", "Please wait for the security check above to complete, then press Send again.");
        return;
      }
      var fields = [];
      eachField(form, function (label, value) { fields.push({ label: label, value: value }); });
      var honeypot = form.elements.website ? form.elements.website.value : "";
      submitBtn.disabled = true;
      submitBtn.classList.add("is-loading");
      fetch("/api/enquiry", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ form: form.getAttribute("data-form"), fields: fields, token: token, website: honeypot })
      })
        .then(function (res) {
          return res.json().catch(function () { return {}; }).then(function (data) { return { ok: res.ok, data: data }; });
        })
        .then(function (result) {
          if (result.ok && result.data.ok) {
            if (!honeypot && result.data.ref && window.gtag) {
              window.gtag("event", "generate_lead", { form_type: form.getAttribute("data-form") });
            }
            form.reset();
            show("ok", "Thank you. Your enquiry has been sent, reference " + result.data.ref + ". " +
              (result.data.confirmation ? "A confirmation is on its way to your email. " : "") +
              "Our team will respond within one business day.");
          } else {
            show("error", result.data.error || "We could not send your enquiry. Please try again or send it to us on WhatsApp.");
          }
        })
        .catch(function () {
          show("error", "We could not reach our server. Please check your connection or send your enquiry on WhatsApp.");
        })
        .then(function () {
          submitBtn.disabled = false;
          submitBtn.classList.remove("is-loading");
          if (widgetId !== null && window.turnstile) window.turnstile.reset(widgetId);
        });
    });

    var whatsappBtn = form.querySelector("[data-send-whatsapp]");
    if (whatsappBtn) whatsappBtn.addEventListener("click", function () {
      if (!form.reportValidity()) return;
      window.open("https://wa.me/" + body.getAttribute("data-wa") + "?text=" + encodeURIComponent(compose(form)), "_blank", "noopener");
    });
  });
})();
