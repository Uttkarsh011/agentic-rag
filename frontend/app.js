const $ = (s) => document.querySelector(s);
const chat = $("#chat"), status = $("#status");

async function api(path, opts) {
  const r = await fetch("/api" + path, opts);
  const data = await r.json().catch(() => ({}));
  if (!r.ok) throw new Error(data.detail || "Request failed (" + r.status + ")");
  return data;
}
const md = (t) => DOMPurify.sanitize(marked.parse(t || ""));
const esc = (t) => Object.assign(document.createElement("div"), { textContent: t }).innerHTML;

async function loadSources() {
  const list = await api("/sources");
  $("#sources").innerHTML = list.length
    ? list.map((s) => `<li><span>${esc(s.name)} <span class="muted">(${s.chunks} parts)</span></span>
        <button data-name="${esc(s.name)}" aria-label="Remove ${esc(s.name)}">Remove</button></li>`).join("")
    : '<li class="muted">Nothing added yet. Add a PDF or URL to ask about it.</li>';
}

$("#sources").addEventListener("click", async (e) => {
  const name = e.target.dataset?.name;
  if (!name) return;
  await api("/sources?name=" + encodeURIComponent(name), { method: "DELETE" });
  loadSources();
});

async function addSource(path, opts, label) {
  status.textContent = "Reading " + label + "…";
  try {
    const r = await api(path, opts);
    status.textContent = "Added " + r.name + ".";
    loadSources();
  } catch (e) { status.textContent = e.message; }
}

function uploadPdf(f) {
  if (!f) return Promise.resolve();
  const fd = new FormData(); fd.append("file", f);
  return addSource("/sources/pdf", { method: "POST", body: fd }, f.name);
}

$("#pdf").addEventListener("change", (e) => {
  uploadPdf(e.target.files[0]).then(() => (e.target.value = ""));
});

const drop = $(".drop");
drop.addEventListener("dragover", (e) => { e.preventDefault(); drop.style.borderColor = "var(--accent)"; });
drop.addEventListener("dragleave", () => { drop.style.borderColor = ""; });
drop.addEventListener("drop", (e) => {
  e.preventDefault(); drop.style.borderColor = "";
  uploadPdf(e.dataTransfer?.files?.[0]);
});

$("#urlForm").addEventListener("submit", (e) => {
  e.preventDefault();
  const url = $("#url").value.trim(); if (!url) return;
  addSource("/sources/url", { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify({ url }) }, url)
    .then(() => ($("#url").value = ""));
});

function add(cls, html) {
  chat.querySelector(".empty")?.remove();
  const d = document.createElement("div");
  d.className = "msg " + cls; d.innerHTML = html;
  chat.appendChild(d); chat.scrollTop = chat.scrollHeight;
  return d;
}

$("#ask").addEventListener("submit", async (e) => {
  e.preventDefault();
  const q = $("#q").value.trim(); if (!q) return;
  $("#q").value = "";
  add("user", esc(q));
  const btn = $("#ask button"); btn.disabled = true;
  const pending = add("bot", '<span class="muted">Thinking…</span>');
  try {
    const r = await api("/chat", { method: "POST", headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: q, force_web: $("#web").checked }) });
    const label = r.mode === "web" ? "Answer from the web" : "Answer from your sources";
    const src = r.sources.length
      ? `<details><summary>${r.sources.length} passages used</summary>${r.sources.map((s) =>
          `<p><b>[${s.id}] ${esc(s.name)}</b><br>${esc(s.snippet)}…</p>`).join("")}</details>` : "";
    pending.innerHTML = `<span class="badge ${r.mode}">${label}</span>${md(r.answer)}${src}`;
  } catch (err) {
    pending.classList.add("err"); pending.textContent = err.message;
  }
  btn.disabled = false; chat.scrollTop = chat.scrollHeight;
});

$("#q").addEventListener("keydown", (e) => {
  if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); $("#ask").requestSubmit(); }
});

api("/health").then((h) => {
  const miss = [!h.google_key && "GOOGLE_API_KEY", !h.exa_key && "EXA_API_KEY (web search)"].filter(Boolean);
  $("#keys").textContent = miss.length ? "Missing in .env: " + miss.join(", ") : "API keys loaded.";
});
loadSources();
