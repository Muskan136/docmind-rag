const hl = (text, terms) => { let s = esc(text); const ts = (terms || []).filter(t => t.length > 2).map(t => t.replace(/[.*+?^${}()|[\]\\]/g, "\\$&")); if (!ts.length) return s; return s.replace(new RegExp("\\b(" + ts.join("|") + ")\\w*", "gi"), "<mark>$&</mark>"); };
const MODES = { hybrid: "Hybrid (BM25 + TF-IDF, RRF)", bm25: "BM25", tfidf: "TF-IDF" };

async function kbsPage() {
  const list = await api("/kbs"), name = h("input", { placeholder: "New knowledge base name, e.g. Company policies" });
  const create = async () => { try { const r = await api("/kbs", { body: { name: name.value } }); location.hash = "#/kb/" + r.id; } catch (e) { toast(e.message, 1); } };
  name.addEventListener("keydown", e => e.key === "Enter" && create());
  return h("div", {},
    h("div", { class: "hero" }, h("h1", {}, "Ask your documents. See the evidence."), h("p", {}, "Upload PDFs, text or markdown. DocMind retrieves the most relevant passages with hybrid search, answers with citations, and measures its own retrieval quality."),
      h("div", { class: "row mt" }, ["Hybrid retrieval", "Cited answers", "Built-in evaluation", "Feedback analytics"].map(t => badge(t, "b-acc")))),
    h("div", { class: "card mb" }, h("div", { class: "row" }, h("div", { style: "flex:1;min-width:240px" }, name), h("button", { class: "btn pri", onclick: create }, icon("plus"), "Create"))),
    list.length ? h("div", { class: "grid g3" }, ...list.map(k => h("div", { class: "card" }, h("h3", {}, k.name), h("div", { class: "muted sm mb" }, `${k.docs} doc${k.docs === 1 ? "" : "s"} · ${k.chunks} chunks · ${k.questions} questions`),
      h("div", { class: "row" }, h("a", { class: "btn pri sm", href: "#/kb/" + k.id }, "Open"), h("button", { class: "btn sm bad", onclick: async () => { if (confirm("Delete this knowledge base?")) { await api("/kbs/" + k.id, { method: "DELETE" }); route(); } } }, icon("trash")))))) : empty("No knowledge bases", "Create one above."));
}

function askTab(kb) {
  const log = h("div", { class: "chat" });
  const mode = h("select", {}, ...Object.entries(MODES).map(([v, l]) => h("option", { value: v }, l))), k = h("select", {}, ...[2, 3, 4, 5, 6].map(n => h("option", { value: n, selected: n === 3 }, "Top " + n)));
  const llm = h("input", { type: "checkbox", checked: true, style: "width:auto" }), ta = h("textarea", { placeholder: "Ask a question about your documents… (Enter to send)", rows: 1 });
  const card = r => {
    const fb = h("div", { class: "fb row" }, ...[[1, "👍"], [-1, "👎"]].map(([v, e]) => h("button", { class: r.feedback === v ? "on" : "", onclick: async ev => { const nv = r.feedback === v ? 0 : v; await api(`/qa/${r.id}/feedback`, { body: { value: nv } }); r.feedback = nv; [...fb.children].forEach((b, i) => b.classList.toggle("on", nv === (i ? -1 : 1))); } }, e)));
    return h("div", {}, h("div", { class: "msg u" }, h("div", { class: "who" }, "You"), h("div", { class: "bub" }, h("p", {}, r.question))),
      h("div", { class: "msg mt" }, h("div", { class: "who" }, "DocMind"), h("div", { class: "bub" }, h("div", { html: md(r.answer) }),
        h("div", { class: "row mt sm muted" }, badge(r.answer_type === "llm" ? "AI answer" : "Extractive", r.answer_type === "llm" ? "b-acc" : ""), badge(MODES[r.mode].split(" ")[0]), `${r.latency_ms} ms`, h("span", { style: "flex:1" }), fb),
        h("details", { open: true }, h("summary", {}, `${r.sources.length} source passages`), ...r.sources.map((s, i) => h("div", { class: "src" }, h("div", { class: "meta" }, badge("[" + (i + 1) + "]", "b-acc"), h("b", { class: "sm" }, s.source), h("div", { class: "bar" }, h("i", { style: `width:${Math.min(100, s.score / (r.sources[0].score || 1) * 100)}%` })), h("span", { class: "muted sm" }, s.score.toFixed(3))), h("div", { class: "sm", html: hl(s.text, r.terms) })))))));
  };
  const intro = () => log.replaceChildren(h("div", { class: "card" }, h("h3", {}, "Ask something"), h("div", { class: "muted sm mb" }, "Answers are built only from the retrieved passages shown under each answer."), h("div", { class: "chips" }, ...(kb.suggest || []).map(s => h("span", { class: "chip", onclick: () => send(s) }, s)))));
  async function send(text) {
    text = (text || ta.value).trim(); if (!text) return; ta.value = ""; if (!log.querySelector(".msg")) log.replaceChildren();
    const wait = h("div", { class: "bub row" }, h("span", { class: "spin" }), h("span", { class: "muted" }, "Retrieving…")); log.append(wait);
    try { const r = await api(`/kbs/${kb.id}/ask`, { body: { question: text, mode: mode.value, k: +k.value, use_llm: llm.checked } }); wait.replaceWith(card(r)); } catch (e) { wait.replaceWith(h("div", { class: "card", style: "border-color:#6b2a2a" }, e.message)); }
    log.lastChild.scrollIntoView({ block: "end" });
  }
  ta.addEventListener("keydown", e => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); send(); } });
  api(`/kbs/${kb.id}/history`).then(hs => hs.length ? log.replaceChildren(...hs.map(card)) : intro());
  return h("div", {}, h("div", { class: "grid g3 mb" }, h("div", {}, h("label", {}, "Retrieval"), mode), h("div", {}, h("label", {}, "Passages"), k), h("div", {}, h("label", {}, hasKey() ? "AI answer" : "AI answer (add API key)"), h("label", { class: "row", style: "margin-top:10px;color:var(--text)" }, llm, "Generate with Claude"))), log, h("div", { class: "composer" }, h("div", { class: "box" }, ta, h("button", { class: "btn pri", onclick: () => send() }, icon("send")))));
}

function docsTab(kb, docs, reload) {
  const file = h("input", { type: "file", multiple: true, accept: ".pdf,.txt,.md", style: "display:none" });
  const up = async files => { if (!files.length) return; const fd = new FormData(); [...files].forEach(f => fd.append("files", f)); try { await api(`/kbs/${kb.id}/documents`, { form: fd }); toast("Indexed"); reload(); } catch (e) { toast(e.message, 1); } };
  file.onchange = () => up(file.files);
  const drop = h("div", { class: "drop", onclick: () => file.click(), ondragover: e => { e.preventDefault(); drop.classList.add("over"); }, ondragleave: () => drop.classList.remove("over"), ondrop: e => { e.preventDefault(); up(e.dataTransfer.files); } }, h("div", {}, h("b", {}, "Drop PDF / TXT / MD files"), " or click to browse"), h("div", { class: "sm" }, "5 MB each · up to 20 documents"));
  return h("div", {}, drop, file, h("div", { class: "mt" }, docs.length ? table([{ label: "Document", render: d => h("b", {}, d.name) }, { label: "Chunks", key: "n_chunks" }, { label: "Words", render: d => fmt(d.n_words) }, { label: "", render: d => h("button", { class: "btn sm bad", onclick: async () => { await api("/documents/" + d.id, { method: "DELETE" }); reload(); } }, icon("trash")) }], docs) : empty("No documents", "Upload something to start asking questions.")));
}

function evalTab(kb) {
  const out = h("div"), items = h("div");
  const q = h("input", { placeholder: "Question" }), ex = h("input", { placeholder: "Phrase that must appear in the right passage" });
  const load = async () => { const it = await api(`/kbs/${kb.id}/eval`); items.replaceChildren(it.length ? table([{ label: "Question", key: "q" }, { label: "Expected phrase", render: r => h("code", {}, r.expect) }, { label: "", render: r => h("button", { class: "btn sm bad", onclick: async () => { await api("/eval/" + r.id, { method: "DELETE" }); load(); } }, icon("trash")) }], it) : empty("No evaluation questions", "Add a few below."), h("div", { class: "muted sm mt" }, `${it.length} labelled question${it.length === 1 ? "" : "s"}`)); };
  const run = async () => {
    out.replaceChildren(skeleton(3));
    try {
      const r = await api(`/kbs/${kb.id}/eval/run`, { body: {} }), ms = Object.keys(r.summary), key = `hit@${r.k}`;
      out.replaceChildren(h("div", { class: "grid g3 mb" }, ...ms.map(m => stat(MODES[m].split(" ")[0], pct(r.summary[m][key]), `Hit@${r.k} · MRR ${r.summary[m].mrr.toFixed(3)}`))),
        h("div", { class: "card mb" }, h("h3", {}, "Retrieval quality"), chart("bar", ms.map(m => MODES[m].split(" ")[0]), [{ label: `Hit@${r.k}`, data: ms.map(m => r.summary[m][key]) }, { label: "MRR", data: ms.map(m => r.summary[m].mrr) }], { max: 1 })),
        table([{ label: "Question", key: "q" }, ...ms.map(m => ({ label: m, render: x => x.ranks[m] ? badge("✓ #" + x.ranks[m], "b-ok rank") : badge("✗ miss", "b-bad rank") }))], r.questions),
        h("p", { class: "muted sm" }, "Hit@k: a chunk containing the expected phrase is in the top k. MRR rewards ranking it higher. On small corpora the methods often tie, so add your own questions to compare them on your data."));
    } catch (e) { out.replaceChildren(empty("Cannot run", e.message)); }
  };
  load();
  return h("div", {}, h("div", { class: "row between mb" }, h("div", { class: "muted sm" }, "Label questions with a phrase that must appear in the correct passage, then compare retrieval methods."), h("button", { class: "btn pri", onclick: run }, icon("bolt"), "Run evaluation")), out,
    h("h2", { class: "mt mb" }, "Evaluation set"), items,
    h("div", { class: "card mt" }, h("h3", {}, "Add a question"), h("div", { class: "grid g2" }, q, ex), h("div", { class: "mt" }, h("button", { class: "btn", onclick: async () => { try { await api(`/kbs/${kb.id}/eval/items`, { body: { q: q.value, expect: ex.value } }); q.value = ex.value = ""; load(); } catch (e) { toast(e.message, 1); } } }, icon("plus"), "Add"))));
}

async function statsTab(kb) {
  const s = await api(`/kbs/${kb.id}/stats`), rated = s.up + s.down;
  return h("div", {}, h("div", { class: "grid g4 mb" }, stat("Questions", s.questions, "asked"), stat("Avg latency", s.avg_latency_ms + " ms", "retrieval + answer"), stat("Helpful", rated ? pct(s.up / rated) : "–", `${s.up} 👍 · ${s.down} 👎`), stat("AI answers", s.llm_answers, "rest were extractive")),
    s.by_mode.length ? h("div", { class: "card mb" }, h("h3", {}, "Questions by retrieval mode"), chart("doughnut", s.by_mode.map(m => m.mode), [{ data: s.by_mode.map(m => m.n) }], { height: 160 })) : null,
    h("h2", { class: "mb" }, "Recent questions"), s.recent.length ? table([{ label: "Question", key: "question" }, { label: "Type", render: r => badge(r.answer_type) }, { label: "Feedback", render: r => r.feedback > 0 ? "👍" : r.feedback < 0 ? "👎" : "–" }], s.recent) : empty("No questions yet", "Ask something in the Ask tab."));
}

async function kbPage({ id }) {
  const load = () => api("/kbs/" + id); const d = await load(), kb = d.kb;
  kb.suggest = d.kb.name.includes("sample") ? ["Why is accuracy misleading for fraud detection?", "What is overfitting and how do I prevent it?", "How does BM25 differ from TF-IDF?"] : [];
  const holder = h("div");
  const render = async () => { const dd = await load(); holder.replaceChildren(tabs([["ask", "Ask"], ["docs", `Documents (${dd.documents.length})`], ["eval", "Evaluation"], ["stats", "Analytics"]], "ask", async (t, body) => { body.append(t === "ask" ? askTab(kb) : t === "docs" ? docsTab(kb, dd.documents, render) : t === "eval" ? evalTab(kb) : await statsTab(kb)); })); };
  await render();
  return h("div", {}, h("div", { class: "row between mb" }, h("div", {}, h("h1", {}, kb.name), h("div", { class: "muted sm" }, "Knowledge base")), h("a", { class: "btn", href: "#/kbs" }, "← All knowledge bases")), holder);
}

function about() {
  return h("div", {}, h("h1", { class: "mb" }, "How it works"), h("div", { class: "grid g2" },
    h("div", { class: "card" }, h("h3", {}, "Pipeline"), h("pre", {}, "Upload (PDF/TXT/MD)\n  → paragraph-aware chunking with overlap\n  → index: TF-IDF n-grams + BM25\n  → retrieve: reciprocal rank fusion\n  → answer: extractive, or Claude with citations\n  → evaluate: Hit@k and MRR on labelled questions")),
    h("div", { class: "card" }, h("h3", {}, "Why it is built this way"), h("ul", { class: "sm", style: "padding-left:18px;margin:0" }, ...["No vector DB needed: light enough for free hosting, easy to extend with embeddings as a third signal", "Every answer shows the passages it came from, with query terms highlighted", "Retrieval quality is measured, not assumed: add your own labelled questions", "Thumbs feedback and analytics close the loop", "Per-user isolation, hashed passwords, rate limits"].map(t => h("li", {}, t))))));
}

boot({ name: "DocMind", logo: "D", accent: "#22d3ee", accent2: "#7c5cff", tagline: "RAG Q&A with citations and built-in evaluation.", needsKey: true,
  routes: [{ path: "/kbs", nav: "kb", label: "Knowledge bases", icon: "doc", title: "Knowledge bases", render: kbsPage },
    { path: "/kb/:id", nav: "kb", title: "Knowledge base", render: kbPage },
    { path: "/about", nav: "about", label: "How it works", icon: "shield", title: "How it works", render: about }] });
