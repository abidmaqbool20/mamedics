// All questions and the general quote link remain available without scripts.
(function () {
  const controls = document.querySelector(".model-controls");
  const search = document.getElementById("model-search");
  const source = document.getElementById("model-source");
  const status = document.querySelector(".model-status");
  const first = document.getElementById("first-model");
  const second = document.getElementById("second-model");
  const link = document.querySelector("[data-model-quote]");
  const families = Array.from(document.querySelectorAll(".model-family"));
  const models = new Map();
  const normalize = value => value.toLowerCase().replace(/[^a-z0-9+]/g, "");

  function update() {
    if (second.value === first.value) second.value = "";
    for (const option of second.options) option.disabled = option.value === first.value;
    const names = [first.value, second.value].filter(Boolean);
    const entries = names.map(name => models.get(name));
    const fields = new URLSearchParams({ category: "Ultrasound Machine", product: names.join(" vs ") });
    if (entries.every(entry => entry.group === "vet-models")) {
      fields.set("category", "Veterinary Ultrasound Machine");
      fields.set("sector", "Veterinary");
    } else if (entries.every(entry => entry.wireless)) {
      fields.set("category", "Wireless Doppler");
    } else if (entries.some(entry => entry.group === "vet-models" || entry.wireless)) {
      fields.set("category", "Multiple items");
    }
    link.hash = "prefill=" + fields;
    document.querySelector("[data-question]").textContent = entries.map(entry => entry.question).join(" ");
  }

  for (const family of families) {
    const label = family.querySelector("summary").textContent.trim();
    const groups = [first, second].map(select => {
      const group = document.createElement("optgroup");
      group.label = label;
      select.append(group);
      return group;
    });
    for (const row of family.querySelectorAll(".model-entry")) {
      const name = row.querySelector("[data-model]").textContent;
      const question = row.querySelector("dd").textContent;
      models.set(name, { row, group: family.id, question, search: normalize(name + " " + label + " " + question),
        source: row.querySelector(".tag").textContent, wireless: row.hasAttribute("data-wireless") });
      for (const group of groups) group.append(new Option(name, name));
      const choose = document.createElement("a");
      choose.textContent = "Select";
      choose.href = "#shortlist";
      choose.setAttribute("aria-label", "Select " + name + " for a quote");
      choose.addEventListener("click", () => {
        first.value = name;
        second.value = "";
        update();
      });
      row.querySelector("dd").append(" ", choose);
    }
  }

  function filter() {
    const words = search.value.split(/\s+/).map(normalize).filter(Boolean);
    let count = 0;
    for (const entry of models.values()) {
      entry.row.hidden = (source.value && source.value !== entry.source) ||
        !words.every(word => entry.search.includes(word));
      if (!entry.row.hidden) count++;
    }
    for (const family of families) {
      family.hidden = !family.querySelector(".model-entry:not([hidden])");
      family.open = !family.hidden && (words.length > 0 || !!source.value || location.hash === "#" + family.id);
    }
    status.textContent = count ? count + " of " + models.size + " models" :
      "No matching model. Try a shorter name or clear the filters.";
  }
  function reset() {
    search.value = source.value = "";
    filter();
  }
  controls.querySelector("[data-reset]").addEventListener("click", () => { reset(); search.focus(); });
  search.addEventListener("input", filter);
  source.addEventListener("change", filter);
  controls.hidden = false;
  const picker = document.querySelector("[data-model-picker]");
  picker.hidden = false;
  picker.addEventListener("change", update);
  window.addEventListener("hashchange", () => {
    if (families.some(group => "#" + group.id === location.hash)) reset();
  });
  window.addEventListener("pageshow", update);
  filter();
  update();
})();
