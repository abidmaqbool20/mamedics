/* MA Medics website admin: available products.
   Plain JavaScript, no build step. Talks to /admin/api/ (catalog_admin.py). */
(function () {
  "use strict";

  var state = { user: null, csrf: null, meta: null, products: [], product: null, dirty: false, uploads: 0, filter: "all", query: "" };
  var app = document.getElementById("app");
  var topbar = document.querySelector(".topbar");

  /* ------------------------------------------------------------ helpers */
  function h(tag, attrs) {
    var el = document.createElement(tag);
    if (attrs) Object.keys(attrs).forEach(function (k) {
      var v = attrs[k];
      if (v === null || v === undefined || v === false) return;
      if (k === "class") el.className = v;
      else if (k === "text") el.textContent = v;
      else if (k.slice(0, 2) === "on") el.addEventListener(k.slice(2), v);
      else if (k === "value") el.value = v;
      else if (k === "checked") el.checked = !!v;
      else el.setAttribute(k, v === true ? "" : v);
    });
    for (var i = 2; i < arguments.length; i++) append(el, arguments[i]);
    return el;
  }
  function append(el, child) {
    if (child === null || child === undefined || child === false) return;
    if (Array.isArray(child)) { child.forEach(function (c) { append(el, c); }); return; }
    el.appendChild(typeof child === "string" || typeof child === "number" ? document.createTextNode(String(child)) : child);
  }
  function clear(el) { while (el.firstChild) el.removeChild(el.firstChild); return el; }
  function money(n) { return n || n === 0 ? "PKR " + Number(n).toLocaleString("en-US") : ""; }
  function fmtDate(iso) {
    if (!iso) return "";
    var d = new Date(iso);
    return d.toLocaleDateString("en-GB", { day: "numeric", month: "short", year: "numeric" }) + ", " +
      d.toLocaleTimeString("en-GB", { hour: "2-digit", minute: "2-digit" });
  }
  function slugify(t) {
    return String(t || "").normalize("NFKD").replace(/[̀-ͯ]/g, "").toLowerCase().replace(/[^a-z0-9]+/g, "-").replace(/^-+|-+$/g, "").slice(0, 80).replace(/-+$/, "");
  }
  function toast(msg, kind) {
    var t = h("div", { class: "toast" + (kind ? " toast-" + kind : ""), text: msg });
    document.getElementById("toasts").appendChild(t);
    setTimeout(function () { t.classList.add("out"); setTimeout(function () { t.remove(); }, 400); }, kind === "error" ? 7000 : 3500);
  }
  function siteUrl(path) { return (state.meta && state.meta.siteUrl || "") + path; }

  function api(method, path, body) {
    var headers = {};
    if (state.csrf) headers["X-CSRF-Token"] = state.csrf;
    var payload;
    if (body !== undefined) { headers["Content-Type"] = "application/json"; payload = JSON.stringify(body); }
    return fetch("/admin/api/" + path, { method: method, headers: headers, body: payload, credentials: "same-origin" })
      .then(function (res) {
        return res.json().catch(function () { return {}; }).then(function (data) {
          if (res.status === 401 && path !== "login" && path !== "session") { state.dirty = false; showLogin("Your session ended. Please sign in again."); }
          if (!res.ok) { var e = new Error(data.error || "Request failed (" + res.status + ")"); e.data = data; e.status = res.status; throw e; }
          return data;
        });
      });
  }
  function upload(path, file, onProgress) {
    return new Promise(function (resolve, reject) {
      var x = new XMLHttpRequest();
      x.open("POST", "/admin/api/" + path);
      x.setRequestHeader("X-CSRF-Token", state.csrf);
      x.setRequestHeader("Content-Type", file.type || "application/octet-stream");
      x.upload.onprogress = function (e) { if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total); };
      x.onload = function () {
        var d = {};
        try { d = JSON.parse(x.responseText); } catch (err) { /* not JSON */ }
        if (x.status >= 200 && x.status < 300) resolve(d);
        else reject(new Error(d.error || (x.status === 413 ? "File is too large." : "Upload failed (" + x.status + ")")));
      };
      x.onerror = function () { reject(new Error("Network error during upload. Check your connection and try again.")); };
      x.send(file);
    });
  }

  /* A cover frame for a video, captured in the browser (the server has no video tools). */
  function captureFrame(src) {
    return new Promise(function (resolve, reject) {
      var v = document.createElement("video");
      v.muted = true; v.playsInline = true; v.preload = "auto"; v.crossOrigin = "anonymous";
      var done = false;
      function fail() { if (!done) { done = true; reject(new Error("Could not read a frame from this video.")); } }
      v.addEventListener("loadedmetadata", function () { v.currentTime = Math.min(1.5, (v.duration || 2) / 3); });
      v.addEventListener("seeked", function () {
        var w = Math.min(960, v.videoWidth), h = Math.round(v.videoHeight * w / v.videoWidth);
        var c = document.createElement("canvas"); c.width = w; c.height = h;
        c.getContext("2d").drawImage(v, 0, 0, w, h);
        c.toBlob(function (b) { done = true; b ? resolve(b) : fail(); }, "image/jpeg", 0.86);
      });
      v.addEventListener("error", fail);
      setTimeout(fail, 20000);
      v.src = src;
    });
  }

  /* ------------------------------------------------------------ auth */
  function showLogin(message) {
    topbar.hidden = true;
    state.user = null;
    var err = h("p", { class: "form-error", role: "alert", text: message || "" });
    if (!message) err.hidden = true;
    var user = h("input", { type: "text", name: "username", autocomplete: "username", required: true, autocapitalize: "none", spellcheck: "false" });
    var pass = h("input", { type: "password", name: "password", autocomplete: "current-password", required: true });
    var btn = h("button", { class: "btn btn-primary btn-block", type: "submit", text: "Sign in" });
    var form = h("form", { class: "login-card", onsubmit: function (e) {
      e.preventDefault();
      btn.disabled = true; err.hidden = true;
      api("POST", "login", { username: user.value, password: pass.value }).then(function (d) {
        start(d);
      }).catch(function (e2) {
        err.textContent = e2.message; err.hidden = false; btn.disabled = false; pass.value = ""; pass.focus();
      });
    } },
      h("img", { src: "/admin/static/favicon.png", alt: "", width: 56, height: 56, class: "login-logo" }),
      h("h1", { text: "Website admin" }),
      h("p", { class: "muted", text: "MA Medics stock and blog" }),
      err,
      h("label", null, "Username", user),
      h("label", null, "Password", pass),
      btn);
    clear(app).appendChild(h("div", { class: "login-wrap" }, form));
    user.focus();
  }

  function start(session) {
    state.user = session.user; state.csrf = session.csrf; state.meta = session.meta;
    topbar.hidden = false;
    document.getElementById("who").textContent = session.user;
    pollStatus();
    route();
  }

  document.getElementById("logout").addEventListener("click", function () {
    if (state.dirty && !confirm("You have unsaved changes. Sign out anyway?")) return;
    api("POST", "logout", {}).finally(function () { state.dirty = false; state.csrf = null; showLogin("Signed out."); });
  });

  /* ------------------------------------------------------------ website status */
  var statusTimer = null;
  function pollStatus() {
    clearTimeout(statusTimer);
    if (!state.user) return;
    api("GET", "status").then(function (s) {
      var pill = document.getElementById("site-status");
      pill.className = "status-pill " + (s.publishing ? "is-busy" : "is-live");
      pill.textContent = s.publishing ? "Updating website..." : "Website up to date";
      pill.title = s.publishing ? "Your latest changes are being published. This takes about a minute." : "The public website shows your latest published changes.";
      statusTimer = setTimeout(pollStatus, s.publishing ? 4000 : 30000);
    }).catch(function () { statusTimer = setTimeout(pollStatus, 30000); });
  }

  /* ------------------------------------------------------------ routing */
  function route() {
    if (!state.user) return;
    state.editorHash = location.hash;
    if (location.hash === "#/posts") return postList();
    var post = location.hash.match(/^#\/posts\/([a-z0-9-]+)$/);
    if (post) return postEditor(post[1]);
    var m = location.hash.match(/^#\/products\/([a-f0-9]+)/);
    if (m) return openEditor(m[1]);
    return showList();
  }
  window.addEventListener("hashchange", function () {
    if (state.dirty && !confirm("You have unsaved changes. Leave without saving?")) {
      history.replaceState(null, "", state.editorHash);
      return;
    }
    state.dirty = false;
    route();
  });
  window.addEventListener("beforeunload", function (e) {
    if (state.dirty || state.uploads) { e.preventDefault(); e.returnValue = ""; }
  });

  /* ------------------------------------------------------------ blog */
  function postList() {
    api("GET", "posts").then(function (data) {
      if (location.hash !== "#/posts") return;
      var page = h("div", { class: "page" },
        h("div", { class: "page-head" }, h("div", null, h("h1", null, "Blog posts"),
          h("a", { href: siteUrl("/blog"), target: "_blank", rel: "noopener" }, "View blog")),
          h("a", { class: "btn btn-primary", href: "#/posts/new" }, "New post")));
      data.posts.forEach(function (p) {
        page.appendChild(h("article", { class: "card" },
          h("a", { class: "pr-title", href: "#/posts/" + p.id }, p.title),
          h("div", { class: "pr-meta" }, h("span", { class: "badge badge-" + p.status }, p.status),
            h("span", null, p.words + " words"), h("span", null, p.tags), h("span", null, "Updated " + fmtDate(p.updated_at)),
            p.status === "published" && h("a", { href: siteUrl("/blog/" + p.slug), target: "_blank", rel: "noopener" }, "View post"))));
      });
      clear(app).appendChild(page);
    }).catch(function (e) { toast(e.message, "error"); });
  }

  function postEditor(id) {
    var creating = id === "new";
    var request = creating ? Promise.resolve({ post: {} }) : api("GET", "posts/" + id);
    request.then(function (data) {
      if (location.hash !== "#/posts/" + id) return;
      var p = data.post;
      var live = p.status === "published";
      var form = h("form", { class: "card", oninput: function () { state.dirty = true; } });
      function field(name, label, hint, rows) {
        var props = { name: name, value: p[name] || "", maxlength: state.meta.blogLimits[name] };
        var input = rows ? h("textarea", Object.assign(props, { rows: rows })) :
          h("input", Object.assign(props, { type: "text", required: name === "title", readonly: name === "slug" && !!p.published_at }));
        form.appendChild(h("label", { class: "field" }, h("span", { class: "flabel" }, label), input,
          hint && h("span", { class: "hint" }, hint)));
        return input;
      }
      field("title", "Headline");
      field("slug", "Address under /blog/", p.published_at ? "Locked after first publication." : "Leave blank to use the headline.");
      var topic = h("select", { name: "topic" }, Object.keys(state.meta.blogTopics).map(function (key) {
        return h("option", { value: key, selected: key === p.topic }, state.meta.blogTopics[key]);
      }));
      form.appendChild(h("label", { class: "field" }, h("span", { class: "flabel" }, "Call to action"), topic));
      field("seo_title", "SEO title", "MA Medics is added automatically.");
      field("description", "Search description and card summary", "Up to 160 characters.", 3);
      field("tags", "Tags", "Up to 6, separated by commas. The first appears on the card.");
      field("keywords", "Search phrases", "Up to 12, separated by commas.");
      var body = field("body", "Article", "Separate paragraphs and ## headings with a blank line. Use - for bullets, **bold** and [link text](/stock). HTML displays as text.", 24);
      var count = h("span", { class: "muted" });
      function recount() {
        var text = body.value.replace(/\[([^\]\n]+)\]\([^)\n]*\)/g, "$1");
        count.textContent = (text.match(/[\p{L}\p{N}_]+(?:['’-][\p{L}\p{N}_]+)*/gu) || []).length + " words";
      }
      body.addEventListener("input", recount);
      recount();
      var draft = h("button", { type: "submit", value: "draft", class: "btn" }, live ? "Unpublish to draft" : "Save draft");
      var publish = h("button", { type: "submit", value: "published", class: "btn btn-primary" }, live ? "Update website" : "Publish");
      form.appendChild(h("div", { class: "btn-line" }, draft, publish, count));
      form.addEventListener("submit", function (e) {
        e.preventDefault();
        if (!e.submitter) return;
        var status = e.submitter.value;
        if (live && status === "draft" && !confirm("Remove this article from the public website and save it as a draft?")) return;
        var payload = Object.fromEntries(new FormData(form));
        payload.status = status;
        payload.updated_at = p.updated_at;
        draft.disabled = publish.disabled = true;
        api(creating ? "POST" : "PUT", creating ? "posts" : "posts/" + id, payload).then(function () {
          pollStatus();
          toast(status === "published" || live ? "Website update queued." : "Draft saved.");
          if (form.isConnected) {
            state.dirty = false;
            location.hash = "#/posts";
          }
        }).catch(function (err) { toast(err.message, "error"); draft.disabled = publish.disabled = false; });
      });
      clear(app).appendChild(h("div", { class: "page" }, h("a", { class: "back", href: "#/posts" }, "All posts"),
        h("h1", null, creating ? "New blog post" : "Edit blog post"), form));
    }).catch(function (e) { toast(e.message, "error"); });
  }

  /* ------------------------------------------------------------ product list */
  function showList() {
    state.product = null;
    clear(app).appendChild(h("div", { class: "page" }, h("p", { class: "muted", text: "Loading products..." })));
    api("GET", "products").then(function (d) { state.products = d.products; renderList(); })
      .catch(function (e) { toast(e.message, "error"); });
  }

  function renderList() {
    var m = state.meta;
    var counts = { all: state.products.length, published: 0, draft: 0, sold: 0 };
    state.products.forEach(function (p) {
      counts[p.status] = (counts[p.status] || 0) + 1;
      if (p.availability === "sold") counts.sold++;
    });
    var tabs = h("div", { class: "tabs", role: "tablist" }, [["all", "All"], ["published", "Published"], ["draft", "Drafts"], ["sold", "Sold"]].map(function (t) {
      return h("button", { type: "button", role: "tab", class: "tab" + (state.filter === t[0] ? " is-active" : ""), "aria-selected": String(state.filter === t[0]),
        onclick: function () { state.filter = t[0]; renderList(); } }, t[1] + " ", h("span", { class: "count", text: counts[t[0]] || 0 }));
    }));
    var search = h("input", { type: "search", placeholder: "Search products", value: state.query, class: "search",
      oninput: function () { state.query = search.value; drawRows(); } });
    var list = h("div", { class: "plist" });
    function drawRows() {
      clear(list);
      var q = state.query.trim().toLowerCase();
      var rows = state.products.filter(function (p) {
        if (state.filter === "sold" && p.availability !== "sold") return false;
        if ((state.filter === "published" || state.filter === "draft") && p.status !== state.filter) return false;
        return !q || p.title.toLowerCase().indexOf(q) !== -1;
      });
      if (!rows.length) {
        list.appendChild(h("div", { class: "empty" },
          h("h3", { text: state.products.length ? "No products match" : "No products yet" }),
          h("p", { text: state.products.length ? "Try another filter or search." : "Add your first machine, probe or scanner. It stays a draft until you publish it." }),
          state.products.length ? null : h("button", { class: "btn btn-primary", type: "button", text: "Add product", onclick: newProduct })));
        return;
      }
      rows.forEach(function (p) {
        var price = h("div", { class: "pr-price" }, p.price ? h("strong", { text: money(p.price) }) : h("span", { class: "muted", text: "Price on request" }),
          p.promo ? h("s", { text: money(p.compare_price) }) : null);
        list.appendChild(h("article", { class: "prow" },
          h("a", { class: "pr-thumb", href: "#/products/" + p.id, "aria-label": "Edit " + p.title },
            p.thumb ? h("img", { src: p.thumb, alt: "", loading: "lazy" }) : h("span", { text: "No picture" })),
          h("div", { class: "pr-main" },
            h("a", { class: "pr-title", href: "#/products/" + p.id, text: p.title }),
            h("div", { class: "pr-meta" },
              h("span", { class: "badge badge-" + p.status, text: p.status === "published" ? "Published" : "Draft" }),
              p.availability !== "in_stock" ? h("span", { class: "badge badge-" + p.availability, text: m.availability[p.availability] }) : null,
              p.promo ? h("span", { class: "badge badge-sale", text: "Promotion" }) : null,
              p.featured ? h("span", { class: "badge badge-feat", text: "Featured" }) : null,
              h("span", { text: m.categories[p.category] + " · " + m.conditions[p.condition] }),
              h("span", { class: "muted", text: p.images + " pictures, " + p.videos + " videos" }))),
          price,
          h("div", { class: "pr-date muted", text: "Updated " + fmtDate(p.updated_at) }),
          h("div", { class: "pr-actions" },
            h("a", { class: "btn btn-small", href: "#/products/" + p.id, text: "Edit" }),
            p.status === "published" ? h("a", { class: "btn btn-small btn-quiet", href: siteUrl("/stock/" + p.slug), target: "_blank", rel: "noopener", text: "View" }) : null,
            h("button", { class: "btn btn-small btn-quiet", type: "button", text: "Duplicate", onclick: function () {
              api("POST", "products/" + p.id + "/duplicate", {}).then(function (d) { toast("Copy created as a draft (pictures are not copied)."); location.hash = "#/products/" + d.product.id; })
                .catch(function (e) { toast(e.message, "error"); });
            } }))));
      });
    }
    clear(app).appendChild(h("div", { class: "page" },
      h("div", { class: "page-head" },
        h("div", null, h("h1", { text: "Stock" }),
          h("p", { class: "muted", text: "Products you publish appear on mamedics.com/stock, with their own page, Google product data and a WhatsApp button." })),
        h("button", { class: "btn btn-primary", type: "button", text: "+ Add product", onclick: newProduct })),
      h("div", { class: "list-tools" }, tabs, search),
      list));
    drawRows();
  }

  function newProduct() {
    var m = state.meta;
    var title = h("input", { type: "text", required: true, maxlength: m.limits.title, placeholder: "e.g. Mindray DC-70 Color Doppler Ultrasound Machine" });
    var cat = h("select", null, Object.keys(m.categories).map(function (k) { return h("option", { value: k, text: m.categories[k] }); }));
    var err = h("p", { class: "form-error", hidden: true });
    var dlg = h("dialog", { class: "modal" },
      h("form", { method: "dialog", onsubmit: function (e) {
        e.preventDefault();
        api("POST", "products", { title: title.value, category: cat.value }).then(function (d) {
          dlg.close(); dlg.remove(); location.hash = "#/products/" + d.product.id;
        }).catch(function (e2) { err.textContent = e2.message; err.hidden = false; });
      } },
        h("h2", { text: "Add a product" }),
        h("p", { class: "muted", text: "Use the full name buyers search for: brand, model and type. You can change it later." }),
        err,
        h("label", null, "Product title", title),
        h("label", null, "Category", cat),
        h("div", { class: "modal-actions" },
          h("button", { class: "btn btn-quiet", type: "button", text: "Cancel", onclick: function () { dlg.close(); dlg.remove(); } }),
          h("button", { class: "btn btn-primary", type: "submit", text: "Create draft" }))));
    document.body.appendChild(dlg);
    dlg.showModal();
    title.focus();
  }

  /* ------------------------------------------------------------ editor */
  var SPEC_PRESETS = {
    machine: ["Type", "Display", "Probes included", "Imaging modes", "Applications", "Software and presets", "Connectivity", "Battery", "Year of manufacture", "Weight"],
    probe: ["Probe type", "Compatible systems", "Frequency range", "Connector", "Applications", "Condition notes"],
    wireless: ["Probe type", "Frequency", "Imaging modes", "Compatible devices", "Connectivity", "Battery life", "Weight", "In the box"],
    accessory: ["Type", "Compatible with", "Condition notes"]
  };

  function openEditor(id) {
    clear(app).appendChild(h("div", { class: "page" }, h("p", { class: "muted", text: "Loading product..." })));
    api("GET", "products/" + id).then(function (d) {
      state.product = d.product; state.productUrl = d.url; state.dirty = false;
      renderEditor();
    }).catch(function (e) { toast(e.message, "error"); location.hash = "#/products"; });
  }

  function renderEditor() {
    var p = state.product, m = state.meta, L = m.limits;
    var fields = {};
    function markDirty() { state.dirty = true; saveBtn.disabled = false; dirtyNote.hidden = false; refreshPreview(); }
    function input(name, attrs) {
      var el = h(attrs && attrs.multiline ? "textarea" : "input", Object.assign({ type: attrs && attrs.type || "text", value: p[name] === null || p[name] === undefined ? "" : p[name], maxlength: L[name] || null, oninput: markDirty, onchange: markDirty }, attrs || {}));
      if (attrs && attrs.multiline) { el.removeAttribute("multiline"); el.removeAttribute("type"); el.value = p[name] || ""; }
      fields[name] = el;
      return el;
    }
    function select(name, options) {
      var el = h("select", { onchange: markDirty }, Object.keys(options).map(function (k) { return h("option", { value: k, text: options[k] }); }));
      el.value = p[name];
      fields[name] = el;
      return el;
    }
    function check(name, label, hint) {
      var el = h("input", { type: "checkbox", checked: !!p[name], onchange: markDirty });
      fields[name] = el;
      return h("label", { class: "check" }, el, h("span", null, h("strong", { text: label }), hint ? h("small", { text: hint }) : null));
    }
    function field(label, el, hint, counter) {
      var c = null;
      if (counter) {
        c = h("small", { class: "counter" });
        var upd = function () { var n = el.value.length; c.textContent = n + " / " + counter.max + (counter.ideal ? " (best under " + counter.ideal + ")" : ""); c.classList.toggle("warn", !!counter.ideal && n > counter.ideal); };
        el.addEventListener("input", upd); upd();
      }
      return h("label", { class: "field" }, h("span", { class: "flabel" }, label, c), el, hint ? h("small", { class: "hint", text: hint }) : null);
    }
    function card(title, sub) {
      var body = Array.prototype.slice.call(arguments, 2);
      return h("section", { class: "card" }, h("header", null, h("h2", { text: title }), sub ? h("p", { class: "muted", text: sub }) : null), body);
    }

    /* Basics */
    var titleEl = input("title", { required: true });
    var slugEl = input("slug", { disabled: !!p.ever_published, pattern: "[a-z0-9-]+" });
    titleEl.addEventListener("input", function () { if (!p.ever_published && slugEl.dataset.auto !== "0") slugEl.value = slugify(titleEl.value); });
    slugEl.addEventListener("input", function () { slugEl.dataset.auto = "0"; });
    var basics = card("Basics", null,
      field("Product title", titleEl, "Brand, model and type, e.g. \"SonoScape S2 Portable Color Doppler Ultrasound Machine\". Shown as the page heading.", { max: L.title }),
      h("div", { class: "row3" }, field("Category", select("category", m.categories)), field("Condition", select("condition", m.conditions)), field("Suitable for", select("application", m.applications))),
      h("div", { class: "row3" }, field("Brand", input("brand", { placeholder: "e.g. Mindray" })), field("Model", input("model", { placeholder: "e.g. DC-70" })), field("Reference / SKU (optional)", input("sku", { placeholder: "e.g. MA-1024" }))),
      h("div", { class: "row2" }, field("Availability", select("availability", m.availability)), field("Warranty", input("warranty", { placeholder: "e.g. 6 months parts and service warranty" }))),
      field("Web address", h("div", { class: "slug" }, h("span", { class: "muted", text: "mamedics.com/stock/" }), slugEl),
        p.ever_published ? "Locked: this page is already published and may be shared or indexed." : "Created from the title. It cannot change after the product is first published."));

    /* Pricing */
    var promoBox = h("div", { class: "promo" });
    var priceEl = input("price", { type: "number", min: 0, step: 1, inputmode: "numeric", placeholder: "e.g. 1250000" });
    var compareEl = input("compare_price", { type: "number", min: 0, step: 1, inputmode: "numeric", placeholder: "e.g. 1400000" });
    var showCompare = check("show_compare", "Show a cut-off price (promotion)", "Shows the original price crossed out next to the selling price, with the saving.");
    var pricePreview = h("div", { class: "price-preview", "aria-live": "polite" });
    promoBox.append(
      h("div", { class: "row3" }, field("Original price (PKR), shown crossed out", compareEl), field("Promotion label (optional)", input("promo_label", { placeholder: "e.g. Eid Offer" })), field("Promotion ends (optional)", input("promo_ends", { type: "date" }))));
    function syncPromo() { promoBox.hidden = !fields.show_compare.checked; }
    fields.show_compare.addEventListener("change", syncPromo); syncPromo();
    var pricing = card("Price", "Prices are shown in PKR. Leave the price empty to show \"Price on request\".",
      h("div", { class: "row2" }, field("Selling price (PKR)", priceEl), field("Price note (optional)", input("price_note", { placeholder: "e.g. Includes convex and linear probes" }))),
      showCompare, promoBox, pricePreview);

    /* Pictures */
    var imgGrid = h("div", { class: "media-grid" });
    var imgInput = h("input", { type: "file", accept: "image/jpeg,image/png,image/webp", multiple: true, hidden: true, onchange: function () { uploadImages(imgInput.files); imgInput.value = ""; } });
    var drop = h("div", { class: "dropzone", tabindex: "0", role: "button", onclick: function () { imgInput.click(); },
      onkeydown: function (e) { if (e.key === "Enter" || e.key === " ") { e.preventDefault(); imgInput.click(); } } },
      h("strong", { text: "Drop pictures here or click to upload" }),
      h("small", { text: "JPG, PNG or WebP up to " + m.maxImageMB + " MB each. The first picture is the thumbnail. Use clear photos on a plain background, at least 1200 pixels wide." }), imgInput);
    ["dragenter", "dragover"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.add("is-over"); }); });
    ["dragleave", "drop"].forEach(function (ev) { drop.addEventListener(ev, function (e) { e.preventDefault(); drop.classList.remove("is-over"); }); });
    drop.addEventListener("drop", function (e) { if (e.dataTransfer && e.dataTransfer.files.length) uploadImages(e.dataTransfer.files); });
    function drawImages() {
      clear(imgGrid);
      p.images.forEach(function (img, i) {
        var alt = h("input", { type: "text", value: img.alt || "", maxlength: L.alt, placeholder: "Automatic from the title", "aria-label": "Picture description", oninput: function () { img.alt = alt.value; markDirty(); } });
        var src = m.mediaUrl + (img.files["480"] || img.files[Object.keys(img.files)[0]]);
        imgGrid.appendChild(h("figure", { class: "media-item" + (i === 0 ? " is-main" : "") },
          h("div", { class: "media-img" }, h("img", { src: src, alt: "" }), i === 0 ? h("span", { class: "main-flag", text: "Thumbnail" }) : null),
          h("label", { class: "field small" }, h("span", { class: "flabel", text: "Picture description (for Google Images)" }), alt),
          h("div", { class: "media-actions" },
            i > 0 ? h("button", { type: "button", class: "btn btn-small btn-quiet", text: "Make thumbnail", onclick: function () { p.images.splice(i, 1); p.images.unshift(img); markDirty(); drawImages(); } }) : null,
            h("button", { type: "button", class: "btn btn-icon", title: "Move left", "aria-label": "Move left", disabled: i === 0, text: "←", onclick: function () { move(p.images, i, -1); drawImages(); } }),
            h("button", { type: "button", class: "btn btn-icon", title: "Move right", "aria-label": "Move right", disabled: i === p.images.length - 1, text: "→", onclick: function () { move(p.images, i, 1); drawImages(); } }),
            h("button", { type: "button", class: "btn btn-icon btn-danger", title: "Delete picture", "aria-label": "Delete picture", text: "×", onclick: function () {
              if (!confirm("Delete this picture?")) return;
              api("DELETE", "products/" + p.id + "/images/" + img.id).then(function () { p.images.splice(p.images.indexOf(img), 1); drawImages(); refreshPreview(); toast("Picture deleted."); pollStatus(); })
                .catch(function (e) { toast(e.message, "error"); });
            } }))));
      });
    }
    function move(list, i, d) { var it = list.splice(i, 1)[0]; list.splice(i + d, 0, it); markDirty(); }
    function uploadImages(files) {
      Array.prototype.reduce.call(files, function (chain, file) {
        return chain.then(function () {
          var bar = progressItem(imgGrid, file.name);
          state.uploads++;
          return upload("products/" + p.id + "/images", file, bar.set).then(function (d) {
            p.images.push(d.image); bar.done(); drawImages(); refreshPreview(); pollStatus();
          }).catch(function (e) { bar.fail(e.message); toast(file.name + ": " + e.message, "error"); })
            .finally(function () { state.uploads--; });
        });
      }, Promise.resolve());
    }
    var pictures = card("Pictures", "Real photos of the actual item sell best and appear in Google Images.", drop, imgGrid);

    /* Videos */
    var vidList = h("div", { class: "video-list" });
    var vidInput = h("input", { type: "file", accept: "video/mp4,video/webm,video/quicktime", hidden: true, onchange: function () { if (vidInput.files[0]) uploadVideo(vidInput.files[0]); vidInput.value = ""; } });
    var ytUrl = h("input", { type: "url", placeholder: "https://www.youtube.com/watch?v=..." });
    var ytTitle = h("input", { type: "text", placeholder: "Video title, e.g. Mindray DC-70 demo scan", maxlength: L.video_title });
    function drawVideos() {
      clear(vidList);
      if (!p.videos.length) vidList.appendChild(h("p", { class: "muted", text: "No videos yet. A short demo of the machine working builds trust and helps the page rank." }));
      p.videos.forEach(function (v) {
        var t = h("input", { type: "text", value: v.title || "", maxlength: L.video_title, placeholder: "Video title", "aria-label": "Video title", oninput: function () { v.title = t.value; markDirty(); } });
        var poster = v.poster ? m.mediaUrl + (v.poster.files["480"] || v.poster.files[Object.keys(v.poster.files)[0]]) : null;
        var preview = v.kind === "youtube" ? h("img", { src: "https://i.ytimg.com/vi/" + v.youtube_id + "/mqdefault.jpg", alt: "" }) :
          h("video", { src: m.mediaUrl + v.file, controls: true, preload: "metadata", poster: poster });
        var coverBtn = v.kind === "file" ? h("button", { type: "button", class: "btn btn-small btn-quiet", text: v.poster ? "Retake cover from video" : "Create cover picture", onclick: function () {
          coverBtn.disabled = true;
          makeCover(v, m.mediaUrl + v.file).finally(function () { coverBtn.disabled = false; });
        } }) : null;
        vidList.appendChild(h("div", { class: "video-item" }, h("div", { class: "video-prev" }, preview),
          h("div", { class: "video-info" }, h("span", { class: "badge", text: v.kind === "youtube" ? "YouTube" : "Uploaded " + (v.size ? (v.size / 1048576).toFixed(1) + " MB" : "") }), t, coverBtn),
          h("button", { type: "button", class: "btn btn-icon btn-danger", "aria-label": "Delete video", title: "Delete video", text: "×", onclick: function () {
            if (!confirm("Delete this video?")) return;
            api("DELETE", "products/" + p.id + "/videos/" + v.id).then(function () { p.videos.splice(p.videos.indexOf(v), 1); drawVideos(); toast("Video deleted."); pollStatus(); })
              .catch(function (e) { toast(e.message, "error"); });
          } })));
      });
    }
    function uploadVideo(file) {
      var bar = progressItem(vidList, file.name);
      state.uploads++;
      var local = URL.createObjectURL(file);
      upload("products/" + p.id + "/videos", file, bar.set).then(function (d) {
        p.videos.push(d.video); drawVideos(); pollStatus(); toast("Video uploaded. Add a title, then save.");
        return makeCover(d.video, local);
      }).finally(function () { URL.revokeObjectURL(local); })
        .catch(function (e) { bar.fail(e.message); toast(e.message, "error"); })
        .finally(function () { state.uploads--; });
    }
    function makeCover(v, src) {
      return captureFrame(src).then(function (blob) {
        return upload("products/" + p.id + "/videos/" + v.id + "/poster", new File([blob], "cover.jpg", { type: "image/jpeg" }));
      }).then(function (d) { v.poster = d.poster; drawVideos(); pollStatus(); toast("Cover picture created for the video."); })
        .catch(function (e) { toast(e.message, "error"); });
    }
    var videos = card("Videos", "Upload a short MP4 (up to " + m.maxVideoMB + " MB) or add a YouTube link. YouTube is best for long videos.",
      vidList,
      h("div", { class: "video-add" },
        h("button", { type: "button", class: "btn", text: "Upload video file", onclick: function () { vidInput.click(); } }), vidInput,
        h("span", { class: "muted", text: "or" }), ytUrl, ytTitle,
        h("button", { type: "button", class: "btn", text: "Add YouTube video", onclick: function () {
          api("POST", "products/" + p.id + "/videos", { url: ytUrl.value, title: ytTitle.value }).then(function (d) {
            p.videos.push(d.video); ytUrl.value = ""; ytTitle.value = ""; drawVideos(); pollStatus();
          }).catch(function (e) { toast(e.message, "error"); });
        } })));

    /* Description */
    var description = card("Description", "Write for buyers first. Mention the applications, what is included and why this item is a good choice.",
      field("Short summary (shown on product cards and in search results)", input("summary", { multiline: true, rows: 2 }), "One or two sentences, at least 40 characters.", { max: L.summary }),
      field("Full description", input("description", { multiline: true, rows: 12 }),
        "An empty line starts a new paragraph. Use ## for a subheading, - for bullets and **double stars** for bold. To link an existing PDF, put [Download brochure](/media/products/file.pdf) on its own line. At least 150 characters.", { max: L.description }));

    /* Highlights */
    var hlBox = h("div", { class: "rows" });
    var highlights = card("Key highlights", "Up to 6 short selling points shown next to the price, e.g. \"Two probes included\".", hlBox,
      h("button", { type: "button", class: "btn btn-small", text: "+ Add highlight", onclick: function () { p.highlights.push(""); drawHighlights(true); } }));
    function drawHighlights(focus) {
      clear(hlBox);
      p.highlights.forEach(function (text, i) {
        var el = h("input", { type: "text", value: text, maxlength: L.highlight, "aria-label": "Highlight " + (i + 1), oninput: function () { p.highlights[i] = el.value; markDirty(); } });
        hlBox.appendChild(h("div", { class: "row-line" }, el, removeBtn(function () { p.highlights.splice(i, 1); markDirty(); drawHighlights(); })));
        if (focus && i === p.highlights.length - 1) setTimeout(function () { el.focus(); });
      });
    }

    /* Specifications */
    var specBox = h("div", { class: "rows" });
    var specs = card("Specifications", "Shown as a table on the product page and sent to Google as product properties.", specBox,
      h("div", { class: "btn-line" },
        h("button", { type: "button", class: "btn btn-small", text: "+ Add specification", onclick: function () { p.specs.push({ label: "", value: "" }); drawSpecs(true); } }),
        h("button", { type: "button", class: "btn btn-small btn-quiet", text: "Add common fields for this category", onclick: function () {
          var have = p.specs.map(function (s) { return s.label.toLowerCase(); });
          (SPEC_PRESETS[fields.category.value] || []).forEach(function (l) { if (have.indexOf(l.toLowerCase()) === -1) p.specs.push({ label: l, value: "" }); });
          drawSpecs(); markDirty();
        } })));
    function drawSpecs(focus) {
      clear(specBox);
      p.specs.forEach(function (s, i) {
        var l = h("input", { type: "text", value: s.label, placeholder: "e.g. Probes included", maxlength: L.spec_label, "aria-label": "Specification name", oninput: function () { s.label = l.value; markDirty(); } });
        var v = h("input", { type: "text", value: s.value, placeholder: "e.g. Convex C5-2 and linear L12-4", maxlength: L.spec_value, "aria-label": "Specification value", oninput: function () { s.value = v.value; markDirty(); } });
        specBox.appendChild(h("div", { class: "row-line spec" }, l, v,
          h("button", { type: "button", class: "btn btn-icon", "aria-label": "Move up", disabled: i === 0, text: "↑", onclick: function () { move(p.specs, i, -1); drawSpecs(); } }),
          removeBtn(function () { p.specs.splice(i, 1); markDirty(); drawSpecs(); })));
        if (focus && i === p.specs.length - 1) setTimeout(function () { l.focus(); });
      });
      if (!p.specs.length) specBox.appendChild(h("p", { class: "muted", text: "Empty rows are ignored when you save." }));
    }

    /* FAQs */
    var faqBox = h("div", { class: "rows" });
    var faqs = card("Questions and answers", "Questions about price, condition, warranty, delivery and buying are added automatically. Add questions specific to this product.", faqBox,
      h("button", { type: "button", class: "btn btn-small", text: "+ Add question", onclick: function () { p.faqs.push({ q: "", a: "" }); drawFaqs(true); } }));
    function drawFaqs(focus) {
      clear(faqBox);
      p.faqs.forEach(function (f, i) {
        var q = h("input", { type: "text", value: f.q, placeholder: "Question, e.g. Does it include a printer?", maxlength: L.faq_q, "aria-label": "Question", oninput: function () { f.q = q.value; markDirty(); } });
        var a = h("textarea", { rows: 2, placeholder: "Answer", maxlength: L.faq_a, "aria-label": "Answer", oninput: function () { f.a = a.value; markDirty(); } });
        a.value = f.a;
        faqBox.appendChild(h("div", { class: "faq-edit" }, h("div", { class: "row-line" }, q, removeBtn(function () { p.faqs.splice(i, 1); markDirty(); drawFaqs(); })), a));
        if (focus && i === p.faqs.length - 1) setTimeout(function () { q.focus(); });
      });
    }
    function removeBtn(fn) { return h("button", { type: "button", class: "btn btn-icon btn-danger", "aria-label": "Remove", title: "Remove", text: "×", onclick: fn }); }

    /* SEO */
    var kwEl = h("textarea", { rows: 8, oninput: function () { markDirty(); kwCount(); } });
    kwEl.value = (p.keywords || []).join("\n");
    var kwInfo = h("small", { class: "counter" });
    function kwList() { return kwEl.value.split(/\n|,/).map(function (s) { return s.trim(); }).filter(Boolean); }
    function kwCount() { kwInfo.textContent = kwList().length + " / " + m.maxKeywords; }
    kwCount();
    var seoTitle = input("seo_title", { placeholder: "Automatic from model and price availability" });
    var seoDesc = input("seo_description", { multiline: true, rows: 3, placeholder: "Automatic: built from the condition, price and summary" });
    var seo = card("Search engines (Google, Bing, AI assistants)", "Titles and descriptions are automatic unless you edit them. Only promise a price when you publish one.",
      field("Search title", seoTitle, "Leave empty for the automatic title.", { max: L.seo_title, ideal: 50 }),
      field("Search description", seoDesc, "Leave empty for the automatic description.", { max: L.seo_description, ideal: 158 }),
      h("label", { class: "field" }, h("span", { class: "flabel" }, "Stock search terms (one per line)", kwInfo), kwEl,
        h("small", { class: "hint", text: "Optional. Add alternate model names and common spellings for the stock search. No minimum." })),
      h("button", { type: "button", class: "btn btn-small", text: "Suggest keywords", onclick: function () {
        api("POST", "keywords", collect()).then(function (d) {
          var have = kwList(), lower = have.map(function (k) { return k.toLowerCase(); });
          d.keywords.forEach(function (k) { if (lower.indexOf(k.toLowerCase()) === -1 && have.length < m.maxKeywords) { have.push(k); lower.push(k.toLowerCase()); } });
          kwEl.value = have.join("\n"); kwCount(); markDirty(); toast("Keywords suggested. Remove any that do not fit.");
        }).catch(function (e) { toast(e.message, "error"); });
      } }));

    /* Side panel */
    var statusSel = h("select", { onchange: markDirty }, h("option", { value: "draft", text: "Draft (hidden from the website)" }), h("option", { value: "published", text: "Published (live on the website)" }));
    statusSel.value = p.status; fields.status = statusSel;
    var saveBtn = h("button", { class: "btn btn-primary btn-block", type: "button", text: "Save", disabled: true, onclick: save });
    var dirtyNote = h("p", { class: "dirty-note", text: "Unsaved changes", hidden: true });
    var errBox = h("div", { class: "errors", role: "alert", hidden: true });
    var serp = h("div", { class: "serp" });
    var waPrev = h("pre", { class: "wa-preview" });
    var checklist = h("ul", { class: "seo-check" });
    var viewLink = h("a", { class: "btn btn-block btn-quiet", target: "_blank", rel: "noopener", text: "View on website" });
    var side = h("aside", { class: "side" },
      h("section", { class: "card sticky" },
        field("Status", statusSel),
        check("featured", "Featured", "Show first, and on the home page."),
        errBox, saveBtn, dirtyNote, viewLink,
        h("p", { class: "muted small", text: "Created " + fmtDate(p.created_at) + (p.published_at ? ". First published " + fmtDate(p.published_at) : "") + "." }),
        h("button", { class: "btn btn-block btn-danger-quiet", type: "button", text: "Delete product", onclick: remove })),
      h("section", { class: "card" }, h("h2", { text: "Readiness" }), checklist),
      h("section", { class: "card" }, h("h2", { text: "Google preview" }), serp),
      h("section", { class: "card" }, h("h2", { text: "WhatsApp message" }), h("p", { class: "muted small", text: "Sent when a visitor taps the WhatsApp button:" }), waPrev));

    function collect() {
      var out = {};
      ["title", "slug", "brand", "model", "sku", "warranty", "price_note", "promo_label", "seo_title", "seo_description", "summary", "description", "price", "compare_price", "promo_ends", "category", "condition", "application", "availability", "status"].forEach(function (k) { out[k] = fields[k].value; });
      out.show_compare = fields.show_compare.checked;
      out.featured = fields.featured.checked;
      out.highlights = p.highlights.filter(function (x) { return x.trim(); });
      out.specs = p.specs;
      out.faqs = p.faqs;
      out.keywords = kwList();
      out.images = p.images.map(function (i) { return { id: i.id, alt: i.alt }; });
      out.videos = p.videos.map(function (v) { return { id: v.id, title: v.title }; });
      return out;
    }

    function refreshPreview() {
      var d = collect();
      var price = Number(d.price) || 0, compare = Number(d.compare_price) || 0;
      clear(pricePreview);
      if (price) {
        pricePreview.append(h("span", { class: "muted", text: "Shown as: " }), h("strong", { text: money(price) }));
        if (d.show_compare && compare > price) pricePreview.append(" ", h("s", { text: money(compare) }), h("span", { class: "save", text: " Save " + money(compare - price) + " (" + Math.round((compare - price) * 100 / compare) + "%)" }));
        else if (d.show_compare) pricePreview.append(h("span", { class: "warn", text: " The original price must be higher than the selling price." }));
      } else pricePreview.append(h("span", { class: "muted", text: "Shown as: Price on request" }));

      var cond = m.conditions[d.condition];
      var suffix = price && d.availability !== "sold" ? " Price in Pakistan" : " in Pakistan";
      var title = d.seo_title || [d.title + suffix, d.title + " in Pakistan", d.title].filter(function (t) { return t.length <= 50; })[0] || d.title;
      var desc = d.seo_description || (d.title + " (" + cond.toLowerCase() + ") available in Pakistan" + (price && d.availability !== "sold" ? " for " + money(price) : "") + ". " + d.summary);
      if (!d.seo_description && d.availability === "sold") desc = d.title + " (" + cond.toLowerCase() + "), recently sold by MA Medics. Ask for similar stock in Pakistan. " + d.summary;
      if (desc.length > 158) desc = desc.slice(0, 155).replace(/\s+\S*$/, "") + "...";
      clear(serp).append(h("small", { text: "mamedics.com › stock › " + (d.slug || "...") }),
        h("strong", { text: title + " | MA Medics" }), h("p", { text: desc }));

      var lines = ["Hello MA Medics, I am interested in this product:", "", "*" + d.title + "*",
        [cond, [d.brand, d.model].filter(Boolean).join(" ")].filter(Boolean).join(" | ")];
      if (price && d.availability !== "sold") lines.push("Price: " + money(price) + (d.show_compare && compare > price ? " (was " + money(compare) + ")" : ""));
      if (d.sku) lines.push("Ref: " + d.sku);
      lines.push("https://mamedics.com/stock/" + (d.slug || ""), "", "Please share availability, delivery and warranty details.");
      waPrev.textContent = lines.join("\n");

      var checks = [
        [p.images.length > 0, "At least one picture (thumbnail)"],
        [p.images.length >= 3, "Three or more pictures"],
        [p.videos.length > 0, "A video"],
        [!!price, "Price entered"],
        [d.summary.trim().length >= 40, "Summary of 40+ characters"],
        [d.description.replace(/\s+/g, " ").trim().length >= 150, "Description of 150+ characters"],
        [d.description.replace(/\s+/g, " ").trim().length >= 600, "Detailed description (600+ characters)"],
        [d.specs.filter(function (s) { return s.label && s.value; }).length >= 4, "Four or more specifications"],
        [!!(d.brand && d.model), "Brand and model"],
        [d.highlights.length >= 3, "Three or more highlights"]
      ];
      clear(checklist);
      checks.forEach(function (c) { checklist.appendChild(h("li", { class: c[0] ? "ok" : "todo", text: c[1] })); });
      var url = state.productUrl || siteUrl("/stock/" + p.slug);
      viewLink.href = url;
      viewLink.hidden = p.status !== "published";
    }

    function save() {
      saveBtn.disabled = true;
      errBox.hidden = true;
      api("PUT", "products/" + p.id, collect()).then(function (d) {
        state.product = p = d.product; state.productUrl = d.url; state.dirty = false;
        dirtyNote.hidden = true;
        slugEl.value = p.slug; slugEl.disabled = !!p.ever_published;
        toast(p.status === "published" ? "Saved. The website updates in about a minute." : "Saved as draft.");
        (d.warnings || []).forEach(function (w) { toast(w, "warn"); });
        refreshPreview();
        pollStatus();
      }).catch(function (e) {
        saveBtn.disabled = false;
        var errs = (e.data && e.data.errors) || [e.message];
        clear(errBox).append(h("strong", { text: "Not saved:" }), h("ul", null, errs.map(function (x) { return h("li", { text: x }); })));
        errBox.hidden = false;
        toast("Not saved: " + errs[0], "error");
      });
    }

    function remove() {
      if (!confirm("Delete \"" + p.title + "\" and all its pictures and videos? This cannot be undone." + (p.status === "published" ? " Its page will be removed from the website." : ""))) return;
      api("DELETE", "products/" + p.id).then(function () { state.dirty = false; toast("Product deleted."); location.hash = "#/products"; pollStatus(); })
        .catch(function (e) { toast(e.message, "error"); });
    }

    function progressItem(container, name) {
      var bar = h("span", { class: "bar" });
      var label = h("span", { text: "Uploading " + name });
      var el = h("div", { class: "progress" }, label, h("span", { class: "track" }, bar));
      container.appendChild(el);
      return {
        set: function (f) { bar.style.width = Math.round(f * 100) + "%"; if (f >= 1) label.textContent = "Processing " + name + "..."; },
        done: function () { el.remove(); },
        fail: function (msg) { el.classList.add("failed"); label.textContent = name + ": " + msg; setTimeout(function () { el.remove(); }, 8000); }
      };
    }

    clear(app).appendChild(h("div", { class: "page" },
      h("div", { class: "page-head" },
        h("div", null, h("a", { class: "back", href: "#/products", text: "← All products" }), h("h1", { text: p.title }))),
      h("div", { class: "editor" },
        h("div", { class: "main" }, basics, pricing, pictures, videos, description, highlights, specs, faqs, seo),
        side)));
    drawImages(); drawVideos(); drawHighlights(); drawSpecs(); drawFaqs(); refreshPreview();
  }

  function saveShortcut(e) {
    if ((e.metaKey || e.ctrlKey) && e.key === "s" && state.product) {
      e.preventDefault();
      var btn = document.querySelector(".side .btn-primary");
      if (btn && !btn.disabled) btn.click();
    }
  }

  /* ------------------------------------------------------------ boot */
  document.addEventListener("keydown", saveShortcut);
  api("GET", "session").then(start).catch(function () { showLogin(); });
})();
