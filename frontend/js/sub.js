const API_BASE_URL = "http://127.0.0.1:5000/api";
const TOKEN_PRUEBA_ZMG = "token_prueba_zmg";

const PLANES_RESPALDO_ZMG = [
  {
    id: "plan-esencial-zmg",
    nombre: "ZMG Esencial",
    precioMensual: 299,
    descripcion: "Consultas urbanas base y reportes esenciales para zonas de la ZMG."
  },
  {
    id: "plan-pro-zmg",
    nombre: "ZMG Analítica Pro",
    precioMensual: 799,
    descripcion: "Cruces socioeconómicos, comercio, densidad y consultas históricas de la ZMG."
  },
  {
    id: "plan-institucional-zmg",
    nombre: "ZMG Institucional / Equipo",
    precioMensual: 1999,
    descripcion: "Acceso multiusuario, reportes exportables y monitoreo continuo de zonas estratégicas."
  }
];

let planesZmg = [...PLANES_RESPALDO_ZMG];
let planSeleccionado = planesZmg[0];

function formatearMoneda(monto) {
  return `$${Number(monto).toLocaleString("es-MX")} MXN`;
}

function normalizarPlan(plan) {
  return {
    id: plan.id,
    nombre: plan.nombre,
    precioMensual:
      plan.precioMensual ??
      plan.precio_mensual ??
      plan.precio_mensual_mxn ??
      0,
    descripcion: plan.descripcion ?? ""
  };
}

function calcularPrecioFinal() {
  const periodicidad = document.getElementById("periodicidad").value;
  if (periodicidad === "anual") {
    return Math.round(planSeleccionado.precioMensual * 12 * 0.85);
  }
  return planSeleccionado.precioMensual;
}

function renderPlanes() {
  const contenedor = document.getElementById("lista-planes");
  contenedor.innerHTML = planesZmg
    .map((plan) => {
      const activo = plan.id === planSeleccionado.id;
      return `
        <div style="border: 1px solid ${activo ? "#000" : "#ccc"}; padding: 12px; margin-bottom: 12px; border-radius: 6px;">
          <strong>${plan.nombre}</strong> — ${formatearMoneda(plan.precioMensual)} / mes
          <p style="margin: 6px 0;">${plan.descripcion}</p>
          <button type="button" onclick="seleccionarPlan('${plan.id}')">
            ${activo ? "Seleccionado" : "Elegir plan"}
          </button>
        </div>
      `;
    })
    .join("");
}

function seleccionarPlan(idPlan) {
  const encontrado = planesZmg.find((p) => p.id === idPlan);
  if (encontrado) {
    planSeleccionado = encontrado;
    renderPlanes();
    actualizarResumen();
  }
}

function actualizarResumen() {
  const periodicidad = document.getElementById("periodicidad").value;
  const zona = document.getElementById("zona-zmg").value;
  const total = calcularPrecioFinal();

  document.getElementById("resumen-plan").textContent = planSeleccionado.nombre;
  document.getElementById("resumen-periodicidad").textContent =
    periodicidad === "anual" ? "Anual (15% desc. aplicado)" : "Mensual";
  document.getElementById("resumen-zona").textContent = zona;
  document.getElementById("resumen-total").textContent = formatearMoneda(total);
}

async function cargarPlanesDesdeApi() {
  try {
    const resp = await fetch(`${API_BASE_URL}/suscripciones/planes`);
    if (!resp.ok) throw new Error(`HTTP ${resp.status}`);

    const data = await resp.json();
    if (Array.isArray(data.planes) && data.planes.length > 0) {
      planesZmg = data.planes.map(normalizarPlan);
      const mismoPlan = planesZmg.find((p) => p.id === planSeleccionado.id);
      planSeleccionado = mismoPlan || planesZmg[0];
    }
  } catch (err) {
    console.warn("Usando planes locales de respaldo:", err.message);
  }

  renderPlanes();
  actualizarResumen();
}

function resolverToken() {
  if (typeof obtenerToken === "function") {
    const tokenExterno = obtenerToken();
    if (tokenExterno) return tokenExterno;
  }
  return localStorage.getItem("token") || TOKEN_PRUEBA_ZMG;
}

function construirHeaders() {
  const headers = { "Content-Type": "application/json" };
  const token = resolverToken();
  if (token) {
    headers.Authorization = `Bearer ${token}`;
  }
  return headers;
}

async function enviarSuscripcion(e) {
  e.preventDefault();

  const payload = {
    plan_id: planSeleccionado.id,
    periodicidad: document.getElementById("periodicidad").value,
    zona_zmg: document.getElementById("zona-zmg").value,
    notas: document.getElementById("notas-zmg").value.trim()
  };

  const salida = document.getElementById("resultado-mock");
  salida.style.display = "block";
  salida.textContent = "Enviando solicitud al backend...";

  try {
    const resp = await fetch(`${API_BASE_URL}/suscripciones`, {
      method: "POST",
      headers: construirHeaders(),
      body: JSON.stringify(payload)
    });

    const data = await resp.json();
    salida.textContent = JSON.stringify(
      {
        http_status: resp.status,
        respuesta_backend: data
      },
      null,
      2
    );
  } catch (err) {
    salida.textContent = JSON.stringify(
      {
        error: "No se pudo conectar con el backend en FastAPI",
        detalle: err.message,
        payload_enviado: payload
      },
      null,
      2
    );
  }
}

function inicializarSuscripcion() {
  renderPlanes();
  actualizarResumen();
  cargarPlanesDesdeApi();

  document.getElementById("periodicidad").addEventListener("change", actualizarResumen);
  document.getElementById("zona-zmg").addEventListener("change", actualizarResumen);
  document.getElementById("form-plan").addEventListener("submit", enviarSuscripcion);
}

document.addEventListener("DOMContentLoaded", inicializarSuscripcion);
