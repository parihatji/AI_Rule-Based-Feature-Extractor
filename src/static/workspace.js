// Document tabs and AI suggestions are transient. Never persist OCR or API keys in the browser.
const workspace = (() => {
  const byId = id => document.getElementById(id);
  const panel = byId("aiSidebar");
  const provider = byId("providerSelect");
  const profile = byId("profileSelect");
  const model = byId("modelInput");
  const key = byId("apiKeyInput");
  const consent = byId("scanConsent");
  const cap = byId("outputCap");
  const status = byId("aiStatus");
  const tabs = Array.from(byId("scanTabs").children);
  const docs = new Map();
  let active = null;
  let options;
  let busy = false;

  // Remove the old UI's saved preferences, which may contain a plaintext key.
  try { localStorage.removeItem("docai_ai_preferences_v1"); } catch { /* restricted storage */ }

  function element(tag, text, className = "") {
    const el = document.createElement(tag);
    el.className = className;
    el.textContent = text;
    return el;
  }

  function tab(id, focus = false) {
    if (active) active.tab = id;
    byId("planningPanel").hidden = id === "resultsTab";
    for (const button of tabs) {
      const selected = button.id === id;
      button.setAttribute("aria-selected", String(selected));
      button.tabIndex = selected ? 0 : -1;
      byId(button.getAttribute("aria-controls")).hidden = !selected;
      if (selected && focus) button.focus();
    }
  }
  tabs.forEach((button, i) => {
    button.onclick = () => tab(button.id);
    button.onkeydown = e => {
      const move = {ArrowLeft: i - 1, ArrowRight: i + 1, Home: 0, End: tabs.length - 1}[e.key];
      if (move === undefined) return;
      e.preventDefault();
      tab(tabs[(move + tabs.length) % tabs.length].id, true);
    };
  });

  function open() {
    panel.classList.remove("hidden");
    els.toggleSidebarBtn.setAttribute("aria-expanded", "true");
    if (!active && state.selectedDoc) select(state.selectedDoc);
    tab(active?.tab || "scanTab", true);
  }
  function close() {
    panel.classList.add("hidden");
    els.toggleSidebarBtn.setAttribute("aria-expanded", "false");
    els.toggleSidebarBtn.focus();
  }
  document.addEventListener("keydown", e => {
    if (e.key === "Escape" && !panel.classList.contains("hidden")) close();
  });

  function renderDocuments() {
    const row = byId("openDocs");
    row.replaceChildren();
    if (!docs.size) row.append(element("span", "Select a document to open a tab.", "muted small"));
    for (const doc of docs.values()) {
      const group = element("div", "", "file-tab" + (doc === active ? " current" : ""));
      const button = element("button", doc.name);
      button.title = doc.name;
      button.setAttribute("aria-pressed", String(doc === active));
      button.onclick = () => selectDocument(doc.id);
      const remove = element("button", "×");
      remove.setAttribute("aria-label", "Close " + doc.name);
      remove.disabled = doc.pending;
      remove.onclick = () => {
        docs.delete(doc.id);
        if (doc === active) {
          active = null;
          profile.value = "";
          estimates.load(null, options);
          consent.checked = false;
          hideStatus(status);
          renderHistory();
          tab("scanTab");
          const previous = Array.from(docs.keys()).pop();
          if (previous) selectDocument(previous);
        }
        renderDocuments();
        controls();
      };
      group.append(button, remove);
      row.append(group);
      if (doc === active) group.scrollIntoView({block: "nearest", inline: "nearest"});
    }
  }

  function controls() {
    const cfg = options?.providers[provider.value];
    const disabled = !cfg || !active || busy || !consent.checked || !profile.value;
    byId("runAiBtn").disabled = disabled;
    byId("countBtn").disabled = disabled || !cfg?.can_count;
    for (const el of [provider, model, profile, key, cap, consent]) el.disabled = busy;
    byId("scanHelp").textContent = !active ? "Select a document first."
      : !cfg?.can_count ? "Custom servers may report usage after a scan. No standard input counter."
      : "Counting sends the prompt without generating an answer. Output size is unknown until extraction.";
  }

  function select(doc) {
    if (!docs.has(doc.id)) docs.set(doc.id, {
      id: doc.id, name: doc.filename, history: [], tab: "scanTab", profile: "",
    });
    active = docs.get(doc.id);
    profile.value = active.profile;
    estimates.load(active, options);
    consent.checked = false;
    hideStatus(status);
    tab(active.tab);
    renderDocuments();
    renderHistory();
    controls();
  }

  function renderHistory() {
    const usage = byId("usageHistory");
    const results = byId("scanResults");
    usage.replaceChildren();
    results.replaceChildren();
    const records = active?.history || [];
    const totals = new Map();
    for (const run of records) {
      if (run.status === "preview") continue;
      const label = run.provider + " / " + (run.reported_model || run.model);
      const row = totals.get(label) || {runs: 0, input_tokens: 0, output_tokens: 0, total_tokens: 0};
      row.runs++;
      for (const name of ["input_tokens", "output_tokens", "total_tokens"]) {
        row[name] = row[name] == null || run[name] == null ? null : row[name] + run[name];
      }
      totals.set(label, row);
    }
    if (totals.size) {
      const table = element("table", "", "items-table model-totals");
      const head = table.createTHead().insertRow();
      for (const name of ["Model", "Runs", "In", "Out", "Total"]) head.append(element("th", name));
      const body = table.createTBody();
      for (const [name, row] of totals) {
        const cells = body.insertRow();
        cells.insertCell().textContent = name;
        for (const count of [row.runs, row.input_tokens, row.output_tokens, row.total_tokens]) {
          cells.insertCell().textContent = count?.toLocaleString() ?? "—";
        }
      }
      usage.append(table, element("p", "Recorded runs only. Previews excluded. Missing counts leave the corresponding total unknown.", "muted small"));
    }
    if (!records.length) usage.append(element("p", "No provider calls yet. Local estimates use zero API tokens.", "empty"));
    if (!records.some(r => r.status !== "preview")) {
      results.append(element("p", "No suggestions yet. Run extraction from the Extract tab.", "empty"));
    }
    for (const run of records) {
      const preview = run.status === "preview";
      const card = element("article", "", "run");
      const heading = run.provider + " / " + (run.reported_model || run.model);
      card.append(element("strong", heading), element("p", run.profile + " · " + run.time, "muted small"));
      if (run.reported_model && run.model !== run.reported_model) {
        card.append(element("p", "Requested " + run.model, "muted small"));
      }
      card.append(element("p", preview ? "Input preview · output cap " + run.max_output_tokens
        : "Provider usage · " + (run.status === "blocked" ? "blocked" : "review required"), "run-label"));
      const stats = element("div", "", "stats");
      for (const [label, value] of [["Input", run.input_tokens], ["Output", run.output_tokens], ["Total", run.total_tokens]]) {
        const cell = element("div", "");
        cell.append(element("small", label), element("b", value?.toLocaleString() ?? "—"));
        stats.append(cell);
      }
      card.append(stats);
      usage.append(card);
      if (preview) continue;
      const detail = element("details", "", "run");
      detail.open = !results.childElementCount;
      detail.append(element("summary", run.profile + " · " + run.time),
        element("p", heading, "muted small"),
        element("p", (run.status === "blocked" ? "Paused · " : "Review required · ") + run.message, "needs-review"));
      for (const field of run.fields) {
        const item = element("div", "", "evidence");
        item.append(element("div", field.field.replaceAll("_", " "), "field-label"));
        if (field.issue) item.append(element("span", field.issue, "needs-review"));
        else {
          const jump = element("button", "Show line " + field.line, "source-link");
          jump.onclick = () => {
            const target = byId("ocr-" + field.line);
            if (!target || target.textContent !== field.source) return;
            if (window.matchMedia("(max-width: 960px)").matches) close();
            document.querySelectorAll("#sourceLines .selected-line").forEach(line => line.classList.remove("selected-line"));
            target.classList.add("selected-line");
            target.scrollIntoView({block: "center", behavior: "smooth"});
          };
          item.append(element("strong", field.value), element("p", field.source, "muted small"), jump);
        }
        detail.append(item);
      }
      results.append(detail);
    }
  }

  function changeProvider() {
    const cfg = options.providers[provider.value];
    model.value = cfg.model;
    key.value = "";
    key.required = provider.value !== "custom";
    byId("scanDestination").textContent = cfg.endpoint;
    estimates.refreshModels();
    consent.checked = false;
    controls();
  }
  provider.onchange = changeProvider;
  profile.onchange = () => {
    if (active) active.profile = profile.value;
    estimates.load(active, options);
    consent.checked = false;
    controls();
  };
  consent.onchange = controls;

  byId("aiForm").onsubmit = async e => {
    e.preventDefault();
    if (!active || busy || !consent.checked) return;
    const doc = active;
    const action = e.submitter?.value;
    if (!["count", "extract"].includes(action)) return;
    const payload = {provider: provider.value, profile: profile.value, api_key: key.value,
      model: model.value.trim(), max_output_tokens: Number(cap.value), consent: true};
    doc.pending = busy = true;
    controls();
    renderDocuments();
    showStatus(status, action === "count" ? "Counting input…" : "Checking source evidence…");
    try {
      const res = await fetch("/documents/" + encodeURIComponent(doc.id) + "/ai-scan/" + action,
        {method: "POST", headers: {"Content-Type": "application/json"}, body: JSON.stringify(payload)});
      const body = await res.json();
      if (!res.ok) {
        if (doc === active) showStatus(status, typeof body.detail === "string" ? body.detail : "Check the request settings.", "error");
        return;
      }
      body.time = new Date().toLocaleTimeString();
      doc.history.unshift(body);
      doc.tab = action === "count" ? "usageTab" : "resultsTab";
      if (doc === active) {
        hideStatus(status);
        renderHistory();
        tab(doc.tab);
      }
    } catch {
      if (doc === active) showStatus(status, "No result. Check provider usage before retrying.", "error");
    } finally {
      doc.pending = busy = false;
      renderDocuments();
      controls();
    }
  };

  async function init() {
    try {
      const res = await fetch("/ai/scan-options");
      if (!res.ok) throw Error();
      options = await res.json();
      for (const [id, cfg] of Object.entries(options.providers)) provider.add(new Option(cfg.label, id));
      profile.add(new Option("Choose a document type", ""));
      for (const name of options.profiles) profile.add(new Option(name, name));
      if (active) profile.value = active.profile;
      provider.value = "openai";
      changeProvider();
      estimates.load(active, options);
      renderDocuments();
      renderHistory();
    } catch {
      byId("scanHelp").textContent = "AI options unavailable. Refresh to retry.";
    }
  }
  init();
  return {select, close, open, toggle: () => panel.classList.contains("hidden") ? open() : close()};
})();
fetchDocuments().catch(() => showStatus(els.uploadStatus, "Could not load documents.", "error"));
