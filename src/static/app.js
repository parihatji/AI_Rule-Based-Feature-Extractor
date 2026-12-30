const state = {
  documents: [],
  selectedDoc: null,
};

const els = {
  toggleSidebarBtn: document.getElementById("toggleSidebarBtn"),
  closeSidebarBtn: document.getElementById("closeSidebarBtn"),
  aiSidebar: document.getElementById("aiSidebar"),
  openAiForDocBtn: document.getElementById("openAiForDocBtn"),
  dropzone: document.getElementById("dropzone"),
  fileInput: document.getElementById("fileInput"),
  uploadStatus: document.getElementById("uploadStatus"),
  refreshBtn: document.getElementById("refreshBtn"),
  docList: document.getElementById("docList"),
  detailTitle: document.getElementById("detailTitle"),
  detailBody: document.getElementById("detailBody"),
};

function showStatus(el, msg, type = "info") {
  el.textContent = msg;
  el.className = `status-banner ${type}`;
  el.classList.remove("hidden");
}

function hideStatus(el) {
  el.classList.add("hidden");
}

function escapeHtml(value) {
  const div = document.createElement("div");
  div.textContent = String(value ?? "");
  return div.innerHTML;
}

async function fetchDocuments() {
  const res = await fetch("/documents");
  if (!res.ok) return;
  state.documents = await res.json();
  renderDocList();
}

function renderDocList() {
  if (!state.documents.length) {
    els.docList.innerHTML = `<p class="muted">No documents uploaded yet.</p>`;
    return;
  }
  els.docList.innerHTML = "";
  for (const doc of state.documents) {
    const btn = document.createElement("button");
    btn.type = "button";
    btn.className = `doc-item${state.selectedDoc?.id === doc.id ? " active" : ""}`;
    const modeBadge =
      doc.extraction_mode === "ai"
        ? `<span class="badge badge-ai">AI Enhanced</span>`
        : `<span class="badge badge-rule">Rule-Based</span>`;
    const reviewBadge = doc.needs_ai_review
      ? `<span class="badge badge-warn">Review suggested</span>`
      : "";
    btn.innerHTML = `
      <div class="doc-item-top">
        <span class="doc-name">${escapeHtml(doc.filename)}</span>
      </div>
      <div class="badges-row">
        ${modeBadge}
        ${reviewBadge}
      </div>
    `;
    btn.addEventListener("click", () => selectDocument(doc.id));
    els.docList.appendChild(btn);
  }
}

let selectionRequest = 0;
async function selectDocument(docId) {
  const request = ++selectionRequest;
  const res = await fetch(`/documents/${encodeURIComponent(docId)}`);
  if (!res.ok) return;
  const documentData = await res.json();
  if (request !== selectionRequest) return;
  state.selectedDoc = documentData;
  workspace.select(state.selectedDoc);
  els.openAiForDocBtn.classList.remove("hidden");
  renderDocList();
  renderDetail(state.selectedDoc);
}

function renderDetail(doc) {
  els.detailTitle.textContent = doc.filename;
  const data = doc.structured_data || {};
  const modeLabel = doc.extraction_mode === "ai" ? "AI Enhanced" : "Rule-Based (No AI)";
  const modeClass = doc.extraction_mode === "ai" ? "badge-ai" : "badge-rule";

  const reviewBanner = doc.needs_ai_review
    ? `
      <div class="review-callout">
        <div>
          <strong>Review the source before using these values.</strong>
          The local rules cover business documents. Select a KYC profile in the AI workspace.
        </div>
      </div>
    `
    : "";

  const fields = [
    ["Document Type", data.document_type],
    ["Vendor", data.vendor_name],
    ["Document #", data.document_number],
    ["Document Date", data.document_date],
    ["Due Date", data.due_date],
    ["Currency", data.currency],
    ["Subtotal", data.subtotal],
    ["Tax", data.tax],
    ["Total Amount", data.total_amount],
    ["Field completeness", doc.confidence_score != null ? `${Math.round(doc.confidence_score * 100)}%` : "—"],
    ["Stored input tokens", doc.input_tokens],
    ["Stored output tokens", doc.output_tokens],
    ["Model Used", doc.model_used || "—"],
    ["OCR Method", doc.ocr_method || "—"],
  ];

  const fieldsHtml = fields
    .map(
      ([label, val]) => `
        <div class="field-tile">
          <div class="field-label">${escapeHtml(label)}</div>
          <div class="field-value">${val !== null && val !== undefined && val !== "" ? escapeHtml(val) : "—"}</div>
        </div>
      `
    )
    .join("");

  const items = Array.isArray(data.line_items) ? data.line_items : [];
  const itemsHtml = items.length
    ? `
      <div>
        <h3>Line Items</h3>
        <table class="items-table">
          <thead>
            <tr><th>Description</th><th>Qty</th><th>Unit Price</th><th>Total</th></tr>
          </thead>
          <tbody>
            ${items
              .map(
                (item) => `
                <tr>
                  <td>${escapeHtml(item.description ?? "—")}</td>
                  <td>${escapeHtml(item.quantity ?? "—")}</td>
                  <td>${escapeHtml(item.unit_price ?? "—")}</td>
                  <td>${escapeHtml(item.total ?? "—")}</td>
                </tr>
              `
              )
              .join("")}
          </tbody>
        </table>
      </div>
    `
    : "";

  const notesHtml = data.confidence_notes
    ? `<p class="muted small"><strong>Notes:</strong> ${escapeHtml(data.confidence_notes)}</p>`
    : "";

  const rawTextHtml = doc.raw_text
    ? `
      <div>
        <h3>OCR source</h3>
        <pre class="raw-text" id="sourceLines"></pre>
      </div>
    `
    : "";

  els.detailBody.innerHTML = `
    <div class="badges-row">
      <span class="badge ${modeClass}">${escapeHtml(modeLabel)}</span>
      <span class="badge badge-warn">${doc.status === "completed" ? "Unverified" : escapeHtml(doc.status)}</span>
    </div>
    ${reviewBanner}
    ${rawTextHtml}
    <details class="stored-result" ${doc.needs_ai_review ? "" : "open"}>
      <summary>Saved extraction and usage</summary>
      <div class="fields-grid">${fieldsHtml}</div>
      ${notesHtml}
      ${itemsHtml}
    </details>
  `;

  const source = document.getElementById("sourceLines");
  if (source) {
    const lines = doc.raw_text.split(/\r\n|[\n\r\v\f\x1c-\x1e\x85\u2028\u2029]/);
    if (doc.raw_text.length > 80000) source.textContent = doc.raw_text;
    else lines.forEach((text, i) => {
      const line = document.createElement("span");
      line.id = "ocr-" + (i + 1);
      line.textContent = text;
      source.append(line);
    });
  }
}

async function uploadFile(file) {
  if (!file) return;
  hideStatus(els.uploadStatus);
  showStatus(els.uploadStatus, `Processing "${file.name}" with rule-based extractor (no AI)...`);

  const formData = new FormData();
  formData.append("file", file);

  try {
    const res = await fetch("/documents/upload", { method: "POST", body: formData });
    const body = await res.json();
    if (!res.ok) {
      showStatus(els.uploadStatus, body.detail || "Upload failed.", "error");
      return;
    }
    selectionRequest++;
    state.selectedDoc = body;
    workspace.select(state.selectedDoc);
    els.openAiForDocBtn.classList.remove("hidden");
    renderDetail(body);
    showStatus(
      els.uploadStatus,
      body.needs_ai_review
        ? "Extracted with rules. Some fields are missing — open the AI workspace to review."
        : "Extracted successfully using rule-based mode (no AI used).",
      "success"
    );
    await fetchDocuments();
  } catch (err) {
    showStatus(els.uploadStatus, `Network error: ${err.message}`, "error");
  }
}

els.toggleSidebarBtn.addEventListener("click", () => workspace.toggle());
els.closeSidebarBtn.addEventListener("click", () => workspace.close());
els.openAiForDocBtn.addEventListener("click", () => workspace.open());
els.refreshBtn.addEventListener("click", fetchDocuments);

els.dropzone.addEventListener("click", () => els.fileInput.click());
els.dropzone.addEventListener("keydown", (e) => {
  if (e.key === "Enter" || e.key === " ") els.fileInput.click();
});
els.dropzone.addEventListener("dragover", (e) => {
  e.preventDefault();
  els.dropzone.classList.add("dragover");
});
els.dropzone.addEventListener("dragleave", () => els.dropzone.classList.remove("dragover"));
els.dropzone.addEventListener("drop", (e) => {
  e.preventDefault();
  els.dropzone.classList.remove("dragover");
  const file = e.dataTransfer?.files?.[0];
  if (file) uploadFile(file);
});
els.fileInput.addEventListener("change", (e) => {
  const file = e.target.files?.[0];
  if (file) uploadFile(file);
  els.fileInput.value = "";
});
