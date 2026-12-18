// URL backend API StationeryIQ.
// - Dev lokal terpisah (frontend di port 5500/5173/4173/3000 atau file://): otomatis ke http://127.0.0.1:8000.
// - Docker / Single-Server / VPS same-origin (localhost:8080, localhost:8000, IP VPS, atau domain):
//   otomatis memakai "" (path relatif /api/v1/*, bebas CORS).
(function configureStationeryApi() {
  if (typeof window.STATIONERYIQ_API === "string" && window.STATIONERYIQ_API.trim() !== "") {
    return;
  }
  const { protocol, hostname, port } = window.location;
  const isFileProtocol = protocol === "file:";
  const isLocalHost = hostname === "localhost" || hostname === "127.0.0.1" || hostname === "";
  const isSeparateFrontendDevPort = ["5500", "5173", "4173", "3000"].includes(port);
  window.STATIONERYIQ_API = isFileProtocol || (isLocalHost && isSeparateFrontendDevPort)
    ? "http://127.0.0.1:8000"
    : "";
})();
