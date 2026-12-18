// StationeryIQ - Integrasi Frontend resmi untuk API `/api/v1/*`.
// Fitur: persistent session_id, riwayat chat, kartu produk terstruktur, loading lock,
// validasi input ekstrem, timeout handling, & render Markdown aman.

const API_BASE = String(window.STATIONERYIQ_API ?? "").replace(/\/$/, "");
const SESSION_KEY = "stationeryiq_session_id";
const MAX_MESSAGE_LEN = 1000;
const CHAT_TIMEOUT_MS = 65000;
const META_TIMEOUT_MS = 10000;

const messagesEl = document.getElementById("messages");
const formEl = document.getElementById("chat-form");
const inputEl = document.getElementById("input");
const sendBtn = document.getElementById("send-btn");
const statusEl = document.getElementById("status");
const kategoriEl = document.getElementById("kategori");
const lowStockListEl = document.getElementById("low-stock-list");
const lowStockCountEl = document.getElementById("low-stock-count");
const newChatBtn = document.getElementById("new-chat-btn");
const sidebarToggleBtn = document.getElementById("sidebar-toggle");
const sidebarPanelEl = document.getElementById("sidebar-panel");
const quickPromptsEl = document.getElementById("quick-prompts");
const inputErrorEl = document.getElementById("input-error");
const charCountEl = document.getElementById("char-count");

let isSending = false;

function generateSessionId() {
  const idPart =
    typeof crypto !== "undefined" && typeof crypto.randomUUID === "function"
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
  return `anugrah-${idPart}`;
}

function getOrCreateSessionId() {
  try {
    let sid = localStorage.getItem(SESSION_KEY);
    if (!sid) {
      sid = generateSessionId();
      localStorage.setItem(SESSION_KEY, sid);
    }
    return sid;
  } catch {
    return generateSessionId();
  }
}

let sessionId = getOrCreateSessionId();

function escapeHtml(raw) {
  return String(raw ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatInlineMarkdown(escapedLine) {
  return escapedLine
    .replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>")
    .replace(/(^|[^*])\*([^*]+?)\*(?!\*)/g, "$1<em>$2</em>");
}

function renderMarkdownSafe(text) {
  const escaped = escapeHtml(text);
  const lines = escaped.split(/\r?\n/);
  const parts = [];
  let listTag = null;

  function closeList() {
    if (listTag) {
      parts.push(`</${listTag}>`);
      listTag = null;
    }
  }

  for (const line of lines) {
    const ulMatch = line.match(/^\s*[-*]\s+(.*)$/);
    const olMatch = line.match(/^\s*\d+\.\s+(.*)$/);

    if (ulMatch) {
      if (listTag !== "ul") {
        closeList();
        parts.push('<ul class="md-list">');
        listTag = "ul";
      }
      parts.push(`<li>${formatInlineMarkdown(ulMatch[1])}</li>`);
    } else if (olMatch) {
      if (listTag !== "ol") {
        closeList();
        parts.push('<ol class="md-list">');
        listTag = "ol";
      }
      parts.push(`<li>${formatInlineMarkdown(olMatch[1])}</li>`);
    } else {
      closeList();
      if (line.trim()) {
        parts.push(`<p class="md-p">${formatInlineMarkdown(line)}</p>`);
      }
    }
  }

  closeList();
  return parts.join("");
}

function formatRupiah(price) {
  const num = Number(price);
  if (!Number.isFinite(num)) return "Harga belum tersedia";
  return `Rp${Math.round(num).toLocaleString("id-ID")}`;
}

function createStockBadge(status) {
  const normalized = String(status || "TERSEDIA").toUpperCase();
  const badge = document.createElement("span");
  badge.className = `stock-badge stock-badge--${normalized.toLowerCase()}`;
  badge.textContent = normalized;
  return badge;
}

function createStockCell(label, value) {
  const cell = document.createElement("div");
  cell.className = "stock-cell";

  const lbl = document.createElement("span");
  lbl.className = "stock-cell__label";
  lbl.textContent = label;

  const val = document.createElement("span");
  val.className = "stock-cell__value";
  val.textContent = String(Number.isFinite(Number(value)) ? Number(value) : 0);

  cell.append(lbl, val);
  return cell;
}

function getProductDisplayName(item) {
  const base = String(item.base_name || "").trim();
  const brand = String(item.brand_or_name || "").trim();
  if (base && brand && base.toLowerCase() !== brand.toLowerCase()) {
    return base.toLowerCase().includes(brand.toLowerCase()) ? base : `${brand} (${base})`;
  }
  return brand || base || "Produk";
}

function renderProductCards(products) {
  if (!Array.isArray(products) || products.length === 0) return null;

  const grid = document.createElement("div");
  grid.className = "product-cards";
  grid.setAttribute("aria-label", "Ringkasan stok produk terkait");

  for (const item of products.slice(0, 5)) {
    const card = document.createElement("article");
    card.className = "product-card";

    const head = document.createElement("div");
    head.className = "product-card__head";

    const titleWrap = document.createElement("div");
    const nameEl = document.createElement("h3");
    nameEl.className = "product-card__name";
    nameEl.textContent = getProductDisplayName(item);

    const variantEl = document.createElement("p");
    variantEl.className = "product-card__variant";
    const metaParts = [item.category, item.variant_value].filter(Boolean);
    variantEl.textContent = metaParts.join(" / ") || "Varian standar";

    titleWrap.append(nameEl, variantEl);
    head.append(titleWrap, createStockBadge(item.stock_status));

    const priceEl = document.createElement("div");
    priceEl.className = "product-card__price";
    priceEl.textContent = formatRupiah(item.price);

    const stocksEl = document.createElement("div");
    stocksEl.className = "product-card__stocks";
    stocksEl.append(
      createStockCell("Toko", item.stock_store),
      createStockCell("Gudang", item.stock_inv),
      createStockCell("Rumah", item.stock_home),
      createStockCell("Total", item.total_stock)
    );

    card.append(head, priceEl, stocksEl);
    grid.appendChild(card);
  }

  return grid;
}

function addBubble(text, who = "bot", meta = null, products = null) {
  const row = document.createElement("div");
  row.className = "row" + (who === "user" ? " row--user" : "");

  const bubble = document.createElement("div");
  bubble.className = "bubble";

  if (who === "bot") {
    bubble.innerHTML = renderMarkdownSafe(text);
    if (meta && meta.intent) {
      const badge = document.createElement("div");
      badge.className = "bubble__meta";
      const label = meta.intent === "inventory" ? "Stok & Katalog" : "Asisten Bisnis";
      const latency = Number.isFinite(Number(meta.latency_ms)) ? ` (${meta.latency_ms} ms)` : "";
      badge.textContent = `${label} · ${meta.provider} (${meta.model})${latency}`;
      bubble.appendChild(badge);
    }
  } else {
    bubble.textContent = text;
  }

  row.appendChild(bubble);

  if (who === "bot" && Array.isArray(products) && products.length > 0) {
    const cardsEl = renderProductCards(products);
    if (cardsEl) row.appendChild(cardsEl);
  }

  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return row;
}

function addTyping() {
  const row = document.createElement("div");
  row.className = "row";

  const bubble = document.createElement("div");
  bubble.className = "bubble bubble--typing";

  const label = document.createElement("span");
  label.textContent = "StationeryIQ sedang mengetik";

  const dots = document.createElement("span");
  dots.className = "typing-dots";
  dots.setAttribute("aria-hidden", "true");
  dots.innerHTML = "<span></span><span></span><span></span>";

  bubble.append(label, dots);
  row.appendChild(bubble);
  messagesEl.appendChild(row);
  messagesEl.scrollTop = messagesEl.scrollHeight;
  return row;
}

function showInputError(message) {
  if (!message) {
    inputErrorEl.textContent = "";
    inputErrorEl.hidden = true;
    return;
  }
  inputErrorEl.textContent = message;
  inputErrorEl.hidden = false;
}

function updateCharCount() {
  const len = inputEl.value.length;
  if (len >= 800) {
    charCountEl.textContent = `${len}/${MAX_MESSAGE_LEN}`;
    charCountEl.hidden = false;
  } else {
    charCountEl.textContent = "";
    charCountEl.hidden = true;
  }
}

function validateMessage(rawText) {
  const trimmed = String(rawText ?? "").trim();
  if (!trimmed) {
    return "Silakan tulis pertanyaan terlebih dahulu.";
  }
  if (trimmed.length > MAX_MESSAGE_LEN) {
    return `Pertanyaan maksimal ${MAX_MESSAGE_LEN} karakter.`;
  }
  const alnumCount = trimmed.replace(/[^a-zA-Z0-9]/g, "").length;
  if (alnumCount < 2) {
    return "Tulis minimal 2 huruf atau angka, misalnya nama barang atau ukuran seragam.";
  }
  return "";
}

function setBusy(busy) {
  isSending = busy;
  inputEl.disabled = busy;
  sendBtn.disabled = busy;
  sendBtn.textContent = busy ? "Mengirim..." : "Kirim";
  newChatBtn.disabled = busy;

  for (const btn of document.querySelectorAll(".chips button, .low-stock-btn, .quick-prompt")) {
    btn.disabled = busy;
  }
}

function setSidebarOpen(open) {
  sidebarPanelEl.classList.toggle("sidebar--open", open);
  sidebarToggleBtn.setAttribute("aria-expanded", String(open));
}

function closeMobileSidebarIfNeeded() {
  if (window.innerWidth < 640) {
    setSidebarOpen(false);
  }
}

async function fetchJsonWithTimeout(url, options = {}, timeoutMs = META_TIMEOUT_MS) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const res = await fetch(url, { ...options, signal: controller.signal });
    if (!res.ok) {
      throw new Error(`HTTP ${res.status}`);
    }
    return await res.json();
  } finally {
    clearTimeout(timer);
  }
}

async function loadStatus() {
  statusEl.textContent = "Memeriksa server...";
  statusEl.className = "status status--loading";
  try {
    const data = await fetchJsonWithTimeout(`${API_BASE}/api/v1/health`);
    if (data.status === "ok") {
      const dbTag = data.db === "mock" ? "mode mock" : "supabase";
      statusEl.textContent = `Terhubung (${dbTag})`;
      statusEl.title = `DB: ${data.db} | LLM: ${data.llm_provider} (${data.llm_model})`;
      statusEl.className = "status status--on";
    } else {
      statusEl.textContent = "Server bermasalah";
      statusEl.className = "status status--off";
    }
  } catch {
    statusEl.textContent = "Server tidak terjangkau";
    statusEl.className = "status status--off";
  }
}

async function loadKategori() {
  kategoriEl.innerHTML = '<li class="sidebar__state">Memuat kategori...</li>';
  try {
    const data = await fetchJsonWithTimeout(`${API_BASE}/api/v1/categories`);
    const items = Array.isArray(data.items) ? data.items : [];
    kategoriEl.innerHTML = "";

    if (items.length === 0) {
      kategoriEl.innerHTML = '<li class="sidebar__state">Belum ada kategori tersedia.</li>';
      return;
    }

    for (const nama of items) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = nama;
      btn.disabled = isSending;
      btn.addEventListener("click", () => {
        closeMobileSidebarIfNeeded();
        send(`Cek stok ${nama} yang tersedia`);
      });
      li.appendChild(btn);
      kategoriEl.appendChild(li);
    }
  } catch {
    kategoriEl.innerHTML = "";
    const li = document.createElement("li");
    li.className = "sidebar__state";
    li.textContent = "Gagal memuat daftar kategori.";
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "retry-btn";
    retry.textContent = "Muat ulang";
    retry.addEventListener("click", loadKategori);
    li.appendChild(document.createElement("br"));
    li.appendChild(retry);
    kategoriEl.appendChild(li);
  }
}

async function loadLowStock() {
  lowStockListEl.innerHTML = '<li class="sidebar__state">Memuat data stok...</li>';
  lowStockCountEl.hidden = true;
  try {
    const data = await fetchJsonWithTimeout(`${API_BASE}/api/v1/products/low-stock?limit=8`);
    const items = Array.isArray(data.items) ? data.items : [];
    lowStockListEl.innerHTML = "";

    if (items.length === 0) {
      lowStockListEl.innerHTML = '<li class="sidebar__state">Semua stok terpantau aman.</li>';
      return;
    }

    lowStockCountEl.textContent = String(data.count ?? items.length);
    lowStockCountEl.hidden = false;

    for (const item of items) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "low-stock-btn";
      btn.disabled = isSending;

      const top = document.createElement("span");
      top.className = "low-stock-btn__top";

      const name = document.createElement("span");
      name.className = "low-stock-btn__name";
      name.textContent = getProductDisplayName(item);

      top.append(name, createStockBadge(item.stock_status));

      const sub = document.createElement("span");
      sub.className = "low-stock-btn__sub";
      const variant = item.variant_value ? `${item.variant_value} · ` : "";
      sub.textContent = `${variant}Total stok: ${item.total_stock} pcs`;

      btn.append(top, sub);
      btn.addEventListener("click", () => {
        closeMobileSidebarIfNeeded();
        const query = item.variant_value
          ? `Cek stok ${item.brand_or_name || item.base_name} ${item.variant_value}`
          : `Cek stok ${item.brand_or_name || item.base_name}`;
        send(query);
      });

      li.appendChild(btn);
      lowStockListEl.appendChild(li);
    }
  } catch {
    lowStockListEl.innerHTML = "";
    const li = document.createElement("li");
    li.className = "sidebar__state";
    li.textContent = "Gagal memuat peringatan stok.";
    const retry = document.createElement("button");
    retry.type = "button";
    retry.className = "retry-btn";
    retry.textContent = "Muat ulang";
    retry.addEventListener("click", loadLowStock);
    li.appendChild(document.createElement("br"));
    li.appendChild(retry);
    lowStockListEl.appendChild(li);
  }
}

function showWelcomeMessage() {
  addBubble(
    "Halo! Saya StationeryIQ, asisten Toko Anugerah. Tulis nama barang, ukuran seragam, atau klik kategori di samping untuk mengecek stok dan harga."
  );
  quickPromptsEl.hidden = false;
}

async function loadHistory() {
  messagesEl.innerHTML = "";
  try {
    const params = new URLSearchParams({ session_id: sessionId, limit: "12" });
    const data = await fetchJsonWithTimeout(`${API_BASE}/api/v1/chat/history?${params}`);
    const chronological = [...(data.items || [])].reverse();
    if (chronological.length === 0) {
      showWelcomeMessage();
      return;
    }
    quickPromptsEl.hidden = true;
    for (const turn of chronological) {
      if (turn.user_query) addBubble(turn.user_query, "user");
      if (turn.bot_reply) addBubble(turn.bot_reply, "bot");
    }
  } catch {
    showWelcomeMessage();
  }
}

function resetSession() {
  if (isSending) return;
  sessionId = generateSessionId();
  try {
    localStorage.setItem(SESSION_KEY, sessionId);
  } catch {
    // Abaikan jika browser memblokir localStorage
  }
  inputEl.value = "";
  updateCharCount();
  messagesEl.innerHTML = "";
  showInputError("");
  showWelcomeMessage();
  inputEl.focus();
}

async function send(text) {
  if (isSending) return;

  const validationError = validateMessage(text);
  if (validationError) {
    showInputError(validationError);
    inputEl.focus();
    return;
  }

  const pesan = text.trim();
  showInputError("");
  quickPromptsEl.hidden = true;
  setBusy(true);
  addBubble(pesan, "user");
  const typing = addTyping();

  try {
    const data = await fetchJsonWithTimeout(
      `${API_BASE}/api/v1/chat`,
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, message: pesan }),
      },
      CHAT_TIMEOUT_MS
    );
    typing.remove();
    addBubble(
      data.answer || "Maaf, jawaban dari server kosong. Silakan coba lagi.",
      "bot",
      data.meta,
      data.matched_products
    );
  } catch (err) {
    typing.remove();
    const isTimeout = err && err.name === "AbortError";
    const fallbackText = isTimeout
      ? "Permintaan melebihi batas waktu tunggu. Silakan coba kirim ulang pertanyaan Anda."
      : "Maaf, sedang ada gangguan koneksi ke server. Pastikan server aktif lalu coba lagi.";
    addBubble(fallbackText, "bot");
  } finally {
    setBusy(false);
    inputEl.focus();
  }
}

formEl.addEventListener("submit", (e) => {
  e.preventDefault();
  const teks = inputEl.value;
  const err = validateMessage(teks);
  if (err) {
    showInputError(err);
    inputEl.focus();
    return;
  }
  inputEl.value = "";
  updateCharCount();
  send(teks);
});

inputEl.addEventListener("input", () => {
  if (!inputErrorEl.hidden) {
    showInputError("");
  }
  updateCharCount();
});

newChatBtn.addEventListener("click", resetSession);

sidebarToggleBtn.addEventListener("click", () => {
  const isOpen = sidebarToggleBtn.getAttribute("aria-expanded") === "true";
  setSidebarOpen(!isOpen);
});

document.addEventListener("keydown", (e) => {
  if (e.key === "Escape" && sidebarToggleBtn.getAttribute("aria-expanded") === "true") {
    setSidebarOpen(false);
    sidebarToggleBtn.focus();
  }
});

for (const btn of document.querySelectorAll(".quick-prompt")) {
  btn.addEventListener("click", () => {
    const prompt = btn.getAttribute("data-prompt") || btn.textContent || "";
    send(prompt);
  });
}

loadStatus();
loadKategori();
loadLowStock();
loadHistory();
