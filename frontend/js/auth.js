// Este archivo se encarga de **guardar el token**, **revisar si el usuario ya inició sesión** y
// **mandarlo a `login.html` si intenta entrar a una página privada sin token**.

// Nombre estándar de la clave del token para todo el frontend.
// Si luego el backend usa otro nombre, solo cambias esta constante aquí.
const TOKEN_KEY = "jwt_token";

// Guarda el token en localStorage
function guardarToken(token) {
  localStorage.setItem(TOKEN_KEY, token);
}

// Obtiene el token actual (o null si no existe)
function obtenerToken() {
  return localStorage.getItem(TOKEN_KEY);
}

// Borra el token al cerrar sesión
function cerrarSesion() {
  localStorage.removeItem(TOKEN_KEY);
  window.location.href = "login.html";
}

// Protege una vista: si no hay token, redirige a login.html
function requerirAuth() {
  const token = obtenerToken();
  if (!token) {
    window.location.href = "login.html";
  }
}

// Si el usuario ya tiene token y abre login.html, lo manda directo a index.html
function redirigirSiAutenticado() {
  const token = obtenerToken();
  if (token) {
    window.location.href = "index.html";
  }
}
