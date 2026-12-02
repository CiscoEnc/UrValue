// Este archivo busca un contenedor <div id="navbar"></div> en la página
// y pinta el menú con enlaces a cada sección y el botón para cerrar sesión.

function renderNavbar(paginaActiva = "") {
  const contenedor = document.getElementById("navbar");
  if (!contenedor) return;

  const enlaces = [
    { href: "index.html", texto: "Inicio", clave: "inicio" },
    { href: "sql.html", texto: "Módulo SQL", clave: "sql" },
    { href: "mongo.html", texto: "Mongo", clave: "mongo" },
    { href: "planes.html", texto: "Suscripciones", clave: "planes" }
  ];

  const itemsHtml = enlaces
    .map((item) => {
      const activo = item.clave === paginaActiva
        ? 'style="font-weight: bold; text-decoration: underline;"'
        : "";
      return `<a href="${item.href}" ${activo}>${item.texto}</a>`;
    })
    .join("");

  contenedor.innerHTML = `
    <nav style="display: flex; justify-content: space-between; align-items: center; padding: 12px 20px; border-bottom: 1px solid #ccc; margin-bottom: 20px;">
      <div style="display: flex; align-items: center; gap: 16px;">
        <strong style="margin-right: 8px;">Proyecto BD Dual</strong>
        ${itemsHtml}
      </div>
      <button type="button" id="btn-logout">Cerrar sesión</button>
    </nav>
  `;

  const btnLogout = document.getElementById("btn-logout");
  if (btnLogout) {
    btnLogout.addEventListener("click", cerrarSesion);
  }
}
