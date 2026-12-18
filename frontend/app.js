// StationeryIQ v2 — TailwindAdmin Inventory Management + Safe AI Sidekick
// Fitur: Dashboard KPI & Chart.js, CRUD Inventory 3-lokasi, Impor/Ekspor CSV & Excel,
// Proteksi PIN Admin opsional, Light/Dark Mode, & Slide-over Chatbot dengan CRUD Wajib Konfirmasi.

const API_BASE = String(window.STATIONERYIQ_API ?? "").replace(/\/$/, "");
const SESSION_KEY = "stationeryiq_session_id";
const THEME_KEY = "stationeryiq_theme";
const ADMIN_TOKEN_KEY = "stationeryiq_admin_token";
const MAX_MESSAGE_LEN = 1000;
const CHAT_TIMEOUT_MS = 65000;
const META_TIMEOUT_MS = 15000;

// =============================================================================
// 1. State Global
// =============================================================================

const state = {
  currentView: "dashboard",
  drawerOpen: false,
  products: [],
  categories: [],
  health: null,
  auth: {
    pinRequired: false,
    unlocked: true,
    token: (() => {
      try {
        return sessionStorage.getItem(ADMIN_TOKEN_KEY) || "";
      } catch {
        return "";
      }
    })(),
    pendingCallback: null,
  },
  invFilters: {
    q: "",
    dataset: "",
    category: "",
    status: "",
    sort: "sku_asc",
    page: 1,
    pageSize: 25,
  },
  lowStockFilter: "ALL",
  stockModal: {
    variantId: "",
    mode: "delta",
    current: { stock_store: 0, stock_inv: 0, stock_home: 0 },
  },
  deleteTarget: null,
  importPreview: null,
  isSendingChat: false,
  charts: {
    categoryBar: null,
    stockHealth: null,
  },
};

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

// =============================================================================
// 2. DOM References
// =============================================================================

const $ = (id) => document.getElementById(id);

const els = {
  sidebar: $("app-sidebar"),
  sidebarBackdrop: $("sidebar-backdrop"),
  sidebarOpenBtn: $("sidebar-open-btn"),
  sidebarCloseBtn: $("sidebar-close-btn"),
  navSkuBadge: $("nav-sku-badge"),
  navLowBadge: $("nav-low-badge"),
  sidebarDbPill: $("sidebar-db-pill"),
  sidebarAiInfo: $("sidebar-ai-info"),
  sidebarSyncBtn: $("sidebar-sync-btn"),
  sidebarSyncLabel: $("sidebar-sync-label"),

  topbarTitle: $("topbar-title"),
  topbarSubtitle: $("topbar-subtitle"),
  globalSearchForm: $("global-search-form"),
  globalSearchInput: $("global-search-input"),
  statusPill: $("status-pill"),
  statusDot: $("status-dot"),
  statusText: $("status-text"),
  pinStatusBtn: $("pin-status-btn"),
  pinStatusLabel: $("pin-status-label"),
  themeToggleBtn: $("theme-toggle-btn"),
  iconSun: $("icon-sun"),
  iconMoon: $("icon-moon"),
  openChatDrawerBtn: $("open-chat-drawer-btn"),

  // Dashboard
  kpiTotalSku: $("kpi-total-sku"),
  kpiSkuSub: $("kpi-sku-sub"),
  kpiTotalUnits: $("kpi-total-units"),
  kpiUnitsSub: $("kpi-units-sub"),
  kpiTotalValue: $("kpi-total-value"),
  kpiValueSub: $("kpi-value-sub"),
  kpiAlertCount: $("kpi-alert-count"),
  kpiAlertSub: $("kpi-alert-sub"),
  chartDatasetFilter: $("chart-dataset-filter"),
  legendOk: $("legend-ok"),
  legendWarn: $("legend-warn"),
  legendOut: $("legend-out"),
  dashboardLowStockBody: $("dashboard-low-stock-body"),
  dashCategoryCount: $("dash-category-count"),
  dashCategoryChips: $("dash-category-chips"),

  // Inventory
  invSyncBtn: $("inv-sync-btn"),
  invSyncText: $("inv-sync-text"),
  exportMenuBtn: $("export-menu-btn"),
  exportMenu: $("export-menu"),
  invSearch: $("inv-search"),
  invFilterDataset: $("inv-filter-dataset"),
  invFilterCategory: $("inv-filter-category"),
  invFilterStatus: $("inv-filter-status"),
  invSort: $("inv-sort"),
  invResetFilters: $("inv-reset-filters"),
  invTableBody: $("inv-table-body"),
  invPaginationInfo: $("inv-pagination-info"),
  invPageSize: $("inv-page-size"),
  invPrevPage: $("inv-prev-page"),
  invNextPage: $("inv-next-page"),
  invPageNum: $("inv-page-num"),

  // Low stock view
  lowStockTableBody: $("low-stock-table-body"),

  // Chat Drawer & Full Mount
  chatDrawer: $("chat-drawer"),
  chatDrawerBackdrop: $("chat-drawer-backdrop"),
  chatDrawerSlot: $("chat-drawer-slot"),
  chatFullSlot: $("chat-full-slot"),
  chatWidget: $("chat-widget"),
  chatExpandBtn: $("chat-expand-btn"),
  chatCloseBtn: $("chat-close-btn"),
  newChatBtn: $("new-chat-btn"),
  fullchatCategoryChips: $("fullchat-category-chips"),
  messages: $("messages"),
  quickPrompts: $("quick-prompts"),
  chatForm: $("chat-form"),
  input: $("input"),
  sendBtn: $("send-btn"),
  inputError: $("input-error"),
  charCount: $("char-count"),

  // Modals
  productForm: $("product-form"),
  pfMode: $("pf-mode"),
  pfOriginalVid: $("pf-original-vid"),
  pfTitle: $("product-modal-title"),
  pfSub: $("product-modal-sub"),
  pfDataset: $("pf-dataset"),
  pfCategory: $("pf-category"),
  categoryDatalist: $("category-datalist"),
  pfBrand: $("pf-brand"),
  pfVariant: $("pf-variant"),
  pfBase: $("pf-base"),
  pfPrice: $("pf-price"),
  pfStockStore: $("pf-stock-store"),
  pfStockInv: $("pf-stock-inv"),
  pfStockHome: $("pf-stock-home"),
  pfMinStock: $("pf-min-stock"),
  pfIdGroup: $("pf-id-group"),
  pfVid: $("pf-vid"),
  pfPid: $("pf-pid"),
  pfError: $("pf-error"),
  pfSubmitBtn: $("pf-submit-btn"),

  stockForm: $("stock-form"),
  sfVid: $("sf-vid"),
  stockModalItem: $("stock-modal-item"),
  sfStore: $("sf-store"),
  sfInv: $("sf-inv"),
  sfHome: $("sf-home"),
  sfStoreCur: $("sf-store-cur"),
  sfInvCur: $("sf-inv-cur"),
  sfHomeCur: $("sf-home-cur"),
  sfPreview: $("sf-preview"),
  sfError: $("sf-error"),
  sfSubmitBtn: $("sf-submit-btn"),

  deleteModalDesc: $("delete-modal-desc"),
  deleteConfirmBtn: $("delete-confirm-btn"),

  importUploadForm: $("import-upload-form"),
  importFileInput: $("import-file-input"),
  importPreviewBtn: $("import-preview-btn"),
  importError: $("import-error"),
  importPreviewPanel: $("import-preview-panel"),
  impStatTotal: $("imp-stat-total"),
  impStatNew: $("imp-stat-new"),
  impStatUpd: $("imp-stat-upd"),
  impStatErr: $("imp-stat-err"),
  impErrorsBox: $("imp-errors-box"),
  impErrorsList: $("imp-errors-list"),
  impPreviewBody: $("imp-preview-body"),
  importCommitBtn: $("import-commit-btn"),

  pinForm: $("pin-form"),
  pinInput: $("pin-input"),
  pinError: $("pin-error"),
  pinSubmitBtn: $("pin-submit-btn"),

  toastStack: $("toast-stack"),
};

// =============================================================================
// 3. Utilities, Formatting, Toast, & Safe Markdown
// =============================================================================

function escapeHtml(raw) {
  return String(raw ?? "")
    .replace(/&/g, "&amp;")
    .replace(/</g, "&lt;")
    .replace(/>/g, "&gt;")
    .replace(/"/g, "&quot;")
    .replace(/'/g, "&#39;");
}

function formatRupiah(price) {
  const num = Number(price);
  if (!Number.isFinite(num)) return "Rp0";
  return `Rp${Math.round(num).toLocaleString("id-ID")}`;
}

function formatNumber(n) {
  const num = Number(n);
  return Number.isFinite(num) ? Math.round(num).toLocaleString("id-ID") : "0";
}

function formatInlineMarkdown(escapedLine) {
  return escapedLine
    .replace(/`([^`]+?)`/g, '<code class="px-1 py-0.5 rounded bg-slate-100 dark:bg-slate-700 text-[11px] font-mono">$1</code>')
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
        parts.push('<ol class="md-list list-decimal">');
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

function getProductDisplayName(item) {
  const base = String(item.base_name || "").trim();
  const brand = String(item.brand_or_name || "").trim();
  if (base && brand && base.toLowerCase() !== brand.toLowerCase()) {
    return base.toLowerCase().includes(brand.toLowerCase()) ? base : `${brand} (${base})`;
  }
  return brand || base || "Produk";
}

function statusBadgeHtml(status) {
  const norm = String(status || "TERSEDIA").toUpperCase();
  const cls =
    norm === "HABIS"
      ? "badge-habis"
      : norm === "MENIPIS"
        ? "badge-menipis"
        : "badge-tersedia";
  return `<span class="badge-status ${cls}">${escapeHtml(norm)}</span>`;
}

function datasetBadgeHtml(ds) {
  const up = String(ds || "ATK").toUpperCase();
  if (up === "SERAGAM") {
    return '<span class="px-1.5 py-0.5 rounded text-[10px] font-bold bg-secondary-light text-sky-700 dark:bg-secondary/20 dark:text-sky-300">SERAGAM</span>';
  }
  return '<span class="px-1.5 py-0.5 rounded text-[10px] font-bold bg-primary-light text-primary dark:bg-primary/20">ATK</span>';
}

function showToast(message, type = "info") {
  const el = document.createElement("div");
  const styles = {
    success: "bg-emerald-600 text-white",
    error: "bg-rose-600 text-white",
    warning: "bg-amber-500 text-white",
    info: "bg-ink text-white dark:bg-slate-700",
  };
  el.className = `pointer-events-auto px-4 py-3 rounded-xl shadow-soft text-xs font-semibold flex items-start justify-between gap-3 transition-all ${styles[type] || styles.info}`;
  el.innerHTML = `<span class="leading-relaxed">${escapeHtml(message)}</span>`;
  els.toastStack.appendChild(el);
  setTimeout(() => {
    el.style.opacity = "0";
    el.style.transform = "translateY(6px)";
    setTimeout(() => el.remove(), 220);
  }, 4200);
}

// =============================================================================
// 4. HTTP Client + Admin PIN Auth Headers
// =============================================================================

function buildAuthHeaders(extra = {}) {
  const headers = { ...extra };
  if (state.auth.token) {
    headers["X-Admin-Token"] = state.auth.token;
  }
  return headers;
}

async function apiFetch(path, options = {}, timeoutMs = META_TIMEOUT_MS) {
  const controller = new AbortController();
  const timer = setTimeout(() => controller.abort(), timeoutMs);
  try {
    const mergedHeaders = buildAuthHeaders(options.headers || {});
    const res = await fetch(`${API_BASE}${path}`, {
      ...options,
      headers: mergedHeaders,
      signal: controller.signal,
    });
    const text = await res.text();
    let json = null;
    try {
      json = text ? JSON.parse(text) : null;
    } catch {
      json = null;
    }
    if (!res.ok) {
      const detail = (json && (json.detail || json.message)) || `HTTP ${res.status}`;
      const err = new Error(typeof detail === "string" ? detail : JSON.stringify(detail));
      err.status = res.status;
      throw err;
    }
    return json;
  } finally {
    clearTimeout(timer);
  }
}

function updatePinUi() {
  if (!state.auth.pinRequired) {
    els.pinStatusBtn.classList.add("hidden");
    els.pinStatusBtn.classList.remove("inline-flex");
    return;
  }
  els.pinStatusBtn.classList.remove("hidden");
  els.pinStatusBtn.classList.add("inline-flex");
  if (state.auth.unlocked) {
    els.pinStatusBtn.className =
      "inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-semibold border border-emerald-200 dark:border-emerald-500/30 bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 transition-colors";
    els.pinStatusLabel.textContent = "Admin Terbuka";
    els.pinStatusBtn.title = "Klik untuk mengunci kembali sesi admin";
  } else {
    els.pinStatusBtn.className =
      "inline-flex items-center gap-1.5 px-2.5 py-1.5 rounded-xl text-xs font-semibold border border-amber-200 dark:border-amber-500/30 bg-amber-50 dark:bg-amber-500/15 text-amber-700 dark:text-amber-300 transition-colors";
    els.pinStatusLabel.textContent = "Terkunci (PIN)";
    els.pinStatusBtn.title = "Klik untuk memasukkan PIN Admin";
  }
}

async function loadAuthStatus() {
  try {
    const data = await apiFetch("/api/v1/auth/status");
    state.auth.pinRequired = Boolean(data.pin_required);
    state.auth.unlocked = Boolean(data.unlocked);
    if (state.auth.pinRequired && !state.auth.unlocked && state.auth.token) {
      state.auth.token = "";
      try {
        sessionStorage.removeItem(ADMIN_TOKEN_KEY);
      } catch {
        // abaikan
      }
    }
  } catch {
    // abaikan jika server sedang offline
  }
  updatePinUi();
}

function ensureAdminUnlocked(callback) {
  if (!state.auth.pinRequired || state.auth.unlocked) {
    callback();
    return;
  }
  state.auth.pendingCallback = callback;
  els.pinInput.value = "";
  els.pinError.classList.add("hidden");
  openModal("pin-modal");
  setTimeout(() => els.pinInput.focus(), 60);
}

// =============================================================================
// 5. Theme (Light / Dark Mode) + Navigation + Drawer
// =============================================================================

function applyTheme(theme) {
  const isDark = theme === "dark";
  document.documentElement.classList.toggle("dark", isDark);
  els.iconSun.classList.toggle("hidden", !isDark);
  els.iconMoon.classList.toggle("hidden", isDark);
  try {
    localStorage.setItem(THEME_KEY, isDark ? "dark" : "light");
  } catch {
    // abaikan
  }
  // Render ulang chart agar warna grid & label ikut tema
  if (state.products.length > 0) {
    renderDashboardCharts();
  }
}

function initTheme() {
  let saved = "light";
  try {
    saved = localStorage.getItem(THEME_KEY) || "light";
  } catch {
    saved = "light";
  }
  applyTheme(saved);
}

const VIEW_META = {
  dashboard: {
    title: "Dashboard Ringkasan",
    subtitle: "Ringkasan stok real-time ATK & Seragam Sekolah",
  },
  inventory: {
    title: "Manajemen Inventory",
    subtitle: "CRUD lengkap, penyesuaian stok 3 lokasi, & impor/ekspor CSV/Excel",
  },
  "low-stock": {
    title: "Stok Menipis & Habis",
    subtitle: "Prioritas restock cepat untuk barang di bawah batas minimum",
  },
  "ai-chat": {
    title: "Asisten AI StationeryIQ",
    subtitle: "Cek stok, analisis bisnis, & eksekusi CRUD dengan konfirmasi wajib",
  },
};

function mountChatWidget(targetMode) {
  if (targetMode === "full") {
    if (els.chatWidget.parentElement !== els.chatFullSlot) {
      els.chatFullSlot.appendChild(els.chatWidget);
    }
    els.chatExpandBtn.classList.add("hidden");
    els.chatCloseBtn.classList.add("hidden");
  } else {
    if (els.chatWidget.parentElement !== els.chatDrawerSlot) {
      els.chatDrawerSlot.appendChild(els.chatWidget);
    }
    els.chatExpandBtn.classList.remove("hidden");
    els.chatCloseBtn.classList.remove("hidden");
  }
}

function openChatDrawer() {
  if (state.currentView === "ai-chat") {
    els.input.focus();
    return;
  }
  mountChatWidget("drawer");
  state.drawerOpen = true;
  els.chatDrawerBackdrop.classList.remove("hidden");
  els.chatDrawer.classList.remove("translate-x-full");
  setTimeout(() => {
    els.messages.scrollTop = els.messages.scrollHeight;
    els.input.focus();
  }, 150);
}

function closeChatDrawer() {
  state.drawerOpen = false;
  els.chatDrawer.classList.add("translate-x-full");
  els.chatDrawerBackdrop.classList.add("hidden");
}

function setMobileSidebar(open) {
  els.sidebar.classList.toggle("-translate-x-full", !open);
  els.sidebarBackdrop.classList.toggle("hidden", !open);
}

function switchView(viewName) {
  if (!VIEW_META[viewName]) viewName = "dashboard";
  state.currentView = viewName;

  for (const section of document.querySelectorAll(".view-section")) {
    section.classList.toggle("hidden", section.id !== `view-${viewName}`);
  }
  for (const btn of document.querySelectorAll("[data-nav]")) {
    if (btn.classList.contains("nav-item")) {
      btn.classList.toggle("is-active", btn.getAttribute("data-nav") === viewName);
    }
  }

  els.topbarTitle.textContent = VIEW_META[viewName].title;
  els.topbarSubtitle.textContent = VIEW_META[viewName].subtitle;

  if (viewName === "ai-chat") {
    closeChatDrawer();
    mountChatWidget("full");
    setTimeout(() => {
      els.messages.scrollTop = els.messages.scrollHeight;
      els.input.focus();
    }, 60);
  } else {
    mountChatWidget("drawer");
  }

  if (viewName === "dashboard" && state.products.length > 0) {
    renderDashboardCharts();
  }
  setMobileSidebar(false);
}

function openModal(id) {
  const modal = $(id);
  if (modal) modal.classList.remove("hidden");
}

function closeModal(id) {
  const modal = $(id);
  if (modal) modal.classList.add("hidden");
}

// =============================================================================
// 6. Data Loading (Health, Products, Categories)
// =============================================================================

async function loadHealth() {
  try {
    const data = await apiFetch("/api/v1/health");
    state.health = data;
    const isMock = data.db === "mock";
    els.statusDot.className = "w-2 h-2 rounded-full bg-emerald-500";
    els.statusText.textContent = isMock ? "Terhubung (Mock)" : "Terhubung (Supabase)";
    els.statusPill.title = `DB: ${data.db} | LLM: ${data.llm_provider} (${data.llm_model}) | Embed: ${data.embedding_provider} (${data.embedding_model})`;
    els.sidebarDbPill.textContent = isMock ? "MOCK" : "SUPABASE";
    els.sidebarAiInfo.textContent = `LLM: ${data.llm_model} · Embed: ${data.embedding_model}`;

    const missing = Number(data.missing_embeddings || 0);
    if (missing > 0) {
      els.sidebarSyncBtn.classList.remove("hidden");
      els.sidebarSyncLabel.textContent = `Sync ${missing} Embedding`;
      els.invSyncBtn.classList.remove("hidden");
      els.invSyncText.textContent = `Sync ${missing} Embedding`;
    } else {
      els.sidebarSyncBtn.classList.add("hidden");
      els.invSyncBtn.classList.add("hidden");
    }
  } catch {
    els.statusDot.className = "w-2 h-2 rounded-full bg-rose-500";
    els.statusText.textContent = "Server Offline";
    els.sidebarDbPill.textContent = "OFFLINE";
    els.sidebarAiInfo.textContent = "Tidak dapat menjangkau backend FastAPI.";
  }
}

async function refreshAllInventoryData() {
  try {
    const [prodRes, catRes] = await Promise.all([
      apiFetch("/api/v1/products?limit=1000"),
      apiFetch("/api/v1/categories"),
    ]);
    state.products = Array.isArray(prodRes.items) ? prodRes.items : [];
    state.categories = Array.isArray(catRes.items) ? catRes.items : [];

    populateCategoryControls();
    renderDashboard();
    renderInventoryTable();
    renderLowStockTable();
    await loadHealth();
  } catch (err) {
    showToast(`Gagal memuat data inventory: ${err.message}`, "error");
  }
}

function populateCategoryControls() {
  // Filter select di Inventory
  const prevCat = els.invFilterCategory.value;
  els.invFilterCategory.innerHTML =
    '<option value="">Semua Kategori</option>' +
    state.categories
      .map((c) => `<option value="${escapeHtml(c)}">${escapeHtml(c)}</option>`)
      .join("");
  if (state.categories.includes(prevCat)) {
    els.invFilterCategory.value = prevCat;
  }

  // Datalist untuk form Create/Edit
  els.categoryDatalist.innerHTML = state.categories
    .map((c) => `<option value="${escapeHtml(c)}"></option>`)
    .join("");

  // Chips kategori di Dashboard & Full AI Chat
  els.dashCategoryCount.textContent = String(state.categories.length);
  const chipHtml = state.categories
    .slice(0, 14)
    .map(
      (c) =>
        `<button type="button" data-cat-jump="${escapeHtml(c)}" class="px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-primary-light hover:text-primary dark:hover:bg-primary/20 text-[11px] font-semibold text-ink-muted dark:text-ink-darkMuted transition-colors">${escapeHtml(c)}</button>`
    )
    .join("");
  els.dashCategoryChips.innerHTML = chipHtml || '<span class="text-xs text-ink-muted">Belum ada kategori</span>';

  const chatChipHtml = state.categories
    .map(
      (c) =>
        `<button type="button" data-chat-cat="${escapeHtml(c)}" class="px-2.5 py-1 rounded-lg bg-slate-100 dark:bg-slate-800 hover:bg-primary-light hover:text-primary dark:hover:bg-primary/20 text-[11px] font-semibold text-ink-muted dark:text-ink-darkMuted transition-colors">${escapeHtml(c)}</button>`
    )
    .join("");
  els.fullchatCategoryChips.innerHTML = chatChipHtml;
}

// =============================================================================
// 7. Render Dashboard KPIs, Charts (Chart.js), & Critical Table
// =============================================================================

function renderDashboard() {
  const items = state.products;
  const totalSku = items.length;
  let atkCount = 0;
  let serCount = 0;
  let storeUnits = 0;
  let invUnits = 0;
  let homeUnits = 0;
  let totalValue = 0;
  let okCount = 0;
  let warnCount = 0;
  let outCount = 0;

  for (const p of items) {
    if (String(p.dataset_type).toUpperCase() === "SERAGAM") serCount += 1;
    else atkCount += 1;

    const st = Number(p.stock_store || 0);
    const inv = Number(p.stock_inv || 0);
    const hm = Number(p.stock_home || 0);
    const tot = Number(p.total_stock || 0);
    storeUnits += st;
    invUnits += inv;
    homeUnits += hm;
    totalValue += Number(p.price || 0) * tot;

    const status = String(p.stock_status || "TERSEDIA").toUpperCase();
    if (status === "HABIS") outCount += 1;
    else if (status === "MENIPIS") warnCount += 1;
    else okCount += 1;
  }

  const alertTotal = outCount + warnCount;
  els.navSkuBadge.textContent = String(totalSku);
  if (alertTotal > 0) {
    els.navLowBadge.textContent = String(alertTotal);
    els.navLowBadge.classList.remove("hidden");
  } else {
    els.navLowBadge.classList.add("hidden");
  }

  els.kpiTotalSku.textContent = formatNumber(totalSku);
  els.kpiSkuSub.textContent = `${formatNumber(atkCount)} ATK · ${formatNumber(serCount)} Seragam`;

  els.kpiTotalUnits.textContent = `${formatNumber(storeUnits + invUnits + homeUnits)} pcs`;
  els.kpiUnitsSub.textContent = `Toko ${formatNumber(storeUnits)} · Gudang ${formatNumber(invUnits)} · Rumah ${formatNumber(homeUnits)}`;

  els.kpiTotalValue.textContent = formatRupiah(totalValue);
  els.kpiValueSub.textContent = `${formatNumber(okCount)} varian berstatus TERSEDIA`;

  els.kpiAlertCount.textContent = formatNumber(alertTotal);
  els.kpiAlertSub.textContent = `${formatNumber(outCount)} Habis · ${formatNumber(warnCount)} Menipis`;

  els.legendOk.textContent = formatNumber(okCount);
  els.legendWarn.textContent = formatNumber(warnCount);
  els.legendOut.textContent = formatNumber(outCount);

  renderDashboardCharts(okCount, warnCount, outCount);

  // Top 6 critical items
  const critical = items
    .filter((p) => p.stock_status === "HABIS" || p.stock_status === "MENIPIS")
    .sort((a, b) => Number(a.total_stock || 0) - Number(b.total_stock || 0))
    .slice(0, 6);

  if (critical.length === 0) {
    els.dashboardLowStockBody.innerHTML =
      '<tr><td colspan="5" class="py-8 text-center text-xs text-emerald-600 dark:text-emerald-400 font-semibold">Semua stok terpantau aman di atas batas minimum.</td></tr>';
  } else {
    els.dashboardLowStockBody.innerHTML = critical
      .map(
        (item) => `
      <tr class="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition-colors">
        <td class="py-3 px-5">
          <div class="font-semibold text-ink dark:text-white text-xs sm:text-sm">${escapeHtml(getProductDisplayName(item))}</div>
          <div class="text-[11px] text-ink-muted dark:text-ink-darkMuted flex items-center gap-1.5 mt-0.5">
            <span class="font-mono">${escapeHtml(item.variant_id)}</span>
            <span>·</span>
            <span>${escapeHtml(item.variant_value || "-")}</span>
          </div>
        </td>
        <td class="py-3 px-4 text-xs font-semibold text-ink dark:text-white whitespace-nowrap">${escapeHtml(formatRupiah(item.price))}</td>
        <td class="py-3 px-4 text-center text-xs whitespace-nowrap">
          <span class="font-bold text-ink dark:text-white">${formatNumber(item.total_stock)}</span>
          <span class="text-ink-muted"> / ${formatNumber(item.min_stock)}</span>
        </td>
        <td class="py-3 px-4">${statusBadgeHtml(item.stock_status)}</td>
        <td class="py-3 px-5 text-right whitespace-nowrap space-x-1">
          <button type="button" data-open-stock="${escapeHtml(item.variant_id)}" class="px-2.5 py-1 rounded-lg bg-primary-light dark:bg-primary/20 text-primary hover:bg-primary hover:text-white text-[11px] font-semibold transition-colors">+ Restock</button>
          <button type="button" data-ask-ai="${escapeHtml(item.variant_id)}" class="px-2.5 py-1 rounded-lg border border-slate-200 dark:border-slate-700 text-ink-muted dark:text-ink-darkMuted hover:border-primary hover:text-primary text-[11px] font-semibold transition-colors">Tanya AI</button>
        </td>
      </tr>`
      )
      .join("");
  }
}

function renderDashboardCharts(okCountArg, warnCountArg, outCountArg) {
  if (typeof Chart === "undefined") return;
  const isDark = document.documentElement.classList.contains("dark");
  const textColor = isDark ? "#8C9BB0" : "#5A6A85";
  const gridColor = isDark ? "rgba(148,163,184,0.12)" : "rgba(148,163,184,0.18)";

  // 1. Stacked Bar Chart: Top 8 Categories
  const filterDs = els.chartDatasetFilter.value;
  const filtered = filterDs
    ? state.products.filter((p) => String(p.dataset_type).toUpperCase() === filterDs)
    : state.products;

  const catMap = new Map();
  for (const p of filtered) {
    const cat = p.category || "Lainnya";
    const bucket = catMap.get(cat) || { store: 0, inv: 0, home: 0, total: 0 };
    bucket.store += Number(p.stock_store || 0);
    bucket.inv += Number(p.stock_inv || 0);
    bucket.home += Number(p.stock_home || 0);
    bucket.total += Number(p.total_stock || 0);
    catMap.set(cat, bucket);
  }
  const topCats = [...catMap.entries()]
    .sort((a, b) => b[1].total - a[1].total)
    .slice(0, 8);

  const barCtx = $("category-stock-chart");
  if (barCtx) {
    if (state.charts.categoryBar) state.charts.categoryBar.destroy();
    state.charts.categoryBar = new Chart(barCtx, {
      type: "bar",
      data: {
        labels: topCats.map(([name]) => name),
        datasets: [
          {
            label: "Toko",
            data: topCats.map(([, v]) => v.store),
            backgroundColor: "#5D87FF",
            borderRadius: 6,
            maxBarThickness: 28,
          },
          {
            label: "Gudang",
            data: topCats.map(([, v]) => v.inv),
            backgroundColor: "#49BEFF",
            borderRadius: 6,
            maxBarThickness: 28,
          },
          {
            label: "Rumah",
            data: topCats.map(([, v]) => v.home),
            backgroundColor: "#13DEB9",
            borderRadius: 6,
            maxBarThickness: 28,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        plugins: {
          legend: {
            position: "top",
            align: "end",
            labels: { color: textColor, usePointStyle: true, boxWidth: 8, font: { size: 11, weight: "600" } },
          },
        },
        scales: {
          x: {
            stacked: true,
            grid: { display: false },
            ticks: { color: textColor, font: { size: 11 } },
          },
          y: {
            stacked: true,
            beginAtZero: true,
            grid: { color: gridColor },
            ticks: { color: textColor, font: { size: 11 } },
          },
        },
      },
    });
  }

  // 2. Doughnut Chart: Stock Health
  let okCount = okCountArg;
  let warnCount = warnCountArg;
  let outCount = outCountArg;
  if (okCount === undefined) {
    okCount = state.products.filter((p) => p.stock_status === "TERSEDIA").length;
    warnCount = state.products.filter((p) => p.stock_status === "MENIPIS").length;
    outCount = state.products.filter((p) => p.stock_status === "HABIS").length;
  }

  const donutCtx = $("stock-health-chart");
  if (donutCtx) {
    if (state.charts.stockHealth) state.charts.stockHealth.destroy();
    state.charts.stockHealth = new Chart(donutCtx, {
      type: "doughnut",
      data: {
        labels: ["Tersedia", "Menipis", "Habis"],
        datasets: [
          {
            data: [okCount, warnCount, outCount],
            backgroundColor: ["#10B981", "#FFAE1F", "#F43F5E"],
            borderWidth: 0,
            hoverOffset: 6,
          },
        ],
      },
      options: {
        responsive: true,
        maintainAspectRatio: false,
        cutout: "72%",
        plugins: {
          legend: { display: false },
        },
      },
    });
  }
}

// =============================================================================
// 8. Inventory Management Table (Search, Filter, Sort, Pagination, Inline +/-)
// =============================================================================

function getFilteredInventory() {
  const { q, dataset, category, status, sort } = state.invFilters;
  const ql = q.trim().toLowerCase();

  let list = state.products.filter((p) => {
    if (dataset && String(p.dataset_type).toUpperCase() !== dataset) return false;
    if (category && String(p.category) !== category) return false;
    if (status && String(p.stock_status).toUpperCase() !== status) return false;
    if (ql) {
      const hay = `${p.variant_id} ${p.product_id} ${p.base_name} ${p.brand_or_name} ${p.variant_value} ${p.category}`.toLowerCase();
      if (!hay.includes(ql)) return false;
    }
    return true;
  });

  list = [...list];
  list.sort((a, b) => {
    switch (sort) {
      case "name_asc":
        return getProductDisplayName(a).localeCompare(getProductDisplayName(b), "id");
      case "stock_asc":
        return Number(a.total_stock || 0) - Number(b.total_stock || 0);
      case "stock_desc":
        return Number(b.total_stock || 0) - Number(a.total_stock || 0);
      case "price_asc":
        return Number(a.price || 0) - Number(b.price || 0);
      case "price_desc":
        return Number(b.price || 0) - Number(a.price || 0);
      default:
        return String(a.variant_id || "").localeCompare(String(b.variant_id || ""), "id");
    }
  });
  return list;
}

function renderInventoryTable() {
  const filtered = getFilteredInventory();
  const total = filtered.length;
  const pageSize = state.invFilters.pageSize;
  const totalPages = Math.max(1, Math.ceil(total / pageSize));
  if (state.invFilters.page > totalPages) state.invFilters.page = totalPages;

  const startIdx = (state.invFilters.page - 1) * pageSize;
  const pageItems = filtered.slice(startIdx, startIdx + pageSize);

  els.invPaginationInfo.textContent =
    total === 0
      ? "Tidak ada barang yang cocok"
      : `Menampilkan ${startIdx + 1}–${Math.min(startIdx + pageSize, total)} dari ${formatNumber(total)} varian`;
  els.invPageNum.textContent = `${state.invFilters.page} / ${totalPages}`;
  els.invPrevPage.disabled = state.invFilters.page <= 1;
  els.invNextPage.disabled = state.invFilters.page >= totalPages;

  if (pageItems.length === 0) {
    els.invTableBody.innerHTML =
      '<tr><td colspan="9" class="py-12 text-center text-xs text-ink-muted">Tidak ditemukan data barang sesuai filter. Coba ubah kata kunci atau klik <strong>Tambah Barang</strong>.</td></tr>';
    return;
  }

  els.invTableBody.innerHTML = pageItems
    .map(
      (item) => `
    <tr class="hover:bg-slate-50/80 dark:hover:bg-slate-800/40 transition-colors">
      <td class="py-3 px-4">
        <div class="flex items-start gap-2">
          <div class="min-w-0">
            <div class="font-bold text-ink dark:text-white text-[13px] leading-snug">${escapeHtml(getProductDisplayName(item))}</div>
            <div class="flex flex-wrap items-center gap-1.5 mt-1 text-[11px] text-ink-muted dark:text-ink-darkMuted">
              ${datasetBadgeHtml(item.dataset_type)}
              <span class="font-mono text-[11px]">${escapeHtml(item.variant_id)}</span>
              <span>·</span>
              <span class="font-medium text-ink dark:text-slate-300">${escapeHtml(item.variant_value || "Standar")}</span>
            </div>
          </div>
        </div>
      </td>
      <td class="py-3 px-3 text-xs font-medium text-ink-muted dark:text-ink-darkMuted whitespace-nowrap">${escapeHtml(item.category || "-")}</td>
      <td class="py-3 px-3 text-right text-xs font-bold text-ink dark:text-white whitespace-nowrap">${escapeHtml(formatRupiah(item.price))}</td>
      <td class="py-3 px-3 text-center whitespace-nowrap">
        <div class="inline-flex items-center gap-1 bg-slate-100 dark:bg-slate-800 rounded-lg p-0.5">
          <button type="button" data-quick-delta="-1" data-vid="${escapeHtml(item.variant_id)}" class="w-6 h-6 rounded-md hover:bg-white dark:hover:bg-slate-700 text-ink dark:text-white font-bold text-xs disabled:opacity-40" title="Kurangi 1 stok Toko" ${Number(item.stock_store) <= 0 ? "disabled" : ""}>−</button>
          <span class="w-8 text-center text-xs font-bold text-ink dark:text-white">${formatNumber(item.stock_store)}</span>
          <button type="button" data-quick-delta="1" data-vid="${escapeHtml(item.variant_id)}" class="w-6 h-6 rounded-md hover:bg-white dark:hover:bg-slate-700 text-primary font-bold text-xs" title="Tambah 1 stok Toko">+</button>
        </div>
      </td>
      <td class="py-3 px-3 text-center text-xs font-semibold text-ink-muted dark:text-ink-darkMuted">${formatNumber(item.stock_inv)}</td>
      <td class="py-3 px-3 text-center text-xs font-semibold text-ink-muted dark:text-ink-darkMuted">${formatNumber(item.stock_home)}</td>
      <td class="py-3 px-3 text-center text-xs whitespace-nowrap">
        <span class="font-extrabold text-ink dark:text-white">${formatNumber(item.total_stock)}</span>
        <span class="text-ink-muted"> / ${formatNumber(item.min_stock)}</span>
      </td>
      <td class="py-3 px-3">${statusBadgeHtml(item.stock_status)}</td>
      <td class="py-3 px-4 text-right whitespace-nowrap">
        <div class="inline-flex items-center gap-1">
          <button type="button" data-open-stock="${escapeHtml(item.variant_id)}" class="p-1.5 rounded-lg text-ink-muted hover:text-primary hover:bg-primary-light dark:hover:bg-primary/20 transition-colors" title="Sesuaikan stok 3 lokasi">
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 3v18M3 12h18"/></svg>
          </button>
          <button type="button" data-edit-item="${escapeHtml(item.variant_id)}" class="p-1.5 rounded-lg text-ink-muted hover:text-primary hover:bg-primary-light dark:hover:bg-primary/20 transition-colors" title="Edit detail barang">
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M12 20h9"/><path d="M16.5 3.5a2.12 2.12 0 0 1 3 3L7 19l-4 1 1-4Z"/></svg>
          </button>
          <button type="button" data-ask-ai="${escapeHtml(item.variant_id)}" class="p-1.5 rounded-lg text-ink-muted hover:text-secondary hover:bg-secondary-light dark:hover:bg-secondary/20 transition-colors" title="Tanya AI tentang produk ini">
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="m12 3-1.9 5.8a2 2 0 0 1-1.3 1.3L3 12l5.8 1.9a2 2 0 0 1 1.3 1.3L12 21l1.9-5.8a2 2 0 0 1 1.3-1.3L21 12l-5.8-1.9a2 2 0 0 1-1.3-1.3Z"/></svg>
          </button>
          <button type="button" data-delete-item="${escapeHtml(item.variant_id)}" class="p-1.5 rounded-lg text-ink-muted hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-500/20 transition-colors" title="Hapus varian">
            <svg class="w-4 h-4" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2"><path d="M3 6h18"/><path d="M19 6v14c0 1-1 2-2 2H7c-1 0-2-1-2-2V6"/><path d="M8 6V4c0-1 1-2 2-2h4c1 0 2 1 2 2v2"/></svg>
          </button>
        </div>
      </td>
    </tr>`
    )
    .join("");
}

// =============================================================================
// 9. Low Stock View
// =============================================================================

function renderLowStockTable() {
  for (const btn of document.querySelectorAll(".low-filter-btn")) {
    const active = btn.getAttribute("data-low-filter") === state.lowStockFilter;
    btn.className = active
      ? "low-filter-btn px-3 py-1.5 rounded-lg text-xs font-semibold bg-primary text-white shadow-sm"
      : "low-filter-btn px-3 py-1.5 rounded-lg text-xs font-semibold text-ink-muted dark:text-ink-darkMuted hover:text-primary";
  }

  const list = state.products
    .filter((p) => {
      if (state.lowStockFilter === "HABIS") return p.stock_status === "HABIS";
      if (state.lowStockFilter === "MENIPIS") return p.stock_status === "MENIPIS";
      return p.stock_status === "HABIS" || p.stock_status === "MENIPIS";
    })
    .sort((a, b) => Number(a.total_stock || 0) - Number(b.total_stock || 0));

  if (list.length === 0) {
    els.lowStockTableBody.innerHTML =
      '<tr><td colspan="6" class="py-12 text-center text-xs font-semibold text-emerald-600 dark:text-emerald-400">Tidak ada barang dalam kategori stok ini.</td></tr>';
    return;
  }

  els.lowStockTableBody.innerHTML = list
    .map(
      (item) => `
    <tr class="hover:bg-slate-50/80 dark:hover:bg-slate-800/40 transition-colors">
      <td class="py-3.5 px-5">
        <div class="font-bold text-ink dark:text-white text-[13px]">${escapeHtml(getProductDisplayName(item))}</div>
        <div class="text-[11px] text-ink-muted flex items-center gap-1.5 mt-0.5">
          ${datasetBadgeHtml(item.dataset_type)}
          <span class="font-mono">${escapeHtml(item.variant_id)}</span>
          <span>·</span>
          <span>${escapeHtml(item.variant_value || "-")}</span>
        </div>
      </td>
      <td class="py-3.5 px-3 text-xs text-ink-muted">${escapeHtml(item.category || "-")}</td>
      <td class="py-3.5 px-3 text-center text-xs font-semibold text-ink dark:text-slate-300">
        ${formatNumber(item.stock_store)} / ${formatNumber(item.stock_inv)} / ${formatNumber(item.stock_home)}
      </td>
      <td class="py-3.5 px-3 text-center text-xs">
        <span class="font-extrabold text-ink dark:text-white">${formatNumber(item.total_stock)}</span>
        <span class="text-ink-muted"> / ${formatNumber(item.min_stock)}</span>
      </td>
      <td class="py-3.5 px-3">${statusBadgeHtml(item.stock_status)}</td>
      <td class="py-3.5 px-5 text-right whitespace-nowrap space-x-1">
        <button type="button" data-quick-delta="5" data-vid="${escapeHtml(item.variant_id)}" class="px-2.5 py-1 rounded-lg bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 hover:bg-emerald-600 hover:text-white text-[11px] font-bold transition-colors">+5 Toko</button>
        <button type="button" data-quick-inv="10" data-vid="${escapeHtml(item.variant_id)}" class="px-2.5 py-1 rounded-lg bg-primary-light dark:bg-primary/20 text-primary hover:bg-primary hover:text-white text-[11px] font-bold transition-colors">+10 Gudang</button>
        <button type="button" data-open-stock="${escapeHtml(item.variant_id)}" class="px-2.5 py-1 rounded-lg border border-slate-200 dark:border-slate-700 text-ink-muted hover:text-primary text-[11px] font-semibold">Custom</button>
      </td>
    </tr>`
    )
    .join("");
}

// =============================================================================
// 10. CRUD Modals, Quick Adjust, Export, & 2-Step Import
// =============================================================================

function findProduct(vid) {
  return state.products.find((p) => p.variant_id === vid) || null;
}

function computeStockStatusLocal(totalStock, minStock) {
  const total = Math.max(0, Number(totalStock || 0));
  const min = Math.max(0, Number(minStock || 0));
  if (total <= 0) return "HABIS";
  if (min > 0 && total <= min) return "MENIPIS";
  return "TERSEDIA";
}

function applyLocalProductUpsert(item) {
  if (!item || !item.variant_id) return;
  const idx = state.products.findIndex((p) => p.variant_id === item.variant_id);
  if (idx >= 0) {
    state.products[idx] = item;
  } else {
    state.products.unshift(item);
  }
  if (item.category && !state.categories.includes(item.category)) {
    state.categories = [...state.categories, item.category].sort((a, b) =>
      a.localeCompare(b, "id")
    );
    populateCategoryControls();
  }
  renderDashboard();
  renderInventoryTable();
  renderLowStockTable();
}

function applyLocalProductDelete(vid) {
  if (!vid) return;
  state.products = state.products.filter((p) => p.variant_id !== vid);
  renderDashboard();
  renderInventoryTable();
  renderLowStockTable();
}

function openCreateModal() {
  ensureAdminUnlocked(() => {
    els.pfMode.value = "create";
    els.pfOriginalVid.value = "";
    els.pfTitle.textContent = "Tambah Barang Baru";
    els.pfSub.textContent = "Otomatis menyimpan ke tabel products, product_variants, & inventory_stocks.";
    els.pfDataset.value = "ATK";
    els.pfCategory.value = "";
    els.pfBrand.value = "";
    els.pfVariant.value = "";
    els.pfBase.value = "";
    els.pfPrice.value = "";
    els.pfStockStore.value = "0";
    els.pfStockInv.value = "0";
    els.pfStockHome.value = "0";
    els.pfMinStock.value = "5";
    els.pfVid.value = "";
    els.pfPid.value = "";
    els.pfIdGroup.classList.remove("hidden");
    els.pfError.classList.add("hidden");
    els.pfSubmitBtn.textContent = "Simpan Barang";
    openModal("product-modal");
    setTimeout(() => els.pfCategory.focus(), 60);
  });
}

function openEditModal(vid) {
  const item = findProduct(vid);
  if (!item) return;
  ensureAdminUnlocked(() => {
    els.pfMode.value = "edit";
    els.pfOriginalVid.value = item.variant_id;
    els.pfTitle.textContent = `Edit Barang · ${item.variant_id}`;
    els.pfSub.textContent = "Perubahan nama/kategori otomatis menyinkronkan pencarian AI.";
    els.pfDataset.value = item.dataset_type || "ATK";
    els.pfCategory.value = item.category || "";
    els.pfBrand.value = item.brand_or_name || "";
    els.pfVariant.value = item.variant_value || "";
    els.pfBase.value = item.base_name || "";
    els.pfPrice.value = String(Math.round(Number(item.price || 0)));
    els.pfStockStore.value = String(item.stock_store ?? 0);
    els.pfStockInv.value = String(item.stock_inv ?? 0);
    els.pfStockHome.value = String(item.stock_home ?? 0);
    els.pfMinStock.value = String(item.min_stock ?? 0);
    els.pfIdGroup.classList.add("hidden");
    els.pfError.classList.add("hidden");
    els.pfSubmitBtn.textContent = "Perbarui Data";
    openModal("product-modal");
  });
}

function updateStockModalModeUi() {
  for (const btn of document.querySelectorAll(".sf-mode-btn")) {
    const active = btn.getAttribute("data-stock-mode") === state.stockModal.mode;
    btn.className = active
      ? "sf-mode-btn py-1.5 rounded-lg text-xs font-bold bg-white dark:bg-surface-darkCard text-primary shadow-sm"
      : "sf-mode-btn py-1.5 rounded-lg text-xs font-bold text-ink-muted dark:text-ink-darkMuted";
  }
  const c = state.stockModal.current;
  if (state.stockModal.mode === "set") {
    els.sfStore.value = String(c.stock_store);
    els.sfInv.value = String(c.stock_inv);
    els.sfHome.value = String(c.stock_home);
  } else {
    els.sfStore.value = "0";
    els.sfInv.value = "0";
    els.sfHome.value = "0";
  }
  updateStockModalPreview();
}

function updateStockModalPreview() {
  const c = state.stockModal.current;
  const vStore = parseInt(els.sfStore.value || "0", 10) || 0;
  const vInv = parseInt(els.sfInv.value || "0", 10) || 0;
  const vHome = parseInt(els.sfHome.value || "0", 10) || 0;

  const nStore = state.stockModal.mode === "delta" ? c.stock_store + vStore : vStore;
  const nInv = state.stockModal.mode === "delta" ? c.stock_inv + vInv : vInv;
  const nHome = state.stockModal.mode === "delta" ? c.stock_home + vHome : vHome;
  const total = nStore + nInv + nHome;

  if (nStore < 0 || nInv < 0 || nHome < 0) {
    els.sfPreview.textContent = `Tidak valid: hasil stok negatif (Toko ${nStore}, Gudang ${nInv}, Rumah ${nHome})`;
    els.sfSubmitBtn.disabled = true;
  } else {
    els.sfPreview.textContent = `Hasil akhir: Toko ${nStore} · Gudang ${nInv} · Rumah ${nHome} → Total ${total} pcs`;
    els.sfSubmitBtn.disabled = false;
  }
}

function openStockModal(vid) {
  const item = findProduct(vid);
  if (!item) return;
  ensureAdminUnlocked(() => {
    state.stockModal.variantId = item.variant_id;
    state.stockModal.mode = "delta";
    state.stockModal.current = {
      stock_store: Number(item.stock_store || 0),
      stock_inv: Number(item.stock_inv || 0),
      stock_home: Number(item.stock_home || 0),
    };
    els.sfVid.value = item.variant_id;
    els.stockModalItem.textContent = `${getProductDisplayName(item)} (${item.variant_value || "-"}) [${item.variant_id}]`;
    els.sfStoreCur.textContent = `Saat ini: ${item.stock_store}`;
    els.sfInvCur.textContent = `Saat ini: ${item.stock_inv}`;
    els.sfHomeCur.textContent = `Saat ini: ${item.stock_home}`;
    els.sfError.classList.add("hidden");
    updateStockModalModeUi();
    openModal("stock-modal");
  });
}

function openDeleteModal(vid) {
  const item = findProduct(vid);
  if (!item) return;
  ensureAdminUnlocked(() => {
    state.deleteTarget = item;
    els.deleteModalDesc.innerHTML = `Anda akan menghapus permanen <strong>${escapeHtml(getProductDisplayName(item))} (${escapeHtml(item.variant_value || "-")})</strong> dengan SKU <code class="font-mono">${escapeHtml(item.variant_id)}</code> (Total stok saat ini: <strong>${formatNumber(item.total_stock)} pcs</strong>). Tindakan ini tidak dapat dibatalkan.`;
    openModal("delete-modal");
  });
}

function openImportModal() {
  ensureAdminUnlocked(() => {
    state.importPreview = null;
    els.importFileInput.value = "";
    els.importError.classList.add("hidden");
    els.importPreviewPanel.classList.add("hidden");
    openModal("import-modal");
  });
}

const inFlightStockVids = new Set();

async function runQuickDeltaStock(vid, payload) {
  if (inFlightStockVids.has(vid)) return;
  ensureAdminUnlocked(async () => {
    if (inFlightStockVids.has(vid)) return;
    const prev = findProduct(vid);
    const snapshot = prev ? { ...prev } : null;

    // Optimistic UI update (langsung terlihat 0 ms saat klik + / -)
    if (prev) {
      const nextStore = Number(prev.stock_store || 0) + Number(payload.stock_store || 0);
      const nextInv = Number(prev.stock_inv || 0) + Number(payload.stock_inv || 0);
      const nextHome = Number(prev.stock_home || 0) + Number(payload.stock_home || 0);
      if (nextStore < 0 || nextInv < 0 || nextHome < 0) {
        showToast("Stok tidak boleh bernilai negatif.", "warning");
        return;
      }
      const nextTotal = nextStore + nextInv + nextHome;
      applyLocalProductUpsert({
        ...prev,
        stock_store: nextStore,
        stock_inv: nextInv,
        stock_home: nextHome,
        total_stock: nextTotal,
        stock_status: computeStockStatusLocal(nextTotal, prev.min_stock),
      });
    }

    inFlightStockVids.add(vid);
    try {
      const res = await apiFetch(`/api/v1/products/${encodeURIComponent(vid)}/stock`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ mode: "delta", ...payload }),
      });
      applyLocalProductUpsert(res.item);
      showToast(
        `Stok ${res.item.brand_or_name} diperbarui → Total ${res.item.total_stock} pcs`,
        "success"
      );
    } catch (err) {
      // Rollback jika gagal
      if (snapshot) applyLocalProductUpsert(snapshot);
      if (err.status === 401) {
        state.auth.unlocked = false;
        updatePinUi();
        inFlightStockVids.delete(vid);
        ensureAdminUnlocked(() => runQuickDeltaStock(vid, payload));
        return;
      }
      showToast(err.message, "error");
    } finally {
      inFlightStockVids.delete(vid);
    }
  });
}

function triggerExportDownload(fmt, scope) {
  const params = new URLSearchParams({ format: fmt });
  if (scope === "filtered") {
    if (state.invFilters.q.trim()) params.set("q", state.invFilters.q.trim());
    if (state.invFilters.dataset) params.set("dataset_type", state.invFilters.dataset);
    if (state.invFilters.category) params.set("category", state.invFilters.category);
    if (state.invFilters.status) params.set("stock_status", state.invFilters.status);
  }
  window.location.href = `${API_BASE}/api/v1/products/export?${params.toString()}`;
  els.exportMenu.classList.add("hidden");
  showToast(`Mengunduh ekspor inventory (${fmt.toUpperCase()})...`, "info");
}

async function runSyncEmbeddings() {
  ensureAdminUnlocked(async () => {
    try {
      showToast("Menyinkronkan vektor embedding AI...", "info");
      const res = await apiFetch("/api/v1/products/sync-embeddings", { method: "POST" }, 60000);
      showToast(
        `Berhasil menyinkronkan ${res.synced_count} embedding (sisa: ${res.remaining_count}).`,
        "success"
      );
      await loadHealth();
    } catch (err) {
      showToast(`Sync embedding gagal: ${err.message}`, "error");
    }
  });
}

// =============================================================================
// 11. AI Sidekick Chat + Safe CRUD Confirmation Card
// =============================================================================

function renderChatProductCards(products) {
  if (!Array.isArray(products) || products.length === 0) return null;
  const wrap = document.createElement("div");
  wrap.className = "w-full grid grid-cols-1 gap-2";

  for (const item of products.slice(0, 4)) {
    const card = document.createElement("div");
    card.className =
      "p-3 rounded-xl bg-white dark:bg-surface-darkCard border border-slate-200/80 dark:border-surface-darkBorder text-xs space-y-2";
    card.innerHTML = `
      <div class="flex items-start justify-between gap-2">
        <div class="min-w-0">
          <div class="font-bold text-ink dark:text-white leading-snug">${escapeHtml(getProductDisplayName(item))}</div>
          <div class="text-[11px] text-ink-muted dark:text-ink-darkMuted mt-0.5">
            <span class="font-mono">${escapeHtml(item.variant_id)}</span> · ${escapeHtml(item.category || "-")} / ${escapeHtml(item.variant_value || "-")}
          </div>
        </div>
        ${statusBadgeHtml(item.stock_status)}
      </div>
      <div class="flex items-center justify-between pt-1.5 border-t border-slate-100 dark:border-surface-darkBorder">
        <span class="font-extrabold text-primary text-[13px]">${escapeHtml(formatRupiah(item.price))}</span>
        <span class="text-[11px] text-ink-muted dark:text-ink-darkMuted">
          Toko <strong>${formatNumber(item.stock_store)}</strong> · Gudang <strong>${formatNumber(item.stock_inv)}</strong> · Rumah <strong>${formatNumber(item.stock_home)}</strong> · Total <strong>${formatNumber(item.total_stock)}</strong>
        </span>
      </div>`;
    wrap.appendChild(card);
  }
  return wrap;
}

function renderPendingActionCard(pending) {
  if (!pending || !pending.action_id) return null;
  const isDelete = pending.action_type === "delete";
  const isCreate = pending.action_type === "create";

  const badgeLabel = {
    create: "TAMBAH BARANG BARU",
    update: "UBAH DATA BARANG",
    adjust_stock: "PENYESUAIAN STOK",
    delete: "HAPUS PERMANEN",
  }[pending.action_type] || "KONFIRMASI AKSI";

  const headerBg = isDelete
    ? "bg-rose-50 dark:bg-rose-500/15 border-rose-200 dark:border-rose-500/30"
    : isCreate
      ? "bg-emerald-50 dark:bg-emerald-500/15 border-emerald-200 dark:border-emerald-500/30"
      : "bg-primary-light/80 dark:bg-primary/15 border-primary/20";

  const badgeCls = isDelete
    ? "bg-rose-600 text-white"
    : isCreate
      ? "bg-emerald-600 text-white"
      : "bg-primary text-white";

  const card = document.createElement("div");
  card.className = `w-full rounded-2xl border overflow-hidden shadow-sm ${
    isDelete
      ? "border-rose-300 dark:border-rose-500/40 bg-white dark:bg-surface-darkCard"
      : "border-primary/25 dark:border-primary/30 bg-white dark:bg-surface-darkCard"
  }`;

  const diffRowsHtml = (pending.diff || [])
    .map(
      (d) => `
      <tr class="border-t border-slate-100 dark:border-surface-darkBorder">
        <td class="py-1.5 px-2.5 font-semibold text-ink-muted dark:text-ink-darkMuted">${escapeHtml(d.label)}</td>
        <td class="py-1.5 px-2.5 text-slate-500 line-through decoration-slate-400/60">${escapeHtml(d.before)}</td>
        <td class="py-1.5 px-2.5 font-bold ${isDelete ? "text-rose-600 dark:text-rose-400" : "text-ink dark:text-white"}">${escapeHtml(d.after)}</td>
      </tr>`
    )
    .join("");

  const extraConfirmHtml = isDelete
    ? `<label class="flex items-start gap-2 p-2.5 rounded-xl bg-rose-50 dark:bg-rose-500/10 border border-rose-200 dark:border-rose-500/30 text-[11px] font-semibold text-rose-700 dark:text-rose-300 cursor-pointer">
         <input type="checkbox" class="mt-0.5 rounded border-rose-400 text-rose-600 focus:ring-rose-500" data-del-check />
         <span>Saya yakin ingin menghapus permanen data ini dari database (tidak bisa dibatalkan).</span>
       </label>`
    : "";

  card.innerHTML = `
    <div class="px-3.5 py-2.5 border-b ${headerBg} flex items-center justify-between gap-2">
      <span class="px-2 py-0.5 rounded-md text-[10px] font-extrabold tracking-wide ${badgeCls}">${badgeLabel}</span>
      <span class="text-[10px] font-semibold text-ink-muted dark:text-ink-darkMuted">Berlaku ~5 menit · Konfirmasi Wajib</span>
    </div>
    <div class="p-3.5 space-y-3">
      <div>
        <div class="text-xs font-extrabold text-ink dark:text-white">${escapeHtml(pending.target_label)}</div>
        <p class="text-[11px] text-ink-muted dark:text-ink-darkMuted mt-0.5">${escapeHtml(pending.summary)}</p>
      </div>
      <div class="rounded-xl border border-slate-200/80 dark:border-surface-darkBorder overflow-hidden">
        <table class="w-full text-left border-collapse text-[11px]">
          <thead>
            <tr class="bg-slate-50 dark:bg-slate-800/70 text-[10px] font-bold uppercase text-ink-muted">
              <th class="py-1.5 px-2.5">Field</th>
              <th class="py-1.5 px-2.5">Sebelum</th>
              <th class="py-1.5 px-2.5">Sesudah</th>
            </tr>
          </thead>
          <tbody>${diffRowsHtml}</tbody>
        </table>
      </div>
      ${extraConfirmHtml}
      <div class="flex items-center gap-2 pt-1" data-action-controls>
        <button type="button" data-confirm-action="${escapeHtml(pending.action_id)}" class="flex-1 py-2 px-3 rounded-xl text-xs font-bold text-white transition-colors disabled:opacity-45 ${
          isDelete ? "bg-rose-600 hover:bg-rose-700" : "bg-primary hover:bg-primary-hover"
        }" ${isDelete ? "disabled" : ""}>
          ${isDelete ? "Konfirmasi Hapus" : "Konfirmasi & Eksekusi"}
        </button>
        <button type="button" data-cancel-action="${escapeHtml(pending.action_id)}" class="py-2 px-3 rounded-xl border border-slate-200 dark:border-slate-700 text-xs font-semibold text-ink-muted hover:bg-slate-50 dark:hover:bg-slate-800">
          Batalkan
        </button>
      </div>
      <div data-action-result class="hidden text-xs font-semibold p-2.5 rounded-xl"></div>
    </div>`;

  const confirmBtn = card.querySelector("[data-confirm-action]");
  const cancelBtn = card.querySelector("[data-cancel-action]");
  const delCheck = card.querySelector("[data-del-check]");
  const controls = card.querySelector("[data-action-controls]");
  const resultBox = card.querySelector("[data-action-result]");

  if (delCheck && confirmBtn) {
    delCheck.addEventListener("change", () => {
      confirmBtn.disabled = !delCheck.checked;
    });
  }

  confirmBtn.addEventListener("click", () => {
    const execute = async () => {
      confirmBtn.disabled = true;
      cancelBtn.disabled = true;
      confirmBtn.textContent = "Mengeksekusi...";
      try {
        const res = await apiFetch(
          `/api/v1/chat/actions/${encodeURIComponent(pending.action_id)}/confirm`,
          {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify({
              session_id: sessionId,
              confirm_delete: Boolean(delCheck && delCheck.checked),
            }),
          }
        );
        controls.classList.add("hidden");
        if (delCheck) delCheck.closest("label").classList.add("hidden");
        resultBox.className =
          "text-xs font-semibold p-2.5 rounded-xl bg-emerald-50 dark:bg-emerald-500/15 text-emerald-700 dark:text-emerald-300 border border-emerald-200 dark:border-emerald-500/30";
        resultBox.innerHTML = renderMarkdownSafe(res.message);
        resultBox.classList.remove("hidden");

        showToast("Perubahan database via Asisten AI berhasil dieksekusi!", "success");
        if (res.warning) showToast(res.warning, "warning");
        if (res.action_type === "delete" && res.item) {
          applyLocalProductDelete(res.item.variant_id);
        } else if (res.item) {
          applyLocalProductUpsert(res.item);
        } else {
          await refreshAllInventoryData();
        }
        if (res.warning) loadHealth();
      } catch (err) {
        if (err.status === 401) {
          state.auth.unlocked = false;
          updatePinUi();
          confirmBtn.disabled = isDelete ? !delCheck.checked : false;
          cancelBtn.disabled = false;
          confirmBtn.textContent = isDelete ? "Konfirmasi Hapus" : "Konfirmasi & Eksekusi";
          ensureAdminUnlocked(execute);
          return;
        }
        confirmBtn.disabled = isDelete ? !delCheck.checked : false;
        cancelBtn.disabled = false;
        confirmBtn.textContent = isDelete ? "Konfirmasi Hapus" : "Konfirmasi & Eksekusi";
        showToast(err.message, "error");
      }
    };
    ensureAdminUnlocked(execute);
  });

  cancelBtn.addEventListener("click", async () => {
    confirmBtn.disabled = true;
    cancelBtn.disabled = true;
    try {
      const res = await apiFetch(
        `/api/v1/chat/actions/${encodeURIComponent(pending.action_id)}/cancel`,
        { method: "POST" }
      );
      controls.classList.add("hidden");
      if (delCheck) delCheck.closest("label").classList.add("hidden");
      resultBox.className =
        "text-xs font-semibold p-2.5 rounded-xl bg-slate-100 dark:bg-slate-800 text-ink-muted dark:text-ink-darkMuted";
      resultBox.textContent = res.message || "Aksi dibatalkan.";
      resultBox.classList.remove("hidden");
    } catch (err) {
      showToast(err.message, "error");
    }
  });

  return card;
}

function addBubble(text, who = "bot", meta = null, products = null, pendingAction = null) {
  const row = document.createElement("div");
  row.className = "chat-row" + (who === "user" ? " chat-row--user" : "");

  const bubble = document.createElement("div");
  bubble.className = `chat-bubble ${who === "user" ? "chat-bubble--user" : "chat-bubble--bot"}`;

  if (who === "bot") {
    bubble.innerHTML = renderMarkdownSafe(text);

    const footer = document.createElement("div");
    footer.className =
      "mt-2 pt-1.5 border-t border-slate-100 dark:border-slate-700/70 flex items-center justify-between gap-2 text-[10px] text-ink-muted dark:text-ink-darkMuted";

    const metaSpan = document.createElement("span");
    if (meta && meta.intent) {
      const label =
        meta.intent === "inventory_crud"
          ? "Usulan CRUD Aman"
          : meta.intent === "inventory"
            ? "Stok & Katalog"
            : "Asisten Bisnis";
      const latency = Number.isFinite(Number(meta.latency_ms)) ? ` · ${meta.latency_ms} ms` : "";
      metaSpan.textContent = `${label} · ${meta.model}${latency}`;
    } else {
      metaSpan.textContent = "StationeryIQ AI";
    }

    const copyBtn = document.createElement("button");
    copyBtn.type = "button";
    copyBtn.className = "hover:text-primary font-semibold transition-colors shrink-0";
    copyBtn.textContent = "Salin";
    copyBtn.addEventListener("click", async () => {
      try {
        await navigator.clipboard.writeText(text);
        copyBtn.textContent = "Tersalin";
        setTimeout(() => {
          copyBtn.textContent = "Salin";
        }, 1500);
      } catch {
        // abaikan jika clipboard diblokir
      }
    });

    footer.append(metaSpan, copyBtn);
    bubble.appendChild(footer);
  } else {
    bubble.textContent = text;
  }

  row.appendChild(bubble);

  if (who === "bot" && pendingAction) {
    const confirmCard = renderPendingActionCard(pendingAction);
    if (confirmCard) row.appendChild(confirmCard);
  }

  if (who === "bot" && Array.isArray(products) && products.length > 0 && !pendingAction) {
    const cardsEl = renderChatProductCards(products);
    if (cardsEl) row.appendChild(cardsEl);
  }

  els.messages.appendChild(row);
  els.messages.scrollTop = els.messages.scrollHeight;
  return row;
}

function addTypingBubble() {
  const row = document.createElement("div");
  row.className = "chat-row";
  const bubble = document.createElement("div");
  bubble.className = "chat-bubble chat-bubble--bot inline-flex items-center gap-2 text-xs text-ink-muted";
  bubble.innerHTML =
    '<span>StationeryIQ sedang memproses</span><span class="typing-dots"><span></span><span></span><span></span></span>';
  row.appendChild(bubble);
  els.messages.appendChild(row);
  els.messages.scrollTop = els.messages.scrollHeight;
  return row;
}

function showWelcomeMessage() {
  addBubble(
    "Halo! Saya **StationeryIQ**, asisten cerdas Toko Anugerah.\n- Tanyakan **stok, harga, atau ukuran seragam**\n- Atau berikan perintah **CRUD aman** seperti *\"Tambah stok Snowman V7 di toko 10 pcs\"*, *\"Ubah harga ATK008-02 jadi 4500\"*, atau *\"Tambah produk baru ...\"* — setiap perubahan database wajib Anda konfirmasi dulu!"
  );
  els.quickPrompts.hidden = false;
}

async function loadChatHistory() {
  els.messages.innerHTML = "";
  try {
    const params = new URLSearchParams({ session_id: sessionId, limit: "12" });
    const data = await apiFetch(`/api/v1/chat/history?${params}`);
    const chronological = [...(data.items || [])].reverse();
    if (chronological.length === 0) {
      showWelcomeMessage();
      return;
    }
    els.quickPrompts.hidden = true;
    for (const turn of chronological) {
      if (turn.user_query) addBubble(turn.user_query, "user");
      if (turn.bot_reply) addBubble(turn.bot_reply, "bot");
    }
  } catch {
    showWelcomeMessage();
  }
}

function validateChatMessage(rawText) {
  const trimmed = String(rawText ?? "").trim();
  if (!trimmed) return "Silakan tulis pertanyaan atau perintah terlebih dahulu.";
  if (trimmed.length > MAX_MESSAGE_LEN) return `Maksimal ${MAX_MESSAGE_LEN} karakter.`;
  if (trimmed.replace(/[^a-zA-Z0-9]/g, "").length < 2) {
    return "Tulis minimal 2 huruf atau angka, misalnya nama barang atau perintah stok.";
  }
  return "";
}

function setChatBusy(busy) {
  state.isSendingChat = busy;
  els.input.disabled = busy;
  els.sendBtn.disabled = busy;
  els.sendBtn.textContent = busy ? "..." : "Kirim";
  els.newChatBtn.disabled = busy;
}

async function sendChat(text) {
  if (state.isSendingChat) return;
  const err = validateChatMessage(text);
  if (err) {
    els.inputError.textContent = err;
    els.inputError.hidden = false;
    els.input.focus();
    return;
  }

  const pesan = text.trim();
  els.inputError.hidden = true;
  els.quickPrompts.hidden = true;
  setChatBusy(true);
  addBubble(pesan, "user");
  const typing = addTypingBubble();

  try {
    const data = await apiFetch(
      "/api/v1/chat",
      {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ session_id: sessionId, message: pesan }),
      },
      CHAT_TIMEOUT_MS
    );
    typing.remove();
    addBubble(
      data.answer || "Maaf, jawaban dari server kosong.",
      "bot",
      data.meta,
      data.matched_products,
      data.pending_action || null
    );
  } catch (e) {
    typing.remove();
    const isTimeout = e && e.name === "AbortError";
    addBubble(
      isTimeout
        ? "Permintaan melebihi batas waktu tunggu. Silakan coba lagi."
        : `Gangguan koneksi ke server: ${e.message}`,
      "bot"
    );
  } finally {
    setChatBusy(false);
    els.input.focus();
  }
}

function resetChatSession() {
  if (state.isSendingChat) return;
  sessionId = generateSessionId();
  try {
    localStorage.setItem(SESSION_KEY, sessionId);
  } catch {
    // abaikan
  }
  els.messages.innerHTML = "";
  els.input.value = "";
  els.inputError.hidden = true;
  els.charCount.hidden = true;
  showWelcomeMessage();
  els.input.focus();
}

// =============================================================================
// 12. Event Bindings
// =============================================================================

function bindEvents() {
  // Navigation
  document.addEventListener("click", (e) => {
    const navBtn = e.target.closest("[data-nav]");
    if (navBtn) {
      e.preventDefault();
      switchView(navBtn.getAttribute("data-nav"));
      return;
    }

    const actionEl = e.target.closest("[data-action]");
    if (actionEl) {
      const act = actionEl.getAttribute("data-action");
      if (act === "open-create") openCreateModal();
      if (act === "open-import") openImportModal();
      return;
    }

    const closeModalBtn = e.target.closest("[data-close-modal]");
    if (closeModalBtn) {
      closeModal(closeModalBtn.getAttribute("data-close-modal"));
      return;
    }

    const editBtn = e.target.closest("[data-edit-item]");
    if (editBtn) {
      openEditModal(editBtn.getAttribute("data-edit-item"));
      return;
    }

    const stockBtn = e.target.closest("[data-open-stock]");
    if (stockBtn) {
      openStockModal(stockBtn.getAttribute("data-open-stock"));
      return;
    }

    const delBtn = e.target.closest("[data-delete-item]");
    if (delBtn) {
      openDeleteModal(delBtn.getAttribute("data-delete-item"));
      return;
    }

    const quickDelta = e.target.closest("[data-quick-delta]");
    if (quickDelta) {
      const vid = quickDelta.getAttribute("data-vid");
      const delta = parseInt(quickDelta.getAttribute("data-quick-delta"), 10);
      runQuickDeltaStock(vid, { stock_store: delta });
      return;
    }

    const quickInv = e.target.closest("[data-quick-inv]");
    if (quickInv) {
      const vid = quickInv.getAttribute("data-vid");
      const delta = parseInt(quickInv.getAttribute("data-quick-inv"), 10);
      runQuickDeltaStock(vid, { stock_inv: delta });
      return;
    }

    const askAiBtn = e.target.closest("[data-ask-ai]");
    if (askAiBtn) {
      const item = findProduct(askAiBtn.getAttribute("data-ask-ai"));
      if (item) {
        openChatDrawer();
        sendChat(`Cek stok ${item.brand_or_name} ${item.variant_value || ""} (${item.variant_id})`.trim());
      }
      return;
    }

    const shortcutBtn = e.target.closest(".ai-shortcut-btn");
    if (shortcutBtn) {
      const prompt = shortcutBtn.getAttribute("data-prompt");
      if (prompt) {
        if (state.currentView !== "ai-chat") openChatDrawer();
        sendChat(prompt);
      }
      return;
    }

    const catJump = e.target.closest("[data-cat-jump]");
    if (catJump) {
      state.invFilters.category = catJump.getAttribute("data-cat-jump") || "";
      state.invFilters.page = 1;
      els.invFilterCategory.value = state.invFilters.category;
      switchView("inventory");
      renderInventoryTable();
      return;
    }

    const chatCat = e.target.closest("[data-chat-cat]");
    if (chatCat) {
      sendChat(`Cek stok ${chatCat.getAttribute("data-chat-cat")} yang tersedia`);
      return;
    }

    const lowFilterBtn = e.target.closest("[data-low-filter]");
    if (lowFilterBtn) {
      state.lowStockFilter = lowFilterBtn.getAttribute("data-low-filter") || "ALL";
      renderLowStockTable();
      return;
    }

    const exportBtn = e.target.closest("[data-export]");
    if (exportBtn) {
      triggerExportDownload(
        exportBtn.getAttribute("data-export"),
        exportBtn.getAttribute("data-scope")
      );
      return;
    }

    const tplBtn = e.target.closest("[data-template]");
    if (tplBtn) {
      const fmt = tplBtn.getAttribute("data-template") || "xlsx";
      window.location.href = `${API_BASE}/api/v1/products/import/template?format=${fmt}`;
      return;
    }

    // Tutup dropdown export jika klik di luar
    if (!e.target.closest("#export-menu-btn") && !e.target.closest("#export-menu")) {
      els.exportMenu.classList.add("hidden");
    }
  });

  // Mobile sidebar & Chat Drawer
  els.sidebarOpenBtn.addEventListener("click", () => setMobileSidebar(true));
  els.sidebarCloseBtn.addEventListener("click", () => setMobileSidebar(false));
  els.sidebarBackdrop.addEventListener("click", () => setMobileSidebar(false));

  $("sidebar-add-btn").addEventListener("click", () => {
    setMobileSidebar(false);
    openCreateModal();
  });
  $("sidebar-import-btn").addEventListener("click", () => {
    setMobileSidebar(false);
    openImportModal();
  });
  els.sidebarSyncBtn.addEventListener("click", runSyncEmbeddings);
  els.invSyncBtn.addEventListener("click", runSyncEmbeddings);

  els.openChatDrawerBtn.addEventListener("click", () => {
    if (state.drawerOpen) closeChatDrawer();
    else openChatDrawer();
  });
  els.chatCloseBtn.addEventListener("click", closeChatDrawer);
  els.chatDrawerBackdrop.addEventListener("click", closeChatDrawer);
  els.chatExpandBtn.addEventListener("click", () => switchView("ai-chat"));
  els.newChatBtn.addEventListener("click", resetChatSession);

  // Theme Toggle
  els.themeToggleBtn.addEventListener("click", () => {
    const next = document.documentElement.classList.contains("dark") ? "light" : "dark";
    applyTheme(next);
  });

  // Global Search -> lompat ke Inventory
  els.globalSearchForm.addEventListener("submit", (e) => {
    e.preventDefault();
    state.invFilters.q = els.globalSearchInput.value.trim();
    state.invFilters.page = 1;
    els.invSearch.value = state.invFilters.q;
    switchView("inventory");
    renderInventoryTable();
  });

  // Dashboard Chart Filter
  els.chartDatasetFilter.addEventListener("change", () => renderDashboardCharts());

  // Export Menu Toggle
  els.exportMenuBtn.addEventListener("click", () => {
    els.exportMenu.classList.toggle("hidden");
  });

  // Inventory Filters & Pagination
  els.invSearch.addEventListener("input", () => {
    state.invFilters.q = els.invSearch.value;
    state.invFilters.page = 1;
    renderInventoryTable();
  });
  els.invFilterDataset.addEventListener("change", () => {
    state.invFilters.dataset = els.invFilterDataset.value;
    state.invFilters.page = 1;
    renderInventoryTable();
  });
  els.invFilterCategory.addEventListener("change", () => {
    state.invFilters.category = els.invFilterCategory.value;
    state.invFilters.page = 1;
    renderInventoryTable();
  });
  els.invFilterStatus.addEventListener("change", () => {
    state.invFilters.status = els.invFilterStatus.value;
    state.invFilters.page = 1;
    renderInventoryTable();
  });
  els.invSort.addEventListener("change", () => {
    state.invFilters.sort = els.invSort.value;
    state.invFilters.page = 1;
    renderInventoryTable();
  });
  els.invResetFilters.addEventListener("click", () => {
    state.invFilters = {
      q: "",
      dataset: "",
      category: "",
      status: "",
      sort: "sku_asc",
      page: 1,
      pageSize: state.invFilters.pageSize,
    };
    els.invSearch.value = "";
    els.invFilterDataset.value = "";
    els.invFilterCategory.value = "";
    els.invFilterStatus.value = "";
    els.invSort.value = "sku_asc";
    renderInventoryTable();
  });
  els.invPageSize.addEventListener("change", () => {
    state.invFilters.pageSize = parseInt(els.invPageSize.value, 10) || 25;
    state.invFilters.page = 1;
    renderInventoryTable();
  });
  els.invPrevPage.addEventListener("click", () => {
    if (state.invFilters.page > 1) {
      state.invFilters.page -= 1;
      renderInventoryTable();
    }
  });
  els.invNextPage.addEventListener("click", () => {
    state.invFilters.page += 1;
    renderInventoryTable();
  });

  // Create / Edit Product Submit
  els.productForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.pfError.classList.add("hidden");
    els.pfSubmitBtn.disabled = true;

    const mode = els.pfMode.value;
    const payload = {
      dataset_type: els.pfDataset.value,
      category: els.pfCategory.value.trim(),
      brand_or_name: els.pfBrand.value.trim(),
      variant_value: els.pfVariant.value.trim() || "Standar",
      base_name: els.pfBase.value.trim() || undefined,
      price: Number(els.pfPrice.value || 0),
      stock_store: parseInt(els.pfStockStore.value || "0", 10) || 0,
      stock_inv: parseInt(els.pfStockInv.value || "0", 10) || 0,
      stock_home: parseInt(els.pfStockHome.value || "0", 10) || 0,
      min_stock: parseInt(els.pfMinStock.value || "0", 10) || 0,
    };

    if (mode === "create") {
      if (els.pfVid.value.trim()) payload.variant_id = els.pfVid.value.trim();
      if (els.pfPid.value.trim()) payload.product_id = els.pfPid.value.trim();
    }

    try {
      const url =
        mode === "edit"
          ? `/api/v1/products/${encodeURIComponent(els.pfOriginalVid.value)}`
          : "/api/v1/products";
      const res = await apiFetch(url, {
        method: mode === "edit" ? "PUT" : "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify(payload),
      });
      closeModal("product-modal");
      applyLocalProductUpsert(res.item);
      showToast(
        mode === "edit"
          ? `Barang ${res.item.brand_or_name} berhasil diperbarui.`
          : `Barang baru ${res.item.brand_or_name} (${res.item.variant_id}) berhasil ditambahkan.`,
        "success"
      );
      if (res.warning) {
        showToast(res.warning, "warning");
        loadHealth();
      }
    } catch (err) {
      els.pfError.textContent = err.message;
      els.pfError.classList.remove("hidden");
    } finally {
      els.pfSubmitBtn.disabled = false;
    }
  });

  // Stock Adjust Modal
  for (const btn of document.querySelectorAll(".sf-mode-btn")) {
    btn.addEventListener("click", () => {
      state.stockModal.mode = btn.getAttribute("data-stock-mode");
      updateStockModalModeUi();
    });
  }
  for (const inp of [els.sfStore, els.sfInv, els.sfHome]) {
    inp.addEventListener("input", updateStockModalPreview);
  }
  els.stockForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.sfError.classList.add("hidden");
    els.sfSubmitBtn.disabled = true;
    try {
      const vid = els.sfVid.value;
      const res = await apiFetch(`/api/v1/products/${encodeURIComponent(vid)}/stock`, {
        method: "PATCH",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({
          mode: state.stockModal.mode,
          stock_store: parseInt(els.sfStore.value || "0", 10) || 0,
          stock_inv: parseInt(els.sfInv.value || "0", 10) || 0,
          stock_home: parseInt(els.sfHome.value || "0", 10) || 0,
        }),
      });
      closeModal("stock-modal");
      applyLocalProductUpsert(res.item);
      showToast(
        `Stok ${res.item.brand_or_name} diperbarui → Total ${res.item.total_stock} pcs.`,
        "success"
      );
    } catch (err) {
      els.sfError.textContent = err.message;
      els.sfError.classList.remove("hidden");
    } finally {
      els.sfSubmitBtn.disabled = false;
    }
  });

  // Delete Confirm
  els.deleteConfirmBtn.addEventListener("click", async () => {
    if (!state.deleteTarget) return;
    els.deleteConfirmBtn.disabled = true;
    try {
      const vid = state.deleteTarget.variant_id;
      await apiFetch(`/api/v1/products/${encodeURIComponent(vid)}`, { method: "DELETE" });
      closeModal("delete-modal");
      applyLocalProductDelete(vid);
      showToast(`Varian ${vid} berhasil dihapus permanen.`, "success");
      state.deleteTarget = null;
    } catch (err) {
      showToast(err.message, "error");
    } finally {
      els.deleteConfirmBtn.disabled = false;
    }
  });

  // Import Step 1 (Preview) & Step 2 (Commit)
  els.importUploadForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    const file = els.importFileInput.files && els.importFileInput.files[0];
    if (!file) {
      els.importError.textContent = "Pilih file .csv atau .xlsx terlebih dahulu.";
      els.importError.classList.remove("hidden");
      return;
    }
    els.importError.classList.add("hidden");
    els.importPreviewBtn.disabled = true;
    els.importPreviewBtn.textContent = "Memvalidasi...";

    try {
      const formData = new FormData();
      formData.append("file", file);
      const data = await apiFetch(
        "/api/v1/products/import/preview",
        { method: "POST", body: formData },
        30000
      );
      state.importPreview = data;
      els.impStatTotal.textContent = String(data.total_rows);
      els.impStatNew.textContent = String(data.new_count);
      els.impStatUpd.textContent = String(data.update_count);
      els.impStatErr.textContent = String(data.error_count);

      if (data.error_count > 0 && Array.isArray(data.errors)) {
        els.impErrorsList.innerHTML = data.errors
          .map((er) => `<li><strong>Baris ${er.row}:</strong> ${escapeHtml(er.message)}</li>`)
          .join("");
        els.impErrorsBox.classList.remove("hidden");
      } else {
        els.impErrorsBox.classList.add("hidden");
      }

      els.impPreviewBody.innerHTML = (data.preview_rows || [])
        .map(
          (r) => `
        <tr>
          <td class="py-1.5 px-3">
            <span class="px-1.5 py-0.5 rounded text-[10px] font-bold ${
              r.action === "create"
                ? "bg-emerald-100 text-emerald-700 dark:bg-emerald-500/20 dark:text-emerald-300"
                : "bg-primary-light text-primary dark:bg-primary/20"
            }">${r.action === "create" ? "BARU" : "UPDATE"}</span>
          </td>
          <td class="py-1.5 px-3 font-mono">${escapeHtml(r.variant_id)}</td>
          <td class="py-1.5 px-3 font-semibold text-ink dark:text-white">${escapeHtml(r.brand_or_name)} <span class="font-normal text-ink-muted">(${escapeHtml(r.variant_value)})</span></td>
          <td class="py-1.5 px-3">${escapeHtml(formatRupiah(r.price))}</td>
          <td class="py-1.5 px-3 font-bold">${formatNumber(r.total_stock)}</td>
        </tr>`
        )
        .join("");

      els.importCommitBtn.disabled = data.valid_count <= 0;
      els.importPreviewPanel.classList.remove("hidden");
    } catch (err) {
      els.importError.textContent = err.message;
      els.importError.classList.remove("hidden");
    } finally {
      els.importPreviewBtn.disabled = false;
      els.importPreviewBtn.textContent = "Pratinjau & Validasi";
    }
  });

  els.importCommitBtn.addEventListener("click", async () => {
    if (!state.importPreview) return;
    els.importCommitBtn.disabled = true;
    els.importCommitBtn.textContent = "Mengimpor...";
    try {
      const res = await apiFetch(
        "/api/v1/products/import/commit",
        {
          method: "POST",
          headers: { "Content-Type": "application/json" },
          body: JSON.stringify({ import_id: state.importPreview.import_id }),
        },
        60000
      );
      closeModal("import-modal");
      showToast(
        `Impor selesai: ${res.created} barang baru, ${res.updated} diperbarui.`,
        "success"
      );
      if (res.warning) showToast(res.warning, "warning");
      await refreshAllInventoryData();
    } catch (err) {
      els.importError.textContent = err.message;
      els.importError.classList.remove("hidden");
    } finally {
      els.importCommitBtn.disabled = false;
      els.importCommitBtn.textContent = "Konfirmasi & Impor Sekarang";
    }
  });

  // Admin PIN Modal & Lock Button
  els.pinStatusBtn.addEventListener("click", () => {
    if (!state.auth.pinRequired) return;
    if (state.auth.unlocked) {
      state.auth.token = "";
      state.auth.unlocked = false;
      try {
        sessionStorage.removeItem(ADMIN_TOKEN_KEY);
      } catch {
        // abaikan
      }
      updatePinUi();
      showToast("Sesi admin dikunci kembali.", "info");
    } else {
      ensureAdminUnlocked(() => showToast("Sesi admin terbuka.", "success"));
    }
  });

  els.pinForm.addEventListener("submit", async (e) => {
    e.preventDefault();
    els.pinError.classList.add("hidden");
    els.pinSubmitBtn.disabled = true;
    try {
      const res = await apiFetch("/api/v1/auth/unlock", {
        method: "POST",
        headers: { "Content-Type": "application/json" },
        body: JSON.stringify({ pin: els.pinInput.value }),
      });
      state.auth.token = res.token;
      state.auth.unlocked = true;
      try {
        sessionStorage.setItem(ADMIN_TOKEN_KEY, res.token);
      } catch {
        // abaikan
      }
      updatePinUi();
      closeModal("pin-modal");
      const cb = state.auth.pendingCallback;
      state.auth.pendingCallback = null;
      if (typeof cb === "function") cb();
    } catch (err) {
      els.pinError.textContent = err.message;
      els.pinError.classList.remove("hidden");
    } finally {
      els.pinSubmitBtn.disabled = false;
    }
  });

  // Chat Form & Quick Prompts
  els.chatForm.addEventListener("submit", (e) => {
    e.preventDefault();
    const teks = els.input.value;
    const err = validateChatMessage(teks);
    if (err) {
      els.inputError.textContent = err;
      els.inputError.hidden = false;
      els.input.focus();
      return;
    }
    els.input.value = "";
    els.charCount.hidden = true;
    sendChat(teks);
  });

  els.input.addEventListener("input", () => {
    if (!els.inputError.hidden) els.inputError.hidden = true;
    const len = els.input.value.length;
    if (len >= 800) {
      els.charCount.textContent = `${len}/${MAX_MESSAGE_LEN}`;
      els.charCount.hidden = false;
    } else {
      els.charCount.hidden = true;
    }
  });

  for (const btn of document.querySelectorAll(".quick-prompt")) {
    btn.addEventListener("click", () => {
      sendChat(btn.getAttribute("data-prompt") || btn.textContent || "");
    });
  }

  // Escape closes modals / drawer / mobile sidebar
  document.addEventListener("keydown", (e) => {
    if (e.key !== "Escape") return;
    for (const id of ["pin-modal", "delete-modal", "stock-modal", "import-modal", "product-modal"]) {
      const m = $(id);
      if (m && !m.classList.contains("hidden")) {
        closeModal(id);
        return;
      }
    }
    if (state.drawerOpen) {
      closeChatDrawer();
      return;
    }
    setMobileSidebar(false);
  });
}

// =============================================================================
// 13. Bootstrap
// =============================================================================

async function init() {
  initTheme();
  bindEvents();
  switchView("dashboard");
  await Promise.all([loadAuthStatus(), refreshAllInventoryData(), loadChatHistory()]);
}

init();
