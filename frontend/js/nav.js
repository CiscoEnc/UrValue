function renderNavbar(paginaActiva) {
  const navContainer = document.getElementById("navbar");
  if (!navContainer) return;

  let nombreUsuario = "Inversionista";
  try {
    const userData = JSON.parse(localStorage.getItem("urvalue_user") || "{}");
    if (userData.nombre) nombreUsuario = userData.nombre;
  } catch (e) {}

  navContainer.innerHTML = `
    <nav>
      <div style="display:flex; align-items:center; gap:20px; flex-wrap:wrap;">
        <a href="index.html" style="font-size:1.25rem; font-weight:800; color:#facc15; padding-left:0;">
          UrValue <span style="font-size:0.75rem; font-weight:500; color:#a8a29e;">ZMG</span>
        </a>
        <a href="index.html" class="${paginaActiva === 'inicio' ? 'active' : ''}">Comparador y Mercado</a>
        <a href="sql.html" class="${paginaActiva === 'sql' ? 'active' : ''}">Catálogo Propiedades</a>
        <a href="mongo.html" class="${paginaActiva === 'mongo' ? 'active' : ''}">Analítica Urbana</a>
        <a href="planes.html" class="${paginaActiva === 'planes' ? 'active' : ''}">Planes Pro</a>
      </div>
      <div style="display:flex; align-items:center; gap:14px;">
        <span style="font-size:0.88rem; color:#a8a29e;">Hola, <strong style="color:#fafaf9;">${nombreUsuario}</strong></span>
        <button onclick="cerrarSesion()">Cerrar sesión</button>
      </div>
    </nav>
  `;
}