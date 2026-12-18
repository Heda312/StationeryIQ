// URL backend API StationeryIQ.
// - Lokal (localhost / 127.0.0.1): otomatis mengarah ke FastAPI lokal port 8000.
// - Produksi (VPS same-origin via Caddy reverse proxy): pakai "" (path relatif /api/v1/*, bebas CORS).
// - Jika backend berada di domain terpisah (mis. Railway / subdomain api.), ganti nilai di cabang produksi.
(function configureStationeryApi() {
  if (typeof window.STATIONERYIQ_API === "string" && window.STATIONERYIQ_API.trim() !== "") {
    return;
  }
  const host = window.location.hostname;
  const isLocal = host === "localhost" || host === "127.0.0.1" || host === "";
  window.STATIONERYIQ_API = isLocal ? "http://127.0.0.1:8000" : "";
})();
