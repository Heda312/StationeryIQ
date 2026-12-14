// StationeryIQ — Referensi Integrasi Frontend resmi untuk API `/api/v1/*`.
// Fitur: persistent session_id (localStorage), riwayat chat, render Markdown aman, & dual-intent badge.

const API_BASE = (window.STATIONERYIQ_API || "http://127.0.0.1:8000").replace(/\/$/, "");
const SESSION_KEY = "stationeryiq_session_id";

const messages = document.getElementById("messages");
const form = document.getElementById("chat-form");
const input = document.getElementById("input");
const statusEl = document.getElementById("status");
const kategoriEl = document.getElementById("kategori");

function getOrCreateSessionId() {
  let sid = localStorage.getItem(SESSION_KEY);
  if (!sid) {
    const idPart = typeof crypto !== "undefined" && crypto.randomUUID
      ? crypto.randomUUID()
      : `${Date.now()}-${Math.random().toString(36).slice(2, 8)}`;
    sid = `anugrah-${idPart}`;
    localStorage.setItem(SESSION_KEY, sid);
  }
  return sid;
}

const sessionId = getOrCreateSessionId();

function escapeHtml(raw) {
  return String(raw || "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;");
}

function renderMarkdownSafe(text) {
  const escaped = escapeHtml(text).replace(/\*\*(.+?)\*\*/g, "<strong>$1</strong>");
  const lines = escaped.split(/\r?\n/);
  const parts = [];
  let inList = false;

  for (const line of lines) {
    const bulletMatch = line.match(/^\s*[-*]\s+(.*)$/);
    if (bulletMatch) {
      if (!inList) {
        parts.push('<ul class="md-list">');
        inList = true;
      }
      parts.push(`<li>${bulletMatch[1]}</li>`);
    } else {
      if (inList) {
        parts.push("</ul>");
        inList = false;
      }
      if (line.trim()) {
        parts.push(`<p class="md-p">${line}</p>`);
      }
    }
  }
  if (inList) parts.push("</ul>");
  return parts.join("");
}

function addBubble(text, who = "bot", meta = null) {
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
      badge.textContent = `${label} · ${meta.provider} (${meta.model})`;
      bubble.appendChild(badge);
    }
  } else {
    bubble.textContent = text;
  }

  row.appendChild(bubble);
  messages.appendChild(row);
  messages.scrollTop = messages.scrollHeight;
  return row;
}

function addTyping() {
  const row = addBubble("StationeryIQ sedang mengetik…", "bot");
  row.firstChild.classList.add("bubble--typing");
  return row;
}

async function safeJson(res) {
  if (!res.ok) throw new Error(`HTTP ${res.status}`);
  return res.json();
}

async function loadStatus() {
  try {
    const data = await safeJson(await fetch(`${API_BASE}/api/v1/health`));
    statusEl.textContent =
      data.status === "ok"
        ? `terhubung · ${data.llm_provider} (${data.llm_model})`
        : "bermasalah";
    statusEl.className = "status status--on";
  } catch {
    statusEl.textContent = "server mati";
    statusEl.className = "status status--off";
  }
}

async function loadKategori() {
  try {
    const data = await safeJson(await fetch(`${API_BASE}/api/v1/categories`));
    kategoriEl.innerHTML = "";
    for (const nama of data.items) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.textContent = nama;
      btn.addEventListener("click", () => send(`Cek stok ${nama} yang tersedia`));
      li.appendChild(btn);
      kategoriEl.appendChild(li);
    }
  } catch {
    kategoriEl.innerHTML = "<li>Gagal memuat kategori</li>";
  }
}

async function loadHistory() {
  try {
    const params = new URLSearchParams({ session_id: sessionId, limit: "12" });
    const data = await safeJson(await fetch(`${API_BASE}/api/v1/chat/history?${params}`));
    const chronological = [...(data.items || [])].reverse();
    if (chronological.length === 0) {
      addBubble(
        "Halo! Saya StationeryIQ. Mau cek stok/harga produk atau diskusi seputar operasional Toko Anugrah hari ini?"
      );
      return;
    }
    for (const turn of chronological) {
      if (turn.user_query) addBubble(turn.user_query, "user");
      if (turn.bot_reply) addBubble(turn.bot_reply, "bot");
    }
  } catch {
    addBubble(
      "Halo! Saya StationeryIQ. Mau cek stok/harga produk atau diskusi seputar operasional Toko Anugrah hari ini?"
    );
  }
}

async function send(text) {
  const pesan = text.trim();
  if (!pesan) return;
  addBubble(pesan, "user");
  const typing = addTyping();
  try {
    const data = await safeJson(
      await fetch(`${API_BASE}/api/v1/chat`, {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, message: pesan }),
      })
    );
    typing.remove();
    addBubble(data.answer ?? "(jawaban kosong)", "bot", data.meta);
  } catch {
    typing.remove();
    addBubble("Maaf, sedang ada gangguan koneksi ke server. Coba lagi ya.", "bot");
  }
}

form.addEventListener("submit", (e) => {
  e.preventDefault();
  const teks = input.value;
  input.value = "";
  send(teks);
});

loadStatus();
loadKategori();
loadHistory();
