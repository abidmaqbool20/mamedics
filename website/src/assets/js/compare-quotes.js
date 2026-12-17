(function () {
  "use strict";
  var tool = document.querySelector(".quote-tool");
  var row = tool.querySelector("template");
  var fields = [[], []];
  var totals = tool.querySelectorAll("[data-total]");
  var status = tool.querySelector('[role="status"]');
  var money = new Intl.NumberFormat("en-PK");
  var items = ["Machine package", "Extra probes", "Software", "Delivery and setup", "Tax and other costs"];

  items.forEach(function (label, index) {
    var copy = row.content.cloneNode(true);
    copy.querySelector("span").textContent = label;
    copy.querySelectorAll("input").forEach(function (input, column) {
      input.setAttribute("aria-label", "Quote " + (column ? "B" : "A") + ", " + label + " in PKR");
      if (index === 0) input.min = "1";
      fields[column].push(input);
    });
    row.before(copy);
  });

  function update() {
    var incomplete = false;
    var invalid = false;
    var amounts = fields.map(function (inputs, col) {
      var total = 0;
      var filled = 0;
      var error = false;
      inputs.forEach(function (input) {
        if (!input.validity.valid) error = true;
        else if (input.value !== "") {
          total += input.valueAsNumber;
          filled++;
        }
      });
      if (filled !== inputs.length) incomplete = true;
      if (error) invalid = true;
      totals[col].textContent = error ? "Check values" : filled ? "PKR " + money.format(total) : "Pending";
      return total;
    });
    var gap = amounts[0] - amounts[1];
    if (invalid) status.textContent = "Use whole rupees up to 999,999,999. Enter a positive package price and zero or more for each extra.";
    else if (incomplete) status.textContent = "Subtotals cover known costs only. Complete both columns to compare.";
    else if (!gap) status.textContent = "Both quotes have the same total.";
    else status.textContent = "Quote " + (gap < 0 ? "A" : "B") + " costs PKR " + money.format(Math.abs(gap)) + " less.";
  }

  tool.addEventListener("input", update);
  tool.querySelector("button").addEventListener("click", function () {
    tool.querySelectorAll("input").forEach(function (input) { input.value = ""; });
    update();
    fields[0][0].focus();
  });
  update();
  tool.hidden = false;
})();
