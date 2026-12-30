// No provider calls or credentials. Rates are for exact provider/model pairs only.
const estimates = (() => {
  const byId = id => document.getElementById(id);
  const fx = byId("usdInr");
  const scenario = byId("outputScenario");
  const cap = byId("outputCap");
  const status = byId("estimateStatus");
  const body = byId("estimateBody");
  const prices = {
    "openai/gpt-4o-mini": ["GPT-4o mini", 0.15, 0.60, "o200k"],
    "anthropic/claude-sonnet-4-6": ["Claude Sonnet 4.6", 3, 15, "sonnet"],
    "gemini/gemini-3.5-flash-lite": ["Gemini 3.5 Flash-Lite", 0.30, 2.50, "generic"]
  };
  const manual = new Map();
  const rupees = new Intl.NumberFormat("en-IN", {
    style: "currency", currency: "INR", minimumFractionDigits: 4, maximumFractionDigits: 4
  });
  let providers, counts, currentRequest, models = [];

  function priceFields(row, entry) {
    const pair = manual.get(entry.id) || ["", ""];
    for (const [i, title] of ["Input", "Output"].entries()) {
      const input = document.createElement("input");
      input.type = "number";
      input.min = "0";
      input.max = "1000000";
      input.step = "any";
      input.placeholder = title;
      input.setAttribute("aria-label", entry.label + " " + title + " USD per million tokens");
      input.value = pair[i];
      input.oninput = () => {
        pair[i] = input.validity.valid ? input.value : "";
        manual.set(entry.id, pair);
        render();
      };
      row.append(input);
    }
  }

  function refreshModels() {
    if (!providers || !counts) return;
    const selected = byId("providerSelect").value;
    const typed = byId("modelInput").value.trim();
    const pairs = Object.entries(providers).map(([provider, cfg]) => [provider, cfg.model]);
    if (typed && typed !== providers[selected].model) {
      if (selected === "custom") pairs.find(([p]) => p === selected)[1] = typed;
      else pairs.push([selected, typed]);
    }
    models = pairs.map(([provider, model]) => {
      const id = provider + "/" + model;
      const [label, input, output, method] = prices[id] || [
        (provider === "custom" ? "Custom · " : provider + " · ") + model, null, null, "generic"
      ];
      return {id, label, rates: input == null ? null : [input, output],
        tokens: counts[method] || counts.generic, selected: provider === selected && model === typed};
    });
    const rates = byId("modelRates");
    rates.replaceChildren();
    for (const entry of models) {
      const row = document.createElement("div");
      row.title = entry.id;
      const name = document.createElement("span");
      name.textContent = entry.label;
      row.append(name);
      if (entry.rates) {
        for (const [i, title] of ["in", "out"].entries()) {
          const rate = document.createElement("span");
          rate.textContent = "$" + entry.rates[i].toFixed(2) + " " + title;
          row.append(rate);
        }
      } else priceFields(row, entry);
      rates.append(row);
    }
    render();
  }

  function render() {
    if (!counts) return;
    const rows = byId("estimateRows");
    rows.replaceChildren();
    const limit = cap.validity.valid ? cap.valueAsNumber : null;
    const useCap = scenario.value === "cap";
    const validFx = fx.validity.valid;
    let clipped = false;
    for (const entry of models) {
      const row = rows.insertRow();
      if (entry.selected) row.className = "chosen";
      const name = document.createElement("th");
      name.scope = "row";
      name.title = entry.id;
      name.textContent = entry.label;
      row.append(name);
      const input = entry.tokens.input;
      const output = limit == null ? null : useCap ? limit : Math.min(limit, entry.tokens.output);
      if (limit != null && entry.tokens.output > limit) clipped = true;
      for (const n of [input, output, output == null ? null : input + output]) {
        row.insertCell().textContent = n?.toLocaleString("en-IN") ?? "—";
      }
      const cell = row.insertCell();
      const rates = entry.rates || manual.get(entry.id);
      if (!rates || rates.includes("")) {
        const button = document.createElement("button");
        button.type = "button";
        button.className = "source-link";
        button.textContent = "Set rates";
        button.setAttribute("aria-label", "Set rates for " + entry.label);
        button.onclick = () => {
          byId("rateDetails").open = true;
          byId("modelRates").children[row.sectionRowIndex].querySelector("input").focus();
        };
        cell.append(button);
      } else if (validFx && output != null) {
        const cost = (input * rates[0] + output * rates[1]) * fx.valueAsNumber / 1e6;
        cell.textContent = cost > 0 && cost < 0.0001 ? "<₹0.0001" : rupees.format(cost);
      } else cell.textContent = "—";
    }
    byId("estimateNote").textContent = !validFx ? "Enter a positive ₹ per USD rate up to 1,00,000."
      : limit == null ? "Set a valid output limit in Extract (128–8,192)."
      : clipped ? "Sample output exceeds the limit. A response may be cut short."
      : useCap ? "Assumes all " + limit.toLocaleString("en-IN") + " output tokens. Input is estimated."
      : "Estimated tokens for the prompt and a sample reply. Actual usage can vary.";
  }

  function message(text) {
    counts = null;
    body.hidden = true;
    status.hidden = false;
    status.textContent = text;
  }

  async function load(doc, options) {
    currentRequest?.abort();
    if (!doc?.profile || !options) {
      message("Select a document and type to compare models.");
      return;
    }
    providers = options.providers;
    message("Estimating locally…");
    const request = currentRequest = new AbortController();
    try {
      const res = await fetch("/documents/" + encodeURIComponent(doc.id) +
        "/ai-estimate?" + new URLSearchParams({profile: doc.profile}), {signal: request.signal});
      const data = await res.json();
      if (request.signal.aborted) return;
      if (!res.ok) {
        message(typeof data.detail === "string" ? data.detail : "Estimate unavailable.");
        return;
      }
      counts = data;
      byId("estimateMethod").textContent = (counts.o200k
        ? "GPT-4o mini uses the local o200k tokenizer. "
        : "GPT-4o mini uses ~4 English characters per token because its local vocabulary is unavailable. ") +
        "Sonnet uses ~3.5 English characters per token, other estimates ~4. Non-English text uses UTF-8 byte lengths and can vary more.";
      refreshModels();
      status.hidden = true;
      body.hidden = false;
    } catch {
      if (!request.signal.aborted) message("Estimate unavailable. Reselect the document type to retry.");
    }
  }

  for (const control of [scenario, fx, cap]) control.addEventListener("input", render);
  byId("modelInput").addEventListener("input", refreshModels);
  return {load, refreshModels};
})();
