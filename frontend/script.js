const API_URL = "http://localhost:8000";
const statusEl = document.getElementById("apiStatus");
const form = document.getElementById("fraudForm");
const button = document.getElementById("submitBtn");

async function checkApi() {
  try {
    const response = await fetch(`${API_URL}/health`);
    if (!response.ok) throw new Error("API no disponible");
    const data = await response.json();
    statusEl.textContent = `API activa · Modelo ${data.modelo_version} (SHA: ${data.artifact_sha256})`;
    document.querySelector(".dot").style.background = "#20a36b";
  } catch {
    statusEl.textContent = "API desconectada: inicia uvicorn backend.app:app";
  }
}

form.addEventListener("submit", async (event) => {
  event.preventDefault();
  const transaction_id = document.getElementById("txnId").value.trim() || null;
  const monto = Number(document.getElementById("monto").value);
  const hora = Number(document.getElementById("hora").value);
  const pais_riesgoso = Number(document.getElementById("pais").value);

  button.disabled = true;
  button.textContent = "Analizando…";
  try {
    const response = await fetch(`${API_URL}/predict`, {
      method: "POST",
      headers: {"Content-Type": "application/json"},
      body: JSON.stringify({transaction_id, monto, hora, pais_riesgoso})
    });
    const data = await response.json();
    if (!response.ok) throw new Error(data.detail || "Error de la API");

    document.getElementById("result").classList.remove("hidden");
    const label = document.getElementById("resultLabel");
    label.textContent = data.resultado;
    label.className = `result-label ${data.prediccion === 1 ? "danger" : "safe"}`;
    document.getElementById("probability").textContent = `${(data.probabilidad_fraude * 100).toFixed(1)}%`;
    document.getElementById("risk").textContent = data.nivel_riesgo;
    document.getElementById("factors").textContent = data.factores_clave.join(", ");
    document.getElementById("meterFill").style.width = `${Math.max(0, Math.min(100, data.probabilidad_fraude * 100))}%`;
    document.getElementById("explanation").textContent =
      `Request ID: ${data.request_id} · Modelo: ${data.modelo_version} · Umbral: ${data.umbral_referencia} · Latencia: ${data.latencia_ms} ms`;
  } catch (err) {
    alert(err.message);
  } finally {
    button.disabled = false;
    button.textContent = "Ejecutar inferencia auditada";
  }
});

checkApi();
