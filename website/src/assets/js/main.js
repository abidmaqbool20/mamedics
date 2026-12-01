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

  /* Prefill form fields from the query string, e.g. ?product=GE%20Logiq */
  var params = new URLSearchParams(window.location.search);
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

  /* Enquiry forms: compose the request and hand it to WhatsApp or email */
  function compose(form) {
    var lines = [form.getAttribute("data-subject") || "Website enquiry", ""];
    Array.prototype.forEach.call(form.elements, function (el) {
      if (!el.name || el.type === "submit" || el.type === "button") return;
      if ((el.type === "radio" || el.type === "checkbox") && !el.checked) return;
      var value = (el.value || "").trim();
      if (!value) return;
      var label = el.getAttribute("data-label") || el.name;
      lines.push(label + ": " + value);
    });
    return lines.join("\n");
  }

  document.querySelectorAll("form[data-enquiry]").forEach(function (form) {
    var status = form.querySelector(".form-status");
    function send(channel) {
      if (!form.reportValidity()) return;
      var text = compose(form);
      var url;
      if (channel === "email") {
        url = "mailto:" + body.getAttribute("data-email") +
          "?subject=" + encodeURIComponent(form.getAttribute("data-subject") || "Website enquiry") +
          "&body=" + encodeURIComponent(text);
        window.location.href = url;
      } else {
        url = "https://wa.me/" + body.getAttribute("data-wa") + "?text=" + encodeURIComponent(text);
        window.open(url, "_blank", "noopener");
      }
      if (status) status.classList.add("is-visible");
    }
    form.addEventListener("submit", function (e) {
      e.preventDefault();
      send("whatsapp");
    });
    var emailBtn = form.querySelector("[data-send-email]");
    if (emailBtn) emailBtn.addEventListener("click", function () { send("email"); });
  });
})();
