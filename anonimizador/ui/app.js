"use strict";
/* Todo el texto de documentos entra como texto (nunca como HTML). */
const $ = (s, r = document) => r.querySelector(s);
const E = { vista: "anonimizar", ini: null, ajustes: null, bovedas: [], sel: null, marcados: new Set(), cerradas: new Set(), destino: "", trabajo: null, doc: null, hechos: null, texto: "", explorar: null, visor: null, turno: 0 };
const ICO = {
  escudo: "M12 3l7 3v5c0 4.5-3 8-7 10-4-2-7-5.5-7-10V6zM9 12l2 2 4-4",
  doc: "M6 3h8l4 4v14H6zM14 3v4h4M9 12h6M9 16h4", candado: "M6 11h12v9H6zM8.5 11V7.5a3.5 3.5 0 0 1 7 0V11", volver: "M4 12a8 8 0 1 0 2.5-5.8M4 4v4h4",
  ajustes: "M4 7h9M17 7h3M4 17h3M11 17h9M15 5v4M9 15v4", ojo: "M2.5 12S6 5.5 12 5.5 21.5 12 21.5 12 18 18.5 12 18.5 2.5 12 2.5 12zM12 9.5a2.5 2.5 0 1 0 0 5 2.5 2.5 0 0 0 0-5z",
  carpeta: "M3 6h6l2 2h10v11H3z", subir: "M12 15V4M8 8l4-4 4 4M4 15v3a2 2 0 0 0 2 2h12a2 2 0 0 0 2-2v-3", abierto: "M6 11h12v9H6zM8.5 11V7a3.5 3.5 0 0 1 6.7-1.4", copias: "M8 7h11v13H8zM5 16V4h10M11 12h5M11 16h5", escritorio: "M3 5h18v11H3zM9 20h6M12 16v4", documentos: "M6 3h8l4 4v14H6zM14 3v4h4", descargas: "M12 4v11M8 11l4 4 4-4M5 20h14", nube: "M7 18a4 4 0 0 1-.5-8A5.5 5.5 0 0 1 17 9a4.5 4.5 0 0 1 0 9z", disco: "M3 13h18v6H3zM5 13l2-8h10l2 8M17 16v.1", izda: "M15 6l-6 6 6 6",
  arriba: "M6 15l6-6 6 6", abajo: "M6 9l6 6 6-6", dcha: "M9 6l6 6-6 6",
  actualizar: "M20 12a8 8 0 0 1-14.5 4.5M4 12a8 8 0 0 1 14.500-4.500M18.500 3v4.500H14M5.500 21v-4.500H10",
  alerta: "M12 4l9 16H3zM12 10v5M12 17.5v.1", alto: "M8.5 3h7L21 8.5v7L15.5 21h-7L3 15.5v-7zM9 9l6 6M15 9l-6 6", bien: "M12 3a9 9 0 1 0 0 18 9 9 0 0 0 0-18zM8 12.5l2.8 2.8L16 9.5"
};

function h(tag, props, ...hijos) {
  const e = document.createElement(tag);
  for (const [k, v] of Object.entries(props || {})) {
    if (v == null || v === false) continue;
    if (k.startsWith("on")) e.addEventListener(k.slice(2), v);
    else if (k === "class") e.className = v;
    else if (["checked", "value", "disabled", "hidden", "indeterminate"].includes(k)) e[k] = v;
    else e.setAttribute(k, v === true ? "" : v);
  }
  e.append(...hijos.flat(9).filter((x) => x != null && x !== false));
  return e;
}
function ico(n, t = 20) {
  const s = document.createElementNS("http://www.w3.org/2000/svg", "svg"), p = document.createElementNS("http://www.w3.org/2000/svg", "path");
  s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("width", t); s.setAttribute("height", t); s.setAttribute("aria-hidden", "true");
  p.setAttribute("d", ICO[n]); s.append(p); return s;
}
const btn = (txt, fn, cls = "", p = {}) => h("button", { type: "button", class: "btn " + cls, onclick: fn, ...p }, txt);
const plural = (n, uno, varios) => `${n} ${n === 1 ? uno : varios}`;

async function api(nombre, args) {
  const r = window.pywebview ? await window.pywebview.api.llamar(nombre, args || {}) : await window.puentePruebas(nombre, args || {});
  if (r.error) throw new Error(r.error);
  return r.ok;
}
/* Con un diálogo abierto, lo de fuera no se ve ni se lee: los avisos pasan dentro */
const encima = (e) => { const c = [...document.querySelectorAll("dialog[open]")].at(-1) || document.body; if (e.parentNode !== c) c.append(e); return e; };
const decir = (t) => { $("#voz").textContent = t; };
function avisar(t) { const a = encima($("#aviso")); a.replaceChildren(h("div", {}, t)); clearTimeout(avisar.t); avisar.t = setTimeout(() => a.replaceChildren(), 5000); }
function alerta(e) { encima($("#alerta")).replaceChildren(h("div", { class: "nota err" }, h("span", {}, e.message || String(e)), btn("Cerrar", () => $("#alerta").replaceChildren()))); }
const con = (f) => async (...a) => { try { $("#alerta").replaceChildren(); return await f(...a); } catch (e) { alerta(e); } };
async function copiar(t) {
  try { await navigator.clipboard.writeText(t); } catch {
    const x = h("textarea", { class: "oculto" }); x.value = t; document.body.append(x); x.select();
    const ok = document.execCommand("copy"); x.remove(); if (!ok) return alerta(new Error("No se ha podido copiar."));
  }
  avisar("Copiado. Revísalo antes de compartirlo.");
}

/* ---------- diálogos ---------- */
function dialogo(titulo, cuerpo, { aceptar = "Aceptar", cancelar = "Cancelar", peligro = false, libre = false, hacer = async () => true } = {}) {
  return new Promise((fin) => {
    const err = h("p", { class: "nota err", role: "alert", hidden: true });
    let valor;
    const ok = aceptar && h("button", { class: "btn " + (peligro ? "pel" : "pri") }, aceptar);
    const f = h("form", { onsubmit: async (ev) => {
      ev.preventDefault(); if (!ok || ok.disabled) return; ok.disabled = true; err.hidden = true;
      try { valor = await hacer(new FormData(f), d); d.returnValue = "si"; d.close("si"); } catch (e) { err.textContent = e.message; err.hidden = false; ok.disabled = false; }
    } }, h("h2", { id: "dt" }, titulo), cuerpo, err, h("div", { class: "acc" }, cancelar && btn(cancelar, () => d.close("no")), ok));
    const d = h("dialog", { "aria-labelledby": "dt" }, f);
    d.addEventListener("cancel", (e) => { if (!cancelar && !libre) e.preventDefault(); });
    d.addEventListener("close", () => {
      if (!cancelar && !libre && d.returnValue !== "si") return d.showModal(); // la clave de recuperación no se puede perder con Escape
      for (const x of ["#aviso", "#alerta"]) if (d.contains($(x))) document.body.append($(x));
      d.remove(); if (E.pendiente && !$("dialog")) { E.pendiente = false; if (["carpetas", "explorar", "ia"].includes(E.vista)) ir(E.vista, false); }
      fin(d.returnValue === "si" ? (valor ?? true) : null);
    });
    document.body.append(d); d.showModal();
  });
}
const campo = (id, txt, p = {}, ayuda) => h("div", { class: "col", style: "gap:6px" }, h("label", { for: id, style: "font-weight:600" }, txt), h("input", { id, name: id, class: "fld", autocomplete: "off", spellcheck: "false", "aria-describedby": ayuda ? id + "-a" : null, ...p }), ayuda && h("p", { class: "mu pq", id: id + "-a" }, ayuda));
const claveNueva = () => [campo("clave", "Contraseña", { type: "password", required: true, minlength: 8, autocomplete: "new-password" }, "Al menos 8 caracteres. Mejor una frase larga."), campo("clave2", "Repite la contraseña", { type: "password", required: true, autocomplete: "new-password" })];
function leerClave(fd) { if (fd.get("clave") !== fd.get("clave2")) throw new Error("Las contraseñas no coinciden."); return fd.get("clave"); }
const mostrarRecuperacion = (rec, nombre) => dialogo("Guarda tu clave de recuperación", [
  h("p", {}, `Es la única forma de entrar en «${nombre}» si olvidas la contraseña. No se volverá a mostrar.`), h("p", { class: "codigo" }, rec),
  h("p", { class: "mu pq" }, "No la guardes en la misma carpeta ni la pegues en una IA."),
  h("div", { class: "fila" }, btn("Copiar", () => copiar(rec)), btn("Imprimir", () => window.print())),
  h("label", { class: "op" }, h("input", { type: "checkbox", required: true }), "La he guardado en un lugar seguro")], { aceptar: "Continuar", cancelar: null });
async function pedirClave(b, tarea = false) {
  return dialogo(`Abrir «${b.nombre}»`, campo("clave", "Contraseña", { type: "password", required: true, autocomplete: "current-password" }), { aceptar: "Abrir", hacer: async (fd) => { await api("boveda_abrir", { id: b.id, clave: fd.get("clave"), tarea }); await refrescar(); return true; } });
}

/* ---------- navegación ---------- */
const MENU = [["Trabajar"], ["anonimizar", "Anonimizar", "doc"], ["recuperar", "Volver a poner los datos", "volver"], ["Mis documentos"], ["carpetas", "Mis archivos", "carpeta"], ["visor", "Ver documentos", "ojo"], ["Usar la IA con cuidado"], ["ia", "Proteger de la IA", "escudo"], ["riesgos", "Riesgos de la IA", "alerta"], [""], ["ajustes", "Ajustes", "ajustes"], ["actualizar", "Actualizaciones", "actualizar"]];
/* Al repintar, el foco del teclado vuelve al mismo control */
const senas = (e) => e.id || e.dataset.k || e.getAttribute("aria-label") || (e.tagName === "BUTTON" ? e.textContent : "");
function repintar(sitio, nodos) {
  const a = document.activeElement, k = a && a !== sitio && sitio.contains(a) ? senas(a) : ""; sitio.replaceChildren(...nodos);
  if (k) ([...sitio.querySelectorAll("button,input,select,textarea,summary,[tabindex]")].find((x) => senas(x) === k && !x.disabled) || $("h1", sitio))?.focus({ preventScroll: true });
}
const aTrabajo = () => E.analizando ? "analizando" : E.trabajo ? (E.hechos ? "hecho" : "revision") : "anonimizar";
function lateral() {
  const act = { revision: "anonimizar", analizando: "anonimizar", hecho: "anonimizar", explorar: "carpetas" }[E.vista] || E.vista, ab = E.bovedas.filter((b) => b.abierta);
  repintar($("#lateral"), [h("div", { class: "marca" }, h("button", { type: "button", id: "mascota", "aria-label": "Ver el consejo", onclick: () => saludar() }, h("img", { src: "mascota.png", alt: "", width: 48, height: 73 })), h("p", {}, "preservat", h("b", {}, "IA"), "s")),
    ...MENU.map(([id, n, i]) => !n ? h("p", { class: "grupo" }, id) : h("button", { type: "button", class: "nav", "aria-current": act === id ? "page" : null, onclick: () => ir(id === "anonimizar" ? aTrabajo() : id === "carpetas" && E.explorar && !["explorar", "carpetas"].includes(E.vista) ? "explorar" : id) }, ico(i), n)),
    E.bovedas.length > 0 && act !== "carpetas" && h("section", { class: "card", "aria-label": "Carpetas seguras abiertas", style: "margin-top:18px;padding:14px;display:flex;flex-direction:column;gap:10px" },
      h("p", { style: "font-weight:600", role: "status" }, ab.length ? plural(ab.length, "carpeta segura abierta", "carpetas seguras abiertas") : "Carpetas seguras cerradas"),
      ab.map((b) => h("div", { class: "col", style: "gap:6px" }, h("p", { class: "rompe pq" }, b.nombre), btn("Cerrar ahora", con(() => cerrarBoveda(b)), "pri", { "aria-label": "Cerrar ahora " + b.nombre }))),
      ab.length > 1 && btn("Cerrar todas", con(async () => { await api("boveda_cerrar_todas"); await refrescar(true); }))),
    h("div", { class: "pie" }, h("p", { class: "mu pq", style: "padding:0 12px" }, "Todo se procesa en este equipo. Tus documentos no se envían a ningún sitio."), btn("Salir de la app", con(salir)))].filter(Boolean));
}
async function salir() { if (E.saliendo) return; E.saliendo = true; try { if (await dejarTrabajo("Salir sin guardar")) await api("salir"); } finally { E.saliendo = false; } }
window.alCerrar = con(salir);
const PINTA = {};
async function ir(v, foco = true) {
  E.vista = v; const t = ++E.turno; lateral();
  const nodos = await PINTA[v](); if (t !== E.turno) return;
  const p = $("#principal"), t1 = [nodos].flat(9).filter(Boolean); const y = scrollY; repintar(p, t1); $(".pestanas .activa")?.scrollIntoView({ block: "nearest", inline: "nearest" }); const t2 = $("h1", p); if (t2) t2.tabIndex = -1;
  if (foco) { t2?.focus({ preventScroll: true }); if (innerWidth <= 760) p.scrollIntoView(); else scrollTo(0, 0); } else scrollTo(0, y);
  if (PINTA[v].luego) await con(PINTA[v].luego)();
}
async function refrescar(repintar) {
  const n = (await api("estado")).bovedas, cambia = JSON.stringify(n) !== JSON.stringify(E.bovedas); E.bovedas = n;
  if (!cambia) return;
  lateral();
  if (E.porta?.id && !n.find((b) => b.id === E.porta.id)?.abierta) E.porta = null;
  if (E.explorar?.tipo === "boveda" && !n.find((b) => b.id === E.explorar.id)) { E.explorar = null; if (E.vista === "explorar") return ir("carpetas"); }
  if (E.visor?.fuente.tipo === "boveda" && !n.find((b) => b.id === E.visor.fuente.id)?.abierta) { E.visor = null; if (E.vista === "visor") return ir("visor"); }
  if (E.vista === "revision" && !!cerradaDe(docActual()) !== !!$("#cerrada")) return ir("revision", false);
  if (repintar !== false && ["carpetas", "explorar", "ia"].includes(E.vista)) { if ($("dialog")) E.pendiente = true; else ir(E.vista, false); }
}
async function cerrarBoveda(b) { await api("boveda_cerrar", { id: b.id }); await refrescar(true); avisar(`«${b.nombre}» está cerrada`); }
const cab = (t, sub, ...acc) => h("div", { class: "cab" }, h("div", {}, h("h1", {}, t), sub && h("p", { class: "mu rompe", style: "margin-top:6px" }, sub)), h("div", { class: "fila" }, acc));

/* ---------- anonimizar ---------- */
function elegirPais(id) {
  const s = h("select", { id, class: "fld", onchange: con(async () => {
    try { const r = await api("cambiar_pais", { pais: s.value }); E.ajustes = r.ajustes; E.ini.categorias = r.categorias; } catch (e) { s.value = E.ajustes.region; throw e; }
    if (E.vista === "ajustes") { await ir("ajustes", false); $("#" + id)?.focus(); }
  }) }, E.ini.paises.map((p) => h("option", { value: p.id }, p.nombre)));
  s.value = E.ajustes.region; return s;
}
function usarSeleccion(s, todo = true, pintar = true) {
  if (!s) return;
  const copias = E.bovedas.find((b) => b.id === s.boveda && b.copias_existe)?.copias; if (copias || E.deBoveda) E.destino = copias || ""; E.deBoveda = !!copias;
  E.sel = s; E.trabajo = null; E.hechos = null; E.cerradas = new Set(); E.marcados = new Set(todo ? s.docs.map((d) => d.rel) : []);
  if (pintar) ir("anonimizar");
}
window.alSoltar = con(async (r) => { if (r.error) throw new Error(r.error); if (document.querySelector("dialog")) return; if (await dejarTrabajo()) usarSeleccion(await api("seleccion")); });
async function dejarTrabajo(aceptar = "Dejar la revisión") {
  if (E.analizando) { if (!await dialogo("¿Cancelar la búsqueda?", h("p", {}, "Todavía se están buscando datos sensibles."), { aceptar: "Cancelar la búsqueda", cancelar: "Seguir" })) return false; await api("descartar", { conservar: true }); E.analizando = false; return true; }
  if (!E.trabajo) return true;
  const pend = E.trabajo.docs.some((d) => d.pendiente), texto = E.trabajo.docs.some((d) => d.texto);
  if (pend && !await dialogo("¿Dejar esta revisión?", h("p", {}, texto ? "No has copiado el resultado tal como está ahora. Se perderá lo que has revisado." : "Hay documentos sin guardar. Se perderá lo que has revisado."), { aceptar, cancelar: "Seguir revisando" })) return false;
  E.trabajo = E.hechos = null; return true;
}
/* Siempre arriba a la derecha: borra lo elegido o escrito y vuelve al principio */
const limpiar = () => btn("Limpiar y volver al inicio", con(empezarDeNuevo), "", { id: "limpiar" });
async function anonimizarTexto() {
  if (!E.texto.trim()) { $("#texto")?.focus(); throw new Error("Escribe o pega un texto."); }
  usarSeleccion(await api("elegir_texto", { texto: E.texto }), true, false); await analizar();
}
async function empezarDeNuevo() { if (!await dejarTrabajo()) return; const c = await api("descartar"); await refrescar(); E.sel = null; E.texto = ""; await ir("anonimizar"); if (c?.length) avisar(`Se ha cerrado: ${c.join(", ")}`); }

async function usarSegura() {
  if (!E.bovedas.length) return dialogo("No tienes carpetas seguras", h("p", {}, "Crea una o convierte una carpeta que ya tengas."), { aceptar: "Ir a carpetas seguras" }).then((x) => x && ir("carpetas"));
  const lista = E.bovedas.map((b, i) => h("label", { class: "op", style: "border-top:1px solid var(--ln);padding:8px 0" }, h("input", { type: "radio", name: "id", value: b.id, required: true, checked: i === 0, disabled: !b.existe }),
    h("span", { class: "rompe" }, h("span", { style: "display:block;font-weight:600" }, b.nombre), h("span", { class: "mu pq" }, b.existe ? (b.abierta ? "Abierta" : "Cerrada") : "No se encuentra"))));
  const id = await dialogo("Elige una carpeta segura", h("fieldset", { style: "border:0;padding:0;margin:0" }, h("legend", { class: "oculto" }, "Tus carpetas seguras"), lista), { aceptar: "Continuar", hacer: async (fd) => fd.get("id") });
  if (!id) return;
  const b = E.bovedas.find((x) => x.id === id);
  if (!b.abierta && !await pedirClave(b, true)) return;
  usarSeleccion(await api("elegir_boveda", { id }), false);
}
function construirArbol(docs) {
  const raiz = { nombre: "", hijos: new Map(), docs: [] };
  for (const d of docs) {
    const p = d.rel.split("/"); let n = raiz; n.docs.push(d.rel);
    p.slice(0, -1).forEach((x, i) => { if (!n.hijos.has(x)) n.hijos.set(x, { nombre: x, ruta: p.slice(0, i + 1).join("/"), hijos: new Map(), docs: [] }); n = n.hijos.get(x); n.docs.push(d.rel); });
    n.hijos.set("/" + p.at(-1), { nombre: p.at(-1), doc: d, ruta: d.rel, docs: [d.rel] });
  }
  return raiz;
}
const visibles = () => E.sel.docs.filter((d) => E.ajustes.subcarpetas || d.rel.split("/").length <= 2);
function pintarArbol() {
  const ul = $("#arbol"); if (!ul) return;
  const foco = document.activeElement?.dataset?.k, filas = [], docs = visibles();
  const baja = (n, niv) => { for (const x of [...n.hijos.values()].sort((a, b) => !!a.doc - !!b.doc || a.nombre.localeCompare(b.nombre, "es", { numeric: true }))) {
    const m = x.docs.filter((r) => E.marcados.has(r)).length, cerrada = E.cerradas.has(x.ruta);
    filas.push(h("li", { style: `padding-left:${12 + niv * 24}px` },
      x.doc ? h("span", { style: "width:32px" }) : h("button", { type: "button", class: "btn ico", style: "border:0;width:32px;background:none", "data-k": "b" + x.ruta, "aria-expanded": String(!cerrada), "aria-label": "Contenido de " + x.nombre, onclick: () => { cerrada ? E.cerradas.delete(x.ruta) : E.cerradas.add(x.ruta); pintarArbol(); } }, ico(cerrada ? "dcha" : "abajo", 16)),
      h("label", { class: "op" }, h("input", { type: "checkbox", "data-k": "c" + x.ruta, checked: m === x.docs.length, indeterminate: m > 0 && m < x.docs.length, onchange: (e) => { x.docs.forEach((r) => e.target.checked ? E.marcados.add(r) : E.marcados.delete(r)); pintarArbol(); } }), ico(x.doc ? "doc" : "carpeta"), h("span", { class: "rompe", style: x.doc ? "" : "font-weight:600" }, x.nombre)),
      x.doc && btn("Ver", () => verDocumento(x.doc.fuente, x.nombre), "", { "aria-label": "Ver " + x.nombre })));
    if (!x.doc && !cerrada) baja(x, niv + 1);
  } };
  baja(construirArbol(docs), 0);
  ul.replaceChildren(...filas);
  if (foco) [...ul.querySelectorAll("[data-k]")].find((x) => x.dataset.k === foco)?.focus();
  const n = docs.filter((d) => E.marcados.has(d.rel)).length;
  $("#cuantos").textContent = plural(n, "documento elegido", "documentos elegidos") + (E.sel.saltados ? `. ${plural(E.sel.saltados, "archivo no compatible", "archivos no compatibles")}` : "");
  $("#buscarDatos").disabled = !n;
}
PINTA.anonimizar = () => {
  if (E.sel?.texto) E.sel = null;
  const quita = limpiar(), va = btn("Buscar datos sensibles", con(anonimizarTexto), "", { id: "buscarTexto" }), hay = () => { quita.disabled = !E.sel && !E.texto; va.disabled = !E.texto.trim(); };
  const campoTexto = h("textarea", { id: "texto", class: "fld", spellcheck: "false", placeholder: "Por ejemplo, un correo o un mensaje", oninput: () => { E.texto = campoTexto.value; hay(); } }); campoTexto.value = E.texto; hay();
  const zona = h("section", { class: "card soltar", "aria-label": "Elegir documentos" }, ico("subir", 38), h("div", {}, h("h2", {}, "Arrastra aquí archivos o carpetas"), h("p", { class: "mu" }, "PDF, Word, Excel y texto")),
    h("div", { class: "fila", style: "justify-content:center" }, btn("Elegir archivos…", con(async () => usarSeleccion(await api("elegir_archivos"))), E.sel ? "" : "pri"), btn("Elegir carpeta…", con(async () => usarSeleccion(await api("elegir_carpeta")))), btn("Usar carpeta segura…", con(usarSegura))));
  zona.addEventListener("dragover", (e) => { e.preventDefault(); zona.classList.add("encima"); }); ["dragleave", "drop"].forEach((x) => zona.addEventListener(x, () => zona.classList.remove("encima")));
  const hondo = E.sel?.docs.some((d) => d.rel.split("/").length > 2);
  return [cab("Anonimizar", "Documentos o texto. Tus originales no se modifican.", quita), !E.sel && h("ol", { class: "pasos", "aria-label": "Cómo funciona" }, ["Elige documentos o pega un texto", "Revisa qué se oculta", "Da la copia a la IA", "Vuelve a poner los datos"].map((t) => h("li", {}, t))), E.sel ? zona : h("div", { class: "inicio" }, h("div", {}, zona), h("section", { class: "card pad col", "aria-label": "Anonimizar un texto" }, h("div", {}, h("label", { for: "texto" }, h("h2", {}, "O pega un texto")), h("p", { class: "mu" }, "No se crea ningún archivo.")), campoTexto, h("div", { class: "fila", style: "justify-content:space-between" }, h("div", { class: "fila" }, h("label", { for: "paisTexto" }, "Texto de"), elegirPais("paisTexto")), va))), E.sel && [
    h("section", { class: "card", "aria-label": "Documentos encontrados" }, h("div", { class: "row" }, h("div", { class: "rompe" }, h("h2", {}, E.sel.titulo), h("p", { class: "mu", id: "cuantos", role: "status" })),
      hondo && h("label", { class: "op" }, h("input", { type: "checkbox", checked: E.ajustes.subcarpetas, onchange: con(async (e) => { E.ajustes = await api("guardar_ajustes", { cambios: { subcarpetas: e.target.checked } }); pintarArbol(); }) }), "Incluir subcarpetas")),
      E.sel.docs.length ? h("ul", { id: "arbol", class: "arbol" }) : h("p", { class: "pad mu" }, "Aquí no hay documentos compatibles.")),
    E.sel.docs.length > 0 && h("div", { class: "fila", style: "justify-content:flex-end" }, h("label", { for: "pais" }, "Documentos de"), elegirPais("pais"), btn("Buscar datos sensibles", con(analizar), "pri", { id: "buscarDatos" }))]];
};
PINTA.anonimizar.luego = async () => { if (E.sel?.docs.length) pintarArbol(); };

async function analizar() {
  await api("analizar", { rels: visibles().map((d) => d.rel).filter((r) => E.marcados.has(r)) });
  E.analizando = true; E.vistos = new Set(); ir("analizando");
}
PINTA.analizando = () => [cab("Buscando datos sensibles", "Puedes ir a otra sección. La búsqueda sigue.", limpiar()), h("section", { class: "card pad col" }, h("p", { role: "status", id: "vaPor" }, "Preparando…"), h("progress", { id: "barra", max: 1, value: 0, "aria-label": "Progreso" }), h("div", {}, btn("Cancelar", con(async () => { await api("descartar", { conservar: true }); E.analizando = false; ir("anonimizar"); }))))];
PINTA.analizando.luego = async () => {
  const turno = E.turno, barra = $("#barra"), txt = $("#vaPor");
  for (;;) {
    const t = await api("trabajo"); if (turno !== E.turno) return;
    barra.max = t.progreso.total || 1; barra.value = t.progreso.hechos; txt.textContent = `${t.progreso.hechos} de ${t.progreso.total} documentos`;
    if (t.progreso.estado === "inactivo") { E.analizando = false; return ir("anonimizar"); }
    if (t.progreso.estado === "listo") { E.analizando = false; E.trabajo = t; E.hechos = null; E.doc = (t.docs.find((d) => !d.error) || t.docs[0]).id; break; }
    await new Promise((r) => setTimeout(r, 350));
  }
  ir("revision");
};

/* ---------- visor ---------- */
class Visor {
  constructor(fuente, titulo) {
    this.fuente = fuente; this.busca = []; this.marcas = []; this.turno = 0;
    this.hoja = h("div", { class: "hoja", tabindex: "0", role: "region", "aria-label": titulo });
    this.nodo = h("section", { class: "card panel", "aria-label": titulo }, h("div", { class: "tit" }, h("h2", { class: "rompe" }, titulo), this.zoom = h("div", { class: "fila", style: "flex-wrap:nowrap;gap:6px", hidden: true }, h("button", { type: "button", class: "btn ico", "aria-label": "Alejar " + titulo, onclick: () => this.ampliar(-.25) }, "−"), h("button", { type: "button", class: "btn ico", "aria-label": "Acercar " + titulo, onclick: () => this.ampliar(.25) }, "+"), h("button", { type: "button", class: "btn", style: "padding:0 10px", "aria-label": "Ajustar al ancho " + titulo, onclick: () => { const w = this.hoja.clientWidth - 32; this.z = Math.max(.3, w / Math.max(w, 600)); this.ampliar(0); } }, "Ajustar"))), this.hoja);
    this.obs = new IntersectionObserver((xs) => xs.forEach((x) => { if (x.isIntersecting) this.cargar(x.target); }), { root: this.hoja, rootMargin: "600px" });
  }
  ampliar(d) { this.z = Math.min(3, Math.max(d ? .5 : .3, (this.z || 1) + d)); this.hoja.style.setProperty("--zoom", this.z); this.junto?.(this.z); }
  async abrir() {
    const t = ++this.turno, alto = this.hoja.scrollTop;
    if (!this.v) this.hoja.replaceChildren(h("p", { class: "mu" }, "Cargando…"));
    let v; try { v = await api("ver", { fuente: this.fuente }); } catch (e) { if (t === this.turno) { this.v = null; this.hoja.replaceChildren(h("p", { class: "nota err" }, e.message)); } return; }
    if (t !== this.turno) return;
    this.v = v; this.marcas = v.marcas; this.busca = []; this.pintar(); this.hoja.scrollTop = alto; return v;
  }
  pintar() {
    this.obs.disconnect(); this.lugares = new Map(); this.zoom.hidden = this.v.tipo !== "pdf"; this.zoom.style.display = this.zoom.hidden ? "none" : "";
    if (this.v.tipo === "pdf") {
      this.hoja.replaceChildren(...this.v.paginas.map((p, n) => { const e = h("div", { class: "pag", style: `aspect-ratio:${p.w}/${p.h}`, "data-n": n }); this.lugares.set(n, e); this.obs.observe(e); return e; }));
    } else {
      const pon = (e, c) => { this.lugares.set(c.id, e); e.texto = c.t; e.textContent = c.t; return e; };
      this.hoja.replaceChildren(...this.v.secciones.flatMap((s) => [s.titulo && h("h2", { style: "margin:0 0 10px" }, s.titulo), ...s.bloques.map((b) => b.k === "tabla" ? h("div", { class: "tabla", tabindex: "0", role: "region", "aria-label": "Tabla" }, h("table", {}, h("tbody", {}, b.filas.map((f) => h("tr", {}, f.map((c) => pon(h("td"), c))))))) : pon(h(b.k === "h" ? "h3" : "p"), b))]).filter(Boolean));
    }
    this.marcar();
  }
  async cargar(e) {
    if (e.img) return; e.img = true; const n = +e.dataset.n, t = this.turno;
    try { const src = await api("pagina", { fuente: this.fuente, n }); if (t === this.turno) e.prepend(h("img", { src, alt: "" })); await this.capa(e, n, t); } catch { e.img = false; }
  }
  /* Palabras transparentes sobre la imagen de la página, para poder seleccionarlas */
  async capa(e, n, t) {
    const ps = await api("palabras", { fuente: this.fuente, n }); if (t !== this.turno) return; const { w, h: a } = this.v.paginas[n];
    // El lector de pantalla no lee la imagen: se le da el texto de la página
    e.append(h("p", { class: "oculto leer" }, `Página ${n + 1} de ${this.v.paginas.length}. ` + (ps.map((p) => p[0]).join(" ") || "Sin texto.")));
    if (this.letras) e.append(h("div", { class: "capa", "aria-hidden": "true" }, ps.map(([p, x, y, an, al]) => h("span", { class: "pal", style: `left:${x}%;top:${y}%;width:${an}%;height:${al}%;font-size:${al * a / w * .8}cqw` }, p + " "))));
  }
  marcar() {
    const pdf = this.v.tipo === "pdf", por = new Map();
    if (this.tocados) for (const e of this.tocados) pdf ? e.querySelectorAll("i").forEach((x) => x.remove()) : (e.textContent = e.texto);
    [...this.marcas, ...this.busca].forEach((m) => { if (!por.has(m.en)) por.set(m.en, []); por.get(m.en).push(m); });
    this.tocados = [];
    for (const [k, ms] of por) {
      const e = this.lugares.get(k); if (!e) continue; this.tocados.push(e);
      if (pdf) { ms.forEach((m) => { m.nodos = m.rects.map(([x, y, w, a]) => h("i", { class: m.clase, style: `left:${x}%;top:${y}%;width:${w}%;height:${a}%` })); m.nodos.forEach((x) => { if (m.clase !== "busca") x._m = m; }); e.append(...m.nodos); }); continue; }
      const L = Array.from(e.texto), cortes = [...new Set([0, L.length, ...ms.flatMap((m) => [m.ini, m.fin])])].sort((a, b) => a - b); e.textContent = ""; ms.forEach((m) => { m.nodos = []; });
      for (let i = 0; i < cortes.length - 1; i++) {
        const t = L.slice(cortes[i], cortes[i + 1]).join(""), aqui = ms.filter((m) => m.ini <= cortes[i] && m.fin >= cortes[i + 1]);
        if (!aqui.length) { e.append(t); continue; }
        const n = h("mark", { class: aqui.at(-1).clase }, t); n._m = aqui.find((m) => m.clase !== "busca"); aqui.forEach((m) => m.nodos.push(n)); e.append(n);
      }
    }
  }
  async buscar(terminos, categorias) {
    const t = this.turno; if (!this.v) return [];
    const r = terminos.length || categorias.length ? await api("buscar", { fuente: this.fuente, terminos, categorias }) : [];
    if (t !== this.turno) return []; this.busca = r; this.marcar(); return r;
  }
  mostrar(m) {
    this.hoja.querySelectorAll(".activa").forEach((x) => x.classList.remove("activa")); if (!m?.nodos?.length) return;
    m.nodos.forEach((x) => x.classList.add("activa"));
    const a = m.nodos[0].getBoundingClientRect(), b = this.hoja.getBoundingClientRect(); this.hoja.scrollTop += a.top - b.top - b.height / 3; if (this.v.tipo === "pdf") this.hoja.scrollLeft += a.left - b.left - b.width / 3;
    m.nodos[0].closest(".tabla")?.scrollTo({ left: Math.max(0, m.nodos[0].offsetLeft - 60) });
  }
}
/* Buscador: palabras escritas y tipos de dato, varios a la vez */
class Buscador {
  constructor(visores, nombres) {
    this.vs = visores; this.nombres = nombres; this.cats = new Set(); this.palabras = []; this.pos = -1; this.todas = []; this.n = 0;
    const tecla = E.ini.mac ? "⌘F" : "Ctrl+F";
    this.campo = h("input", { class: "fld", id: "buscar", type: "search", autocomplete: "off", spellcheck: "false", placeholder: "Escribe y pulsa Intro para añadir otra palabra", style: "flex:1 1 220px;width:auto",
      oninput: () => { clearTimeout(this.t); this.t = setTimeout(() => this.lanzar(), 220); this.pintarFichas(); },
      onkeydown: (e) => { if (e.key === "Enter") { e.preventDefault(); this.intro(e.shiftKey); } if (e.key === "Escape") { this.limpiar(); if (this.plegable) { this.nodo.hidden = true; $("#abreBuscar")?.focus(); } } } });
    this.cuenta = h("p", { role: "status", class: "pq", style: "min-width:130px" }); this.fichas = h("div", { class: "fichas", role: "group", "aria-label": "Palabras que buscas" });
    this.resumen = h("summary", { class: "btn" }); this.casillas = E.ini.categorias.map((c) => h("input", { type: "checkbox", value: c.id, onchange: (e) => { e.target.checked ? this.cats.add(c.id) : this.cats.delete(c.id); this.pintarFichas(); this.lanzar(); } }));
    const todos = (si) => { this.cats = new Set(si ? E.ini.categorias.map((c) => c.id) : []); this.pintarFichas(); this.lanzar(); };
    this.menu = h("details", { class: "filtros", onkeydown: (e) => { if (e.key === "Escape" && this.menu.open) { e.stopPropagation(); this.menu.open = false; this.resumen.focus(); } }, onfocusout: (e) => { if (e.relatedTarget && !this.menu.contains(e.relatedTarget)) this.menu.open = false; } }, this.resumen,
      h("div", { class: "card", role: "group", "aria-label": "Tipos de dato" }, h("div", { class: "fila" }, btn("Seleccionar todos", () => todos(true)), btn("Quitar todos", () => todos(false))), h("div", { class: "lista" }, E.ini.categorias.map((c, i) => h("label", { class: "op" }, this.casillas[i], c.nombre)))));
    this.nodo = h("search", { class: "card buscador" + (nombres ? " doble" : "") }, h("div", { class: "fila" }, h("label", { for: "buscar", style: "font-weight:600" }, "Buscar ", h("span", { class: "mu pq" }, tecla)), this.campo, this.menu, this.cuenta,
      h("button", { type: "button", class: "btn ico", "aria-label": "Resultado anterior", onclick: () => this.mover(-1) }, ico("arriba")), h("button", { type: "button", class: "btn ico", "aria-label": "Resultado siguiente", onclick: () => this.mover(1) }, ico("abajo")), btn("Limpiar", () => this.limpiar())), this.fichas);
    this.pintarFichas();
  }
  pintarFichas() {
    const foco = document.activeElement?.dataset?.f;
    this.resumen.textContent = this.cats.size ? `Tipos de dato (${this.cats.size})` : "Tipos de dato"; this.casillas.forEach((x) => { x.checked = this.cats.has(x.value); });
    this.fichas.hidden = !this.palabras.length; this.fichas.style.display = this.fichas.hidden ? "none" : "";
    this.fichas.replaceChildren(...this.palabras.map((t) => h("button", { type: "button", class: "ficha", "aria-pressed": "true", "data-f": "p" + t, "aria-label": `Quitar la palabra ${t}`, onclick: () => { this.palabras = this.palabras.filter((x) => x !== t); this.pintarFichas(); this.lanzar(); } }, `«${t}»`)));
    if (foco) [...this.fichas.children].find((x) => x.dataset.f === foco)?.focus();
  }
  intro(atras) { const t = this.campo.value.trim(); if (t) { if (!this.palabras.includes(t)) this.palabras.push(t); this.campo.value = ""; this.pintarFichas(); this.lanzar(); } else this.mover(atras ? -1 : 1); }
  limpiar() { this.campo.value = ""; this.cats.clear(); this.palabras = []; this.pintarFichas(); this.lanzar(); }
  activo() { return this.palabras.length || this.cats.size || this.campo.value.trim(); }
  async lanzar() {
    const n = ++this.n, ts = [...this.palabras, this.campo.value.trim()].filter((x) => x.length > 0);
    try {
      const rs = []; for (const v of this.vs) rs.push(await v.buscar(ts, [...this.cats])); if (n !== this.n) return;
      this.todas = rs.flatMap((r, i) => r.map((m) => ({ m, v: this.vs[i] }))); this.pos = -1; this.partes = rs.map((r) => r.length);
      if (this.todas.length) this.mover(1); else this.texto();
    } catch (e) { alerta(e); }
  }
  texto() {
    this.cuenta.textContent = !this.activo() ? "" : this.nombres ? this.partes.map((x, i) => `${this.nombres[i]}: ${x}`).join(" · ") : this.todas.length ? `${this.pos + 1} de ${this.todas.length}` : "Sin resultados";
  }
  mover(d) { if (this.todas.length) { this.pos = (this.pos + d + this.todas.length) % this.todas.length; const { m, v } = this.todas[this.pos]; this.vs.forEach((x) => x.mostrar(x === v ? m : null)); } this.texto(); }
}
function verDocumento(fuente, nombre, volver = E.vista) { E.visor = { fuente, nombre, volver }; ir("visor"); }
PINTA.visor = () => {
  const abrir = btn("Abrir documento…", con(async () => { const r = await api("abrir_para_ver"); if (r) verDocumento(r.fuente, r.nombre, null); }), E.visor ? "" : "pri");
  if (!E.visor) { E.buscador = null; return [cab("Ver documentos", "Abre cualquier PDF, Word, Excel o texto y busca dentro. Los de una carpeta segura se ven sin crear copias."), h("div", { class: "fila" }, abrir, btn("Ir a carpetas seguras", () => ir("carpetas")))]; }
  const { fuente, nombre, volver } = E.visor, v = new Visor(fuente, nombre); v.nodo.style.height = "calc(100vh - 280px)"; E.buscador = new Buscador([v]); PINTA.visor.v = v;
  return [cab("Ver documento", null, volver && volver !== "visor" && btn("Volver", () => { E.visor = null; ir(volver); }), abrir), E.buscador.nodo, h("div", { id: "avisosVisor", class: "col" }), v.nodo];
};
PINTA.visor.luego = async () => { if (E.visor) { const v = await PINTA.visor.v.abrir(); if (v?.avisos.length) $("#avisosVisor")?.replaceChildren(...v.avisos.map((a) => h("p", { class: "nota" }, a))); } };

/* ---------- revisión ---------- */
const docActual = () => E.trabajo.docs.find((d) => d.id === E.doc);
const estadoDoc = (d) => d.error ? ["No se puede", "er"] : d.exportado ? ["Guardado", "ok"] : E.vistos.has(d.id) ? ["Visto", "ok"] : ["Sin ver", "wa"];
const cerradaDe = (d) => d && d.boveda && !d.exportado && !d.error ? E.bovedas.find((b) => b.id === d.boveda && !b.abierta) : null;
const sinVer = () => porGuardar().filter((d) => !E.vistos.has(d.id));
const porGuardar = () => E.trabajo.docs.filter((d) => !d.exportado && !d.error);
/* Franja entre los dos documentos, como en un comparador: una marca por cambio */
class Franja {
  constructor(o, r) {
    this.o = o; this.r = r; this.pos = -1; this.items = []; this.pausa = 0;
    this.nodo = h("div", { class: "franja", role: "group", "aria-label": "Cambios" });
    this.cuenta = h("span", { role: "status", class: "pq", style: "min-width:104px;text-align:center" }); this.n1 = h("span"); this.n2 = h("span");
    this.leyenda = h("div", { class: "leyenda pq" }, h("span", { class: "muestra dato" }), this.n1, h("span", { class: "muestra sugerido" }), this.n2, h("p", { class: "mu", style: "flex:1 1 200px;margin-left:12px" }, "Pulsa un dato para cambiarlo. Selecciona texto para ocultarlo."),
      btn(["Buscar ", h("span", { class: "mu pq" }, E.ini.mac ? "⌘F" : "Ctrl+F")], abrirBuscador, "", { id: "abreBuscar" }), h("div", { class: "fila", style: "flex-wrap:nowrap;gap:6px" }, h("button", { type: "button", class: "btn ico", "aria-label": "Cambio anterior", onclick: () => this.mover(-1) }, ico("arriba")), this.cuenta, h("button", { type: "button", class: "btn ico", "aria-label": "Cambio siguiente", onclick: () => this.mover(1) }, ico("abajo"))));
    new ResizeObserver(() => this.pintar()).observe(o.hoja);
  }
  alto(v, m) { return (m.nodos[0].getBoundingClientRect().top - v.hoja.getBoundingClientRect().top + v.hoja.scrollTop) / v.hoja.scrollHeight; }
  pareja(m, k) {
    const otros = this.r.marcas.filter((x) => x.en === m.en && x.nodos?.length); if (!otros.length) return null;
    if (this.o.v.tipo !== "pdf") return otros[k] || otros.at(-1);
    const d = (x) => Math.hypot(x.rects[0][0] - m.rects[0][0], 3 * (x.rects[0][1] - m.rects[0][1])); return otros.reduce((a, b) => (d(b) < d(a) ? b : a));
  }
  cargar() {
    const por = new Map();
    this.items = this.o.v && this.r.v ? this.o.marcas.filter((m) => m.nodos?.length).map((m) => { const k = por.get(m.en) || 0; por.set(m.en, k + 1); return { m, p: this.pareja(m, k) }; }) : [];
    const n = this.items.filter((x) => x.m.clase === "dato").length, s = this.items.length - n;
    this.n1.textContent = `Se oculta (${n})`; this.n2.textContent = `Sugerido, sin ocultar (${s})`; if (this.pos >= this.items.length) this.pos = -1; this.texto(); this.pintar();
  }
  pintar() {
    if (!this.nodo.isConnected) return;
    const total = this.nodo.clientHeight || 1; let previo = null; const sal = [];
    this.items.forEach((x, i) => {
      if (!x.m.nodos[0]?.isConnected) return; const y = this.alto(this.o, x.m) * total;
      if (previo && y - previo.y < 7 && previo.c === x.m.clase) return;
      previo = { y: previo && y - previo.y < 7 ? previo.y + 7 : y, c: x.m.clase };
      sal.push(h("button", { type: "button", tabindex: "-1", class: x.m.clase, style: `top:${Math.min(previo.y, total - 7)}px`, title: x.m.clase === "dato" ? "Se oculta" : "Sugerido, sin ocultar", "aria-label": `Ir al cambio ${i + 1}`, onclick: () => this.ir(i) }));
    });
    this.nodo.replaceChildren(...sal);
  }
  texto() { this.cuenta.textContent = this.items.length ? (this.pos < 0 ? plural(this.items.length, "cambio", "cambios") : `${this.pos + 1} de ${this.items.length}`) : "Sin cambios"; }
  mover(d) { if (this.items.length) this.ir(this.pos < 0 ? (d > 0 ? 0 : this.items.length - 1) : (this.pos + d + this.items.length) % this.items.length); }
  ir(i) {
    this.pos = i; this.pausa = Date.now() + 400; const { m, p } = this.items[i]; this.texto();
    for (const [v, x] of [[this.o, m], [this.r, p]]) {
      v.hoja.querySelectorAll(".aqui").forEach((e) => e.classList.remove("aqui")); if (!x?.nodos?.length) continue;
      x.nodos.forEach((e) => e.classList.add("aqui"));
      const a = x.nodos[0].getBoundingClientRect(), b = v.hoja.getBoundingClientRect(); v.hoja.scrollTop += a.top - b.top - b.height / 3; if (v.v.tipo === "pdf") v.hoja.scrollLeft += a.left - b.left - b.width / 3;
      x.nodos[0].closest(".tabla")?.scrollTo({ left: Math.max(0, x.nodos[0].offsetLeft - 60) });
    }
  }
}
const marcaEn = (e) => document.elementsFromPoint(e.clientX, e.clientY).find((x) => x._m)?._m;
/* Texto elegido con el ratón, ampliado a palabras completas */
function elegido(v) {
  const s = getSelection(); if (!s.rangeCount || s.isCollapsed) return "";
  const g = s.getRangeAt(0), letra = /[\p{L}\p{N}]/u; if (!v.hoja.contains(g.commonAncestorContainer)) return "";
  let t;
  if (v.v?.tipo === "pdf") {
    t = [...v.hoja.querySelectorAll(".pal")].filter((x) => g.intersectsNode(x) && !(x.contains(g.startContainer) && g.startOffset >= x.textContent.trimEnd().length) && !(x.contains(g.endContainer) && g.endOffset === 0)).map((x) => x.textContent.trim()).join(" ");
  } else {
    t = s.toString(); const a = g.startContainer, b = g.endContainer;
    if (a.nodeType === 3 && letra.test(t[0] || "")) for (let i = g.startOffset - 1; i >= 0 && letra.test(a.data[i]); i--) t = a.data[i] + t;
    if (b.nodeType === 3 && g.endOffset > 0 && letra.test(t.at(-1) || "")) for (let i = g.endOffset; i < b.length && letra.test(b.data[i]); i++) t += b.data[i];
  }
  return t.replace(/\s+/g, " ").replace(/^[^\p{L}\p{N}+]+|[^\p{L}\p{N}]+$/gu, "");
}
const abrirBuscador = () => { const b = E.buscador; if (!b?.nodo.isConnected || $("dialog")) return; b.nodo.hidden = false; b.campo.focus(); b.campo.select(); };
const varios = () => E.trabajo.docs.filter((d) => !d.error).length > 1, enTodos = () => varios() ? "Ocultar en todos los documentos" : "Ocultar siempre";
async function anotar(orden, datos) {
  const r = await api(orden, datos); E.ini.mi_lista = r.mi_lista; await cambiado();
  avisar(datos.solo ? "Oculto solo en este documento" : datos.activo === false ? "Visible en todos los sitios donde aparece" : (varios() ? "Oculto en todos los documentos" : "Oculto en todo el documento") + (r.recordado ? ". Guardado en «Mi lista» para los próximos." : ""));
}
const quitarGlobo = () => $("#globo")?.remove();
function editable(v, d) {
  v.hoja.addEventListener("mousemove", (e) => { if (!e.buttons) v.hoja.style.cursor = marcaEn(e) ? "pointer" : ""; });
  v.hoja.addEventListener("scroll", quitarGlobo);
  v.hoja.addEventListener("click", con(async (e) => {
    if (elegido(v)) return; const m = marcaEn(e); if (!m?.clave) return;
    await anotar("cambiar_dato", { clave: m.clave, activo: m.clase !== "dato" });
  }));
  v.hoja.addEventListener("pointerup", () => setTimeout(() => {
    quitarGlobo(); const t = elegido(v); if (t.length < 2) return;
    const r = getSelection().getRangeAt(0).getBoundingClientRect(), b = v.hoja.getBoundingClientRect();
    const g = h("div", { id: "globo", class: "card" }, h("p", { class: "pq rompe" }, `«${t.length > 40 ? t.slice(0, 38) + "…" : t}»`),
      [false, true].map((solo) => h("button", { type: "button", class: solo ? "btn" : "btn pri", onpointerdown: (e) => e.preventDefault(), onclick: con(async () => { quitarGlobo(); getSelection().removeAllRanges(); await anotar("anadir_dato", { doc: d.id, texto: t, solo }); }) }, solo ? "Solo en este documento" : enTodos())));
    document.body.append(g); const y = r.bottom + 8 + g.offsetHeight > innerHeight ? r.top - g.offsetHeight - 8 : r.bottom + 8;
    g.style.top = Math.max(8, y) + "px"; g.style.left = Math.max(8, Math.min(Math.max(r.left, b.left), innerWidth - g.offsetWidth - 8)) + "px";
  }));
}
document.addEventListener("selectionchange", () => { if (getSelection().isCollapsed) quitarGlobo(); });
function irDoc(id) { E.doc = id; const ds = E.trabajo.docs, d = docActual(); decir(`Documento ${ds.indexOf(d) + 1} de ${ds.length}: ${d.rel}`); return ir("revision", false); }
PINTA.revision = () => {
  quitarGlobo();
  const d = docActual(), i = E.trabajo.docs.indexOf(d), ds = E.trabajo.docs, mover = (n) => { irDoc(ds[(i + n + ds.length) % ds.length].id); };
  const cerrada = cerradaDe(d); if (!d.error && !cerrada) E.vistos.add(d.id);
  const R = (PINTA.revision.R = { o: new Visor({ tipo: "trabajo", doc: d.id, lado: "original" }, "Original"), r: new Visor({ tipo: "trabajo", doc: d.id, lado: "resultado" }, "Resultado") });
  R.f = new Franja(R.o, R.r); R.o.letras = !d.exportado; if (!d.exportado) editable(R.o, d);
  R.r.hoja.addEventListener("click", (e) => { const m = marcaEn(e), n = m ? R.f.items.findIndex((x) => x.p === m) : -1; if (n >= 0) R.f.ir(n); });
  if (d.exportado) R.o.hoja.addEventListener("click", (e) => { const m = marcaEn(e), n = m ? R.f.items.findIndex((x) => x.m === m) : -1; if (n >= 0) R.f.ir(n); });
  const previo = E.buscador?.nombres ? E.buscador : null; E.buscador = new Buscador([R.o, R.r], ["Original", "Resultado"]);
  if (previo) { E.buscador.cats = previo.cats; E.buscador.palabras = previo.palabras; E.buscador.campo.value = previo.campo.value; E.buscador.pintarFichas(); }
  E.buscador.plegable = true; E.buscador.nodo.hidden = !E.buscador.activo();
  let quieto = 0; const junta = (a, b) => a.hoja.addEventListener("scroll", () => { if (Date.now() < R.f.pausa) return; if (quieto === a) { quieto = 0; return; } const y = (a.hoja.scrollHeight - a.hoja.clientHeight) || 1, z = a.hoja.scrollTop / y * (b.hoja.scrollHeight - b.hoja.clientHeight); if (Math.abs(b.hoja.scrollTop - z) > 2 || Math.abs(b.hoja.scrollLeft - a.hoja.scrollLeft) > 2) { quieto = b; b.hoja.scrollTop = z; b.hoja.scrollLeft = a.hoja.scrollLeft; } }); junta(R.o, R.r); junta(R.r, R.o);
  for (const [a, c] of [[R.o, R.r], [R.r, R.o]]) a.junto = (z) => { c.z = z; c.hoja.style.setProperty("--zoom", z); R.f.pintar(); };
  const elegir = h("select", { class: "fld", "aria-label": "Documento", style: "max-width:100%", id: "elegirDoc", onchange: (e) => irDoc(e.target.value) }, ds.map((x) => h("option", { value: x.id }, `${estadoDoc(x)[0]} · ${x.rel}`))); elegir.value = d.id;
  const n = porGuardar().length, quedan = sinVer(), destino = E.destino || E.ajustes.ultimo_destino;
  const avisos = [...d.avisos, d.imagenes > 0 && !d.quitar_imagenes && "Las imágenes se quedan en la copia y no se analizan. Pueden tener firmas, caras o códigos QR."].filter(Boolean);
  const guardar = btn(n > 1 ? `Guardar los ${n} documentos` : "Guardar documento", con(exportar), quedan.length ? "" : "pri", { id: "guardar", disabled: !n || !!cerrada });
  return [cab(d.texto ? "Revisa y copia" : "Revisa y guarda", d.texto ? "Texto pegado" : d.rel, ds.length > 1 && [h("p", { class: "mu" }, `Documento ${i + 1} de ${ds.length}`), btn("Anterior", () => mover(-1)), btn("Siguiente", () => mover(1)), elegir], limpiar()),
    d.error ? h("p", { class: "nota err" }, d.error) : cerrada ? h("section", { class: "card pad col vacio", id: "cerrada", "aria-label": "Carpeta cerrada" }, ico("candado", 38), h("h2", {}, `«${cerrada.nombre}» se ha cerrado`), h("p", { class: "mu" }, "Tu revisión sigue aquí. Ábrela para continuar y guardar."), h("div", {}, btn("Abrir…", con(async () => { if (await pedirClave(cerrada, true)) await ir("revision"); }), "pri"))) : [
      avisos.length === 1 ? h("p", { class: "nota" }, avisos[0]) : avisos.length > 1 && h("details", { class: "nota plegada" }, h("summary", {}, `${avisos.length} avisos sobre este documento`), h("ul", {}, avisos.map((a) => h("li", {}, a)))),
      h("section", { class: "card pad", style: "padding:8px 16px", "aria-label": "Colores y cambios" }, R.f.leyenda), E.buscador.nodo,
      h("div", { class: "revision" }, R.o.nodo, R.f.nodo, R.r.nodo, h("section", { class: "card panel lateral", "aria-label": "Datos detectados", id: "datos" }))],
    h("section", { class: "nota fila guardar", "aria-label": "Guardar" }, h("div", { style: "flex:1 1 300px;min-width:0" }, h("p", { style: "font-weight:600" }, quedan.length ? `Revisa todos: ${quedan.length === 1 ? "falta 1" : `faltan ${quedan.length}`} por ver. Puede haberse saltado algo.` : "Revisa bien: la herramienta puede haberse saltado algo."),
      h("p", { class: "pq rompe" }, d.texto ? "Copia el resultado y pégalo donde quieras. No se guarda ningún archivo." : destino ? "Se guarda en: " + destino : "Al guardar, elegirás la carpeta.")),
      h("div", { class: "fila" }, destino && !d.texto && btn("Cambiar carpeta…", con(async () => { if (await elegirCarpetaCopias()) ir("revision", false); })), !d.error && !cerrada && btn("Copiar resultado", con(async () => { await copiar(await api("texto_para_ia", { doc: d.id })); await traer(); }), d.texto ? "pri" : "", { id: "copiarResultado" }), !d.texto && guardar, quedan.length > 0 && btn("Siguiente documento", () => irDoc(quedan[0].id), "pri")))];
};
PINTA.revision.luego = async () => { const d = docActual(); if (d.error || cerradaDe(d)) return; const R = PINTA.revision.R, b = E.buscador; await Promise.all([pintarDatos(), R.o.abrir().then(() => R.r.abrir())]); R.f.cargar(); if (b.activo() && b === E.buscador) b.lanzar(); };
async function traer() { E.trabajo = await api("trabajo"); }
async function cambiado() {
  await traer(); const R = PINTA.revision.R; await pintarDatos(); R.f.pausa = Date.now() + 3000; await R.o.abrir(); await R.r.abrir(); R.f.pausa = Date.now() + 200; R.f.cargar(); if (E.buscador.activo()) E.buscador.lanzar();
}
async function elegirCarpetaCopias() { const x = await api("elegir_destino"); if (x) E.destino = x; return x; }
async function pintarDatos() {
  const d = docActual(), xs = await api("datos_doc", { doc: d.id }), s = $("#datos"); if (!s) return;
  const foco = document.activeElement?.dataset?.d, alto = $(".datos", s)?.scrollTop || 0, fijo = !!d.exportado;
  const lista = h("div", { class: "datos" }, xs.map((x) => h("label", { class: "op" }, h("input", { type: "checkbox", "data-d": x.clave, checked: x.activo, disabled: fijo, onchange: con(async (e) => { await anotar("cambiar_dato", { clave: x.clave, activo: e.target.checked }); }) }),
    h("span", { class: "rompe" }, h("span", { style: "display:block;font-weight:500" }, x.texto), h("span", { class: "mu pq" }, x.categoria + (x.dudoso ? ". Compruébalo" : "") + (x.otros > 0 ? `. También en ${plural(x.otros, "documento", "documentos")} más` : ""))))));
  const otro = h("form", { class: "pad col", style: "border-top:1px solid var(--ln);gap:8px;padding:14px 18px", onsubmit: con(async (e) => { e.preventDefault(); const c = $("#otro"); await anotar("anadir_dato", { doc: d.id, texto: c.value, solo: e.submitter?.value === "solo" }); $("#otro")?.focus(); }) },
    h("label", { for: "otro", style: "font-weight:600" }, "Ocultar otro texto"), h("input", { id: "otro", class: "fld", required: true, autocomplete: "off", spellcheck: "false" }), h("div", { class: "dos" }, h("button", { class: "btn", "aria-label": enTodos() }, varios() ? "En todos" : "Siempre"), h("button", { class: "btn", value: "solo", "aria-label": "Solo en este documento" }, "Solo en este")),
    d.imagenes > 0 && h("label", { class: "op", style: "padding:0;border:0" }, h("input", { type: "checkbox", checked: d.quitar_imagenes, onchange: con(async (e) => { await api("marcar", { doc: d.id, campo: "quitar_imagenes", valor: e.target.checked }); await traer(); ir("revision", false); }) }), `Quitar imágenes (${d.imagenes})`));
  s.replaceChildren(h("div", { style: "padding:14px 18px" }, h("h2", {}, "Datos detectados"), h("p", { class: "mu pq", role: "status" }, `Se ocultan ${xs.filter((x) => x.activo).length} de ${xs.length}`)), lista, fijo ? "" : otro);
  lista.scrollTop = alto; if (foco) [...s.querySelectorAll("[data-d]")].find((x) => x.dataset.d === foco)?.focus();
}
async function exportar() {
  const faltan = sinVer(); if (faltan.length && !await dialogo("¿Guardar sin ver todos?", [h("p", {}, "No has abierto estos documentos. Puede quedar algún dato sin ocultar."), h("ul", {}, faltan.slice(0, 6).map((d) => h("li", { class: "rompe" }, d.rel)), faltan.length > 6 && h("li", {}, `Y ${faltan.length - 6} más`))], { aceptar: "Guardar de todos modos", cancelar: "Seguir revisando" })) return;
  const destino = E.destino || E.ajustes.ultimo_destino || await elegirCarpetaCopias(); if (!destino) return;
  const b = $("#guardar"); if (b) { b.disabled = true; b.textContent = "Guardando…"; }
  let r; try { r = await api("exportar", { destino }); } catch (e) { E.destino = ""; E.ajustes.ultimo_destino = ""; await ir("revision", false); throw e; }
  E.hechos = r; E.destino = destino; if (E.ajustes.recordar_destino) E.ajustes.ultimo_destino = destino; await traer(); await refrescar(); ir("hecho");
}
PINTA.hecho = () => {
  const r = E.hechos;
  return [cab(r.hechos.length ? plural(r.hechos.length, "copia guardada", "copias guardadas") : "No se ha guardado ninguna copia", r.hechos.length ? "En " + r.destino : null, limpiar()),
    r.cerradas.length > 0 && h("p", { class: "nota ok", role: "status" }, `${r.cerradas.length === 1 ? "Carpeta segura cerrada" : "Carpetas seguras cerradas"}: ${r.cerradas.join(", ")}`),
    r.fallos.map((f) => h("p", { class: "nota err" }, `${f.nombre}: ${f.error}`)),
    r.hechos.length > 0 && h("section", { class: "card", "aria-label": "Copias" }, r.hechos.map((x) => h("div", { class: "row" }, h("div", { class: "rompe", style: "flex:1 1 260px" }, h("p", { style: "font-weight:600" }, x.rel), h("p", { class: "mu pq" }, "No quedan los datos que marcaste")), h("div", { class: "fila" }, h("span", { class: "chapa ok" }, "Comprobado"), btn("Ver", () => verDocumento({ tipo: "trabajo", doc: x.doc, lado: "resultado" }, x.rel, "hecho"), "", { "aria-label": "Ver " + x.rel }), btn("Copiar resultado", con(async () => copiar(await api("texto_para_ia", { doc: x.doc }))), "", { "aria-label": "Copiar resultado de " + x.rel }), btn("Mostrar en la carpeta", con(() => api("mostrar", { ruta: x.ruta })), "", { "aria-label": "Mostrar en la carpeta " + x.rel }))))),
    h("div", { class: "fila" }, r.quedan && btn("Seguir revisando", () => { E.hechos = null; const d = E.trabajo.docs.find((x) => !x.exportado && !x.error); if (d) E.doc = d.id; ir("revision"); }, "pri"), btn(r.quedan ? "Terminar" : "Anonimizar otros", con(empezarDeNuevo))),
    r.hechos.length > 0 && h("section", { class: "card pad col", "aria-label": "Después de usar la IA" }, h("h2", {}, "¿La IA te ha respondido con etiquetas como [PERSONA_1]?"), h("p", { class: "mu" }, "Pega aquí su respuesta y la app vuelve a poner los nombres y datos reales."), h("div", {}, btn("Volver a poner los datos", () => ir("recuperar"))))];
};

/* ---------- carpetas seguras ---------- */
const SUFIJO = " - preservatIAzado";
/* El nombre de la carpeta de copias sigue al de la segura hasta que la persona escribe el suyo */
function campoCopias(nombre = "") {
  const c = campo("copias", "Carpeta para las copias anónimas", { maxlength: 120, value: nombre && nombre + SUFIJO, placeholder: "Sin carpeta de copias" }, "Se crea al lado, sin cifrar. Es la que puedes dar a la IA. Si la dejas vacía, la eliges más tarde."), i = $("input", c); let suyo = false;
  i.addEventListener("input", () => { suyo = true; }); return { nodo: c, sigue: (n) => { if (!suyo) i.value = n.trim() ? n.trim() + SUFIJO : ""; } };
}
async function crearCopias(id) {
  const q = await api("boveda_propuesta_copias", { id }); let donde = q.donde; const p = h("p", { class: "mu rompe" }, donde);
  return dialogo("Crear la carpeta de copias", [h("p", { class: "mu" }, "Es una carpeta normal, sin cifrar. Solo guarda copias anónimas."), campo("nombre", "Nombre", { required: true, maxlength: 120, value: q.nombre }),
    h("div", { class: "col", style: "gap:6px" }, h("p", { style: "font-weight:600" }, "Dónde crearla"), p, h("div", {}, btn("Cambiar…", con(async () => { const x = await api("donde", { titulo: "Dónde crear la carpeta de copias" }); if (x) { donde = x; p.textContent = x; } }))))],
    { aceptar: "Crear", hacer: async (fd) => { await api("boveda_crear_copias", { id, donde, nombre: fd.get("nombre") }); return true; } });
}
async function crearBoveda() {
  const copias = campoCopias(); let donde = ""; const p = h("p", { class: "mu rompe" }, "Sin elegir");
  const r = await dialogo("Crear carpeta segura", [campo("nombre", "Nombre", { required: true, maxlength: 80, oninput: (e) => copias.sigue(e.target.value) }), h("div", { class: "col", style: "gap:6px" }, h("p", { style: "font-weight:600" }, "Dónde guardarla"), p, h("div", {}, btn("Elegir…", con(async () => { const x = await api("donde", { titulo: "Dónde guardar la carpeta segura" }); if (x) { donde = x; p.textContent = x; } })))), copias.nodo, claveNueva()],
    { aceptar: "Crear", hacer: async (fd) => { const clave = leerClave(fd); if (!donde) throw new Error("Elige dónde guardarla."); return { ...await api("boveda_crear", { donde, nombre: fd.get("nombre"), clave, copias: fd.get("copias") }), nombre: fd.get("nombre") }; } });
  if (!r) return; await mostrarRecuperacion(r.recuperacion, r.nombre); await refrescar(); explorar(r.id); if (r.aviso) alerta(new Error(r.aviso));
}
async function convertir() {
  const origen = await api("donde", { titulo: "Carpeta que quieres convertir" }); if (!origen) return; const copias = campoCopias(origen.split(/[\\/]/).filter(Boolean).pop()); let falla = null;
  const r = await dialogo("Convertir en carpeta segura", [h("p", { class: "rompe" }, origen), h("p", { class: "mu" }, "Se crea una copia cifrada al lado. La original no se toca hasta que tú lo decidas."), copias.nodo, claveNueva()], { aceptar: "Convertir", hacer: async (fd) => ({ ...await api("convertir", { origen, clave: leerClave(fd) }), copias: fd.get("copias").trim() }) });
  if (!r) return;
  if (r.copias) try { const q = await api("boveda_propuesta_copias", { id: r.id }); await api("boveda_crear_copias", { id: r.id, donde: q.donde, nombre: r.copias }); } catch (e) { falla = e; }
  await refrescar(); await mostrarRecuperacion(r.recuperacion, E.bovedas.find((b) => b.id === r.id)?.nombre || "");
  const barra = h("progress", { max: 1, value: 0, "aria-label": "Progreso" }), txt = h("p", { role: "status" }, "Cifrando…"); $("#principal").replaceChildren(cab("Convirtiendo la carpeta", origen), h("section", { class: "card pad col" }, txt, barra)); E.turno++;
  let c; for (;;) { c = await api("conversion", { id: r.id }); barra.max = c.total || 1; barra.value = c.hechos; txt.textContent = `${c.hechos} de ${c.total} archivos cifrados y comprobados`; if (c.estado !== "en curso") break; await new Promise((x) => setTimeout(x, 300)); }
  if (c.estado === "error") { await ir("carpetas"); throw new Error(`La conversión no ha terminado: ${c.error} Tu carpeta original sigue intacta.`); }
  const borrar = await dialogo("Copia cifrada lista", [h("p", {}, `Se han cifrado y comprobado ${plural(c.total, "archivo", "archivos")}. La carpeta original sigue sin cifrar:`), h("p", { class: "codigo", style: "font-family:inherit" }, c.origen),
    h("p", { class: "nota err" }, "Si la borras, no irá a la papelera y no se puede deshacer."), c.nube && h("p", { class: "nota" }, "Está en la nube. Borra también las copias sin cifrar de su papelera y de su historial de versiones, desde la web."), h("label", { class: "op" }, h("input", { type: "checkbox", required: true }), "Quiero borrar la carpeta original")], { aceptar: "Borrar original", cancelar: "Conservar original", peligro: true, hacer: () => api("borrar_original", { id: r.id }) });
  avisar(borrar ? "Carpeta original borrada" : "Carpeta original conservada"); explorar(r.id); if (falla) alerta(new Error("La carpeta segura está lista, pero falta la de copias. " + falla.message));
}
async function recuperarBoveda(b) {
  if (await dialogo(`Recuperar «${b.nombre}»`, [campo("rec", "Clave de recuperación", { required: true }), claveNueva()], { aceptar: "Cambiar contraseña", hacer: async (fd) => { await api("boveda_recuperar", { id: b.id, recuperacion: fd.get("rec"), nueva: leerClave(fd) }); return true; } })) { await refrescar(true); avisar("Contraseña cambiada"); }
}
async function cambiarClave(b) {
  if (await dialogo(`Cambiar contraseña de «${b.nombre}»`, [campo("actual", "Contraseña actual", { type: "password", required: true, autocomplete: "current-password" }), claveNueva()], { aceptar: "Cambiar", hacer: async (fd) => { await api("boveda_cambiar_clave", { id: b.id, actual: fd.get("actual"), nueva: leerClave(fd) }); return true; } })) { await refrescar(true); avisar("Contraseña cambiada"); }
}
async function comoUnidad(b) {
  if (await api("como_unidad", { id: b.id })) { await refrescar(true); return avisar("Abriendo Cryptomator. Escribe allí la contraseña."); }
  if (await dialogo("Necesitas Cryptomator", [h("p", {}, "Es gratis y de código abierto. Muestra la carpeta como una unidad más del equipo."), h("p", { class: "mu" }, "Se abrirá su web oficial en tu navegador. Instálalo y vuelve a pulsar este botón.")], { aceptar: "Abrir la web oficial" })) await api("web_cryptomator");
}
const enElMovil = () => dialogo("Abrir en el móvil", [h("p", {}, "Tus carpetas seguras se pueden abrir con Cryptomator, una app de otra empresa para Android y iPhone."),
  h("div", { class: "qr" }, h("img", { src: "qr-cryptomator.svg", width: 176, height: 176, alt: "Código QR de la web oficial de Cryptomator" }), h("p", { class: "pq rompe" }, "Apunta con la cámara. Abre ", h("strong", {}, "cryptomator.org/downloads"))),
  h("ol", { class: "pasos-movil" }, ["Guarda la carpeta segura en OneDrive u otra nube y espera a que se sincronice.", "En el móvil, instala Cryptomator y elige añadir una carpeta que ya existe.", "Busca tu carpeta en la nube y escribe su misma contraseña.", "Abre el documento y compártelo desde allí."].map((t) => h("li", {}, t))),
  h("p", { class: "nota" }, "El código solo lleva a esa web. No contiene tu contraseña ni tus documentos. Lo que compartas saldrá sin cifrar."), h("p", { class: "mu pq" }, "Algunas funciones pueden ser de pago. Compruébalo en la tienda.")], { aceptar: "Entendido", cancelar: null, libre: true });
/* ---------- mis archivos: un explorador para las carpetas seguras y las normales ---------- */
const abrirSegura = async (b) => { if (b.abierta || E.vista !== "explorar" || E.explorar?.id !== b.id) await explorar(b.id); if (!b.abierta && b.existe && await pedirClave(b)) await ir("explorar"); };
const opciones = (b) => [b.existe && ["Cambiar contraseña…", con(() => cambiarClave(b))], b.existe && !b.abierta && ["He olvidado la contraseña…", con(() => recuperarBoveda(b))], ["Carpeta de copias…", () => copiasDe(b)], b.existe && ["Abrir como un disco…", con(() => comoUnidad(b))], null,
  ["Quitar de la lista…", con(async () => { if (await dialogo("¿Quitar de la lista?", h("p", {}, "La carpeta y sus archivos no se borran. Podrás volver a añadirla."), { aceptar: "Quitar" })) { await api("boveda_quitar", { id: b.id }); await refrescar(true); } })]];
const chapaDe = (b) => h("span", { class: "chapa " + (!b.existe ? "er" : b.abierta ? "wa" : "ok") }, !b.existe ? "No se encuentra" : b.abierta ? "Abierta" : "Cerrada");
/* Siempre los mismos botones y en el mismo orden: entrar o cerrar, y opciones */
const botonesDe = (b, aqui) => [chapaDe(b), b.existe && (b.abierta ? [!aqui && btn("Entrar", () => explorar(b.id), "pri", { "aria-label": "Entrar en " + b.nombre }), btn("Cerrar ahora", con(() => cerrarBoveda(b)), "", { "aria-label": "Cerrar ahora " + b.nombre })] : btn("Abrir…", con(() => abrirSegura(b)), "pri", { "aria-label": `Abrir ${b.nombre}…` })), desplegable("Opciones", () => opciones(b), { "aria-label": "Opciones de " + b.nombre })];
const crearLasCopias = (id) => con(async () => { if (await crearCopias(id)) { await refrescar(); await ir(E.vista, false); avisar("Carpeta de copias creada"); } });
const usarOtrasCopias = (id) => con(async () => { if (await api("boveda_copias", { id })) { await refrescar(); await ir(E.vista, false); avisar("Carpeta de copias guardada"); } });
function copiasDe(b) {
  const y = (f) => () => { $("dialog[open]").close("no"); f(); };
  dialogo("Carpeta de copias anónimas", [h("p", {}, `Aquí van las copias de «${b.nombre}» que puedes dar a la IA. Es una carpeta normal, sin cifrar.`), b.copias && h("p", { class: "codigo", style: "font-family:inherit" }, (b.copias_existe ? "" : "No se encuentra: ") + b.copias),
    h("div", { class: "fila" }, b.copias_existe && btn("Ir a la carpeta", y(() => irA({ tipo: "disco", ruta: b.copias })), "pri"), btn(b.copias ? "Crear otra…" : "Crear carpeta…", y(crearLasCopias(b.id)), b.copias ? "" : "pri"), btn("Usar una que ya existe…", y(usarOtrasCopias(b.id))),
      b.copias && btn("Dejar de usarla", y(con(async () => { await api("boveda_copias", { id: b.id, quitar: true }); await refrescar(); await ir(E.vista, false); avisar("La carpeta sigue en su sitio, pero ya no se usa para las copias"); }))))], { aceptar: null, cancelar: "Cerrar" });
}

/* Menús que se despliegan desde un botón o con el botón derecho. Una opción: [texto, acción, clase, desactivada]; null = línea */
let menuDe = null;
function cerrarMenu(foco = false) { const m = $("#menu"); if (!m) return; m.remove(); menuDe?.setAttribute("aria-expanded", "false"); if (foco) menuDe?.focus(); menuDe = null; }
function abrirMenu(items, x, y, origen) {
  cerrarMenu(); menuDe = origen;
  const m = h("div", { id: "menu", class: "card", role: "group", "aria-label": "Acciones" }, items.filter((i) => i !== false).map((i) => i ? h("button", { type: "button", class: "nav " + (i[2] || ""), disabled: !!i[3], onclick: () => { cerrarMenu(true); i[1](); } }, i[0]) : h("hr")));
  document.body.append(m);
  m.style.left = Math.max(8, Math.min(x, document.documentElement.clientWidth - m.offsetWidth - 8)) + "px"; m.style.top = Math.max(8, Math.min(y, innerHeight - m.offsetHeight - 8)) + "px"; m.querySelector("button:not(:disabled)")?.focus();
}
function desplegable(t, items, p = {}) {
  const b = btn(t, () => { if (b.getAttribute("aria-expanded") === "true") return cerrarMenu(true); const r = b.getBoundingClientRect(); abrirMenu(items(), r.left, r.bottom + 4, b); b.setAttribute("aria-expanded", "true"); }, "desplegable", { "aria-expanded": "false", ...p });
  return b;
}
document.addEventListener("pointerdown", (e) => { if (!e.target.closest?.("#menu") && !menuDe?.contains(e.target)) cerrarMenu(); });
document.addEventListener("scroll", (e) => { if (e.target.id !== "menu") cerrarMenu(); }, true);
document.addEventListener("keydown", (e) => {
  const m = $("#menu"); if (!m) return;
  if (e.key === "Escape" || e.key === "Tab") cerrarMenu(true);
  else if (["ArrowDown", "ArrowUp", "Home", "End"].includes(e.key)) { const xs = [...m.querySelectorAll("button:not(:disabled)")], i = xs.indexOf(document.activeElement); xs[e.key === "Home" ? 0 : e.key === "End" ? xs.length - 1 : (i + (e.key === "ArrowDown" ? 1 : -1) + xs.length) % xs.length]?.focus(); }
  else return;
  e.preventDefault(); e.stopImmediatePropagation();
});

/* Un sitio: {tipo:"inicio"}, {tipo:"boveda", id, ruta} o {tipo:"disco", ruta} */
const mismo = (a, b) => a && b && a.tipo === b.tipo && a.id === b.id && a.ruta === b.ruta;
let HIS = { xs: [], i: -1 };
function apuntar(s) { if (mismo(HIS.xs[HIS.i], s)) return; HIS.xs.length = HIS.i + 1; HIS.xs.push(s); HIS.i++; }
function irA(s, foco = null, nuevo = true) {
  if (nuevo) apuntar(s);
  if (s.tipo === "inicio") { E.explorar = null; return ir("carpetas"); }
  const a = E.explorar || { orden: "nombre", sentido: 1, abiertas: new Set() };
  E.explorar = { orden: a.orden, sentido: a.sentido, abiertas: a.abiertas, nota: a.nota && a.id === s.id, id: undefined, ...s, foco, sel: new Set(), ancla: null };
  return ir("explorar");
}
const explorar = (id, ruta = "", foco = null) => irA({ tipo: "boveda", id, ruta }, foco);
const porHistoria = (d) => { if (HIS.xs[HIS.i + d]) irA(HIS.xs[HIS.i += d], null, false); };
const sitioDe = (X) => X.tipo === "boveda" ? { tipo: "boveda", id: X.id, ruta: X.ruta } : { tipo: "disco", ruta: X.ruta };
const peso = (n) => n < 1024 ? n + " B" : n < 1048576 ? Math.round(n / 1024) + " KB" : (n / 1048576).toFixed(1).replace(".", ",") + " MB";
const tipoDe = (x) => x.tipo === "segura" ? "Carpeta segura" : x.tipo === "carpeta" ? "Carpeta" : ({ pdf: "PDF", docx: "Word", xlsx: "Excel", txt: "Texto", md: "Texto", csv: "Tabla CSV" })[x.nombre.split(".").pop().toLowerCase()] || (x.nombre.includes(".") ? x.nombre.split(".").pop().toUpperCase() : "Archivo");
const cuando = (s) => new Date(s * 1000).toLocaleString("es", { day: "2-digit", month: "2-digit", year: "numeric", hour: "2-digit", minute: "2-digit" });
const dentro = (r, n) => (r ? r + "/" : "") + n;
const nat = (p, q) => p.localeCompare(q, "es", { numeric: true, sensitivity: "base" });
const anadidos = (X, n) => { if (X?.tipo === "boveda") X.nota = n > 0; avisar(plural(n, "archivo añadido", "archivos añadidos")); };

const PAPELERA_NUBE = "Vacíala cuando compruebes que todo está bien. Si el original estaba en OneDrive u otra nube, vacía también esa papelera.";
/* Al llevar algo a una carpeta segura se pregunta: mover deja el original en la papelera, sin cifrar */
function moverOCopiar(o, b) {
  const disco = o.tipo === "disco", n = plural(o.rutas.length, "elemento", "elementos");
  const op = (v, t, d) => h("label", { class: "op alta" }, h("input", { type: "radio", name: "modo", value: v, checked: v === "mover" }), h("span", {}, h("strong", {}, t), h("span", { class: "mu pq", style: "display:block" }, d)));
  const notas = disco && h("p", { class: "nota" }, "En la papelera, el original sigue sin cifrar. " + PAPELERA_NUBE);
  if (o.cortar) return notas ? dialogo(`¿Mover ${n} a «${b.nombre}»?`, [h("p", {}, "Se cifra una copia y se comprueba. Después, el original va a la papelera."), notas], { aceptar: "Mover", hacer: async () => "mover" }) : "mover";
  return dialogo(`¿Mover o copiar ${n} a «${b.nombre}»?`, [h("fieldset", { class: "col", style: "border:0;padding:0;margin:0" }, h("legend", { class: "oculto" }, "Qué hacer"), op("mover", "Mover", disco ? "El original va a la papelera cuando la copia cifrada está comprobada." : "Se quita de la otra carpeta segura cuando la copia está comprobada."), op("copiar", "Copiar", disco ? "El original se queda donde está, sin cifrar." : "Queda en las dos carpetas seguras.")), notas], { aceptar: "Continuar", hacer: async (fd) => fd.get("modo") });
}
/* Pestañas: cada una recuerda su ubicación, su selección y su historial. Solo viven mientras la app está abierta */
const PES = { xs: [{ his: HIS, X: null }], i: 0, max: 8 };
function ponerPestana(i) {
  const p = PES.xs[i]; PES.i = i; HIS = p.his;
  E.explorar = p.X?.tipo === "boveda" && !E.bovedas.find((b) => b.id === p.X.id) ? null : p.X;
}
function irPestana(i, foco = true) { cerrarMenu(); PES.xs[PES.i].X = E.explorar; ponerPestana(i); return ir(E.explorar ? "explorar" : "carpetas", foco); }
function nuevaPestana(s = E.explorar ? sitioDe(E.explorar) : { tipo: "inicio" }) {
  if (PES.xs.length >= PES.max) return avisar(`Caben ${PES.max} pestañas. Cierra alguna.`);
  PES.xs[PES.i].X = E.explorar; PES.xs.splice(PES.i + 1, 0, { his: { xs: [], i: -1 }, X: null }); ponerPestana(PES.i + 1); return irA(s);
}
function cerrarPestana(i) {
  if (PES.xs.length < 2) return;
  if (i !== PES.i) { PES.xs.splice(i, 1); if (i < PES.i) PES.i--; return ir(E.vista, false); }
  PES.xs.splice(i, 1); ponerPestana(Math.min(i, PES.xs.length - 1)); return ir(E.explorar ? "explorar" : "carpetas");
}
function pestanas() {
  const de = (X) => {
    if (!X) return ["ajustes", "Carpetas seguras"];
    if (X.tipo === "disco") return [E.bovedas.some((b) => b.copias === X.ruta) ? "copias" : "carpeta", X.ruta.split(/[\\/]/).filter(Boolean).pop() || "Equipo", X.ruta];
    const b = E.bovedas.find((x) => x.id === X.id); return b ? [b.abierta ? "abierto" : "candado", X.ruta.split("/").pop() || b.nombre, [b.nombre, ...X.ruta.split("/").filter(Boolean)].join(" › ")] : ["ajustes", "Carpetas seguras"];
  }, T = E.ini.mac ? "⌘" : "Ctrl+";
  return h("nav", { class: "pestanas", "aria-label": "Pestañas" }, h("ul", {}, PES.xs.map((p, i) => {
    const X = i === PES.i ? E.explorar : p.X, [icono, t, donde] = de(X), b = h("button", { type: "button", class: "pes", "aria-current": i === PES.i ? "true" : null, title: donde || t, onclick: con(() => i !== PES.i && irPestana(i)) }, ico(icono, 16), h("span", {}, t));
    if (X) recibe(b, sitioDe(X));
    // con algo arrastrado encima un momento, la pestaña se abre para soltarlo dentro
    if (i !== PES.i) { let r; const fuera = () => { clearTimeout(r); b.classList.remove("espera"); }; b.addEventListener("dragenter", () => { fuera(); b.classList.add("espera"); r = setTimeout(() => { if (b.isConnected) irPestana(i, false).catch(alerta); }, 600); }); ["dragleave", "drop"].forEach((x) => b.addEventListener(x, fuera)); }
    return h("li", { class: i === PES.i ? "activa" : null }, b, PES.xs.length > 1 && h("button", { type: "button", class: "quita", "aria-label": "Cerrar pestaña " + t, title: "Cerrar pestaña" + (i === PES.i ? ` (${T}W)` : ""), onclick: con(() => cerrarPestana(i)) }, h("span", { "aria-hidden": "true" }, "×")));
  })), h("button", { type: "button", class: "quita", "aria-label": "Nueva pestaña", title: `Nueva pestaña (${T}T)`, disabled: PES.xs.length >= PES.max, onclick: con(() => nuevaPestana()) }, h("span", { "aria-hidden": "true" }, "+")));
}
document.addEventListener("keydown", (e) => {
  if (!["explorar", "carpetas"].includes(E.vista) || $("dialog") || e.altKey) return;
  const t = e.key.toLowerCase(), n = PES.xs.length;
  if (e.ctrlKey && t === "tab") { if (n > 1) con(() => irPestana((PES.i + (e.shiftKey ? n - 1 : 1)) % n))(); }
  else if ((E.ini.mac ? e.metaKey : e.ctrlKey) && !e.shiftKey && t === "t") con(() => nuevaPestana())();
  else if ((E.ini.mac ? e.metaKey : e.ctrlKey) && !e.shiftKey && t === "w") con(() => cerrarPestana(PES.i))();
  else return;
  e.preventDefault(); e.stopImmediatePropagation();
});

/* Copiar, mover y pegar. Dentro de un mismo sitio, arrastrar mueve; con Ctrl (o Alt en Mac), copia */
async function pegarEn(o, s) {
  let mueve = o.cortar || o.arrastre && !o.copia && o.tipo === s.tipo && o.id === s.id;
  if (s.tipo === "boveda" && s.id !== o.id && (o.cortar || o.arrastre && !o.copia)) { const modo = await moverOCopiar(o, E.bovedas.find((b) => b.id === s.id)); if (!modo) return; mueve = modo === "mover"; }
  if (mueve) {
    ocupado("Moviendo…"); const n = await api("mover", { origen: { tipo: o.tipo, id: o.id, rutas: o.rutas }, destino: s }); if (o.cortar) E.porta = null;
    avisar(plural(n, "elemento movido", "elementos movidos"));
  } else {
    if (o.tipo === "boveda" && s.tipo === "disco" && !await dialogo("¿Pegar sin cifrar?", h("p", {}, "La copia quedará en una carpeta normal. Cualquier programa podrá leerla, también una IA con acceso a tu equipo."), { aceptar: "Pegar sin cifrar" })) return;
    ocupado("Copiando…"); const n = await api("pegar", { origen: { tipo: o.tipo, id: o.id, rutas: o.rutas }, destino: s });
    if (o.tipo === "disco" && s.tipo === "boveda" && E.explorar?.id === s.id) E.explorar.nota = n > 0;
    avisar(plural(n, "archivo copiado", "archivos copiados"));
  }
  if (E.explorar) E.explorar.sel = new Set(); if (E.vista === "explorar") await ir("explorar", false);
}
function ocupado(t) { avisar(t); clearTimeout(avisar.t); }
const pegar = (o, s) => con(async () => { try { await pegarEn(o, s); } catch (e) { $("#aviso").replaceChildren(); if (E.vista === "explorar") await ir("explorar", false); throw e; } })();
/* Hace que un sitio reciba lo que se arrastra dentro de la app */
function recibe(el, s) {
  const vale = (e) => {
    // la marca distingue lo arrastrado desde la app de lo que viene de fuera
    const o = E.arrastra; if (!o || !e.dataTransfer.types.includes("application/x-anonimizador") || s.tipo === "boveda" && !E.bovedas.find((b) => b.id === s.id)?.abierta) return false;
    return s.id !== o.id || s.ruta !== o.padre && !o.rutas.some((r) => s.ruta === r || s.ruta.startsWith(r + "/") || s.ruta.startsWith(r + "\\"));
  };
  const copia = (e) => E.ini.mac ? e.altKey : e.ctrlKey;
  el.addEventListener("dragover", (e) => { if (vale(e)) { e.preventDefault(); e.stopPropagation(); e.dataTransfer.dropEffect = copia(e) || E.arrastra.tipo === "boveda" && s.tipo === "disco" ? "copy" : "move"; el.classList.add("encima"); } });
  el.addEventListener("dragleave", () => el.classList.remove("encima"));
  el.addEventListener("drop", (e) => { el.classList.remove("encima"); if (!vale(e)) return; e.preventDefault(); e.stopPropagation(); const o = { ...E.arrastra, copia: copia(e) }; E.arrastra = null; pegar(o, s); });
  return el;
}

/* Panel izquierdo: las seguras con su estado y sus copias, y después el resto del equipo */
function lugares(accesos, arboles = {}) {
  const X = E.vista === "explorar" ? E.explorar : null, aqui = (s) => X ? mismo(sitioDe(X), s) : s.tipo === "inicio";
  const boton = (s, icono, t, p = {}, extra) => recibe(h("button", { type: "button", class: "nav", "aria-current": aqui(s) ? "page" : null, onclick: () => irA(s), ...p }, ico(icono, 18), h("span", { class: "rompe" }, t), extra), s);
  const gira = (k, t, ab) => h("button", { type: "button", class: "gira", "aria-expanded": String(ab), "aria-label": t, onclick: () => { ab ? X.abiertas.delete(k) : X.abiertas.add(k); ir("explorar", false); } }, ico(ab ? "abajo" : "dcha", 16));
  const ramas = (id, padre) => {
    const cs = arboles[id] || [], hijas = (r) => cs.filter((c) => (c.includes("/") ? c.slice(0, c.lastIndexOf("/")) : "") === r).sort(nat), xs = hijas(padre);
    return xs.length > 0 && h("ul", {}, xs.map((r) => { const k = id + ":" + r, ab = X.abiertas.has(k), n = r.split("/").pop(); return h("li", {}, h("div", { class: "rama" }, hijas(r).length ? gira(k, "Subcarpetas de " + n, ab) : h("span", { class: "gira" }), boton({ tipo: "boveda", id, ruta: r }, "carpeta", n)), ab && ramas(id, r)); }));
  };
  /* Las copias van al lado de su carpeta segura, no dentro: son una carpeta normal */
  const segura = (b) => [h("li", {}, boton({ tipo: "boveda", id: b.id, ruta: "" }, b.abierta ? "abierto" : "candado", b.nombre, { onclick: con(() => abrirSegura(b)), class: "nav segura" + (b.abierta ? " abierta" : "") }, h("span", { class: "estado" }, !b.existe ? "No está" : b.abierta ? "Abierta" : "Cerrada")),
    b.abierta && ramas(b.id, "")), b.copias_existe && h("li", {}, boton({ tipo: "disco", ruta: b.copias }, "copias", [`${b.nombre} (copias anónimas)`, h("span", { class: "mu bajo" }, "Sin cifrar")], { class: "nav doble" }))];
  return h("nav", { class: "carpetas", "aria-label": "Lugares" }, h("p", { class: "grupo", id: "g1" }, "Carpetas seguras y sus copias"), h("ul", { "aria-labelledby": "g1" }, E.bovedas.flatMap(segura), h("li", {}, boton({ tipo: "inicio" }, "ajustes", "Crear y gestionar"))),
    h("p", { class: "grupo", id: "g2" }, "Este equipo"), h("ul", { "aria-labelledby": "g2" }, accesos.map((a) => h("li", {}, boton({ tipo: "disco", ruta: a.ruta }, a.icono, a.nombre)))));
}
const historial = () => [["Atrás", -1, "izda"], ["Adelante", 1, "dcha"]].map(([t, d, i]) => h("button", { type: "button", class: "btn ico", "aria-label": t, title: t, disabled: !HIS.xs[HIS.i + d], onclick: () => porHistoria(d) }, ico(i)));
const marco = (panel, ...centro) => h("section", { class: "card explorador", "aria-label": "Mis archivos" }, pestanas(), h("div", { class: "cuerpo" }, panel, h("div", { class: "centro" }, centro)));

PINTA.carpetas = async () => {
  E.explorar = null; apuntar({ tipo: "inicio" }); const accesos = await api("accesos");
  return [cab("Carpetas seguras", "Protegen tus documentos mientras están cerradas. Puedes tener todas las que quieras."),
    marco(lugares(accesos), h("div", { class: "resumen" }, E.bovedas.length > 0 && h("ul", { class: "seguras" }, E.bovedas.map((b) => h("li", { class: "row" }, h("div", { class: "rompe", style: "flex:1 1 220px" }, h("h2", {}, b.nombre), h("p", { class: "mu pq" }, b.ruta)), h("div", { class: "fila" }, botonesDe(b))))),
      h("div", { class: "tarjetas" }, [["Crear una nueva", "Eliges el nombre, el sitio y la contraseña.", "Crear…", crearBoveda], ["Convertir una carpeta", "Se cifra una copia y se comprueba archivo por archivo.", "Convertir…", convertir], ["Añadir una que ya existe", "Por ejemplo, una que creaste en tu otro equipo.", "Añadir…", async () => { if (await api("boveda_anadir")) await refrescar(true); }], ["Abrir en el móvil", "Para ver o compartir un documento desde el teléfono.", "Ver cómo…", enElMovil]].map(([t, d, b, f], i) => h("section", {}, h("div", {}, h("h3", {}, t), h("p", { class: "mu pq" }, d)), btn(b, con(f), !i && !E.bovedas.length ? "pri" : ""))))))];
};
PINTA.explorar = async () => {
  cerrarMenu();
  const X = E.explorar, { ruta, id } = X, enSegura = X.tipo === "boveda", b = enSegura && E.bovedas.find((x) => x.id === id); if (enSegura && !b) return PINTA.carpetas();
  const cerrada = enSegura && !b.abierta, partes = enSegura ? [{ nombre: b.nombre, ruta: "" }, ...ruta.split("/").filter(Boolean).map((n, i, t) => ({ nombre: n, ruta: t.slice(0, i + 1).join("/") }))] : [];
  let xs = [], L = {}, carpetas = [], falla = false; const pideAccesos = api("accesos");
  try {
    if (enSegura && !cerrada) { [xs, carpetas] = await Promise.all([api("boveda_listar", { id, ruta }), api("boveda_carpetas", { id })]); xs.forEach((x) => { x.ruta = dentro(ruta, x.nombre); }); }
    else if (!enSegura) { L = await api("listar", { ruta }); xs = L.xs; partes.push(...L.partes); }
  } catch (e) { falla = true; alerta(e); if (!partes.length) partes.push({ nombre: ruta.split(/[\\/]/).filter(Boolean).pop() || ruta, ruta }); }
  const accesos = await pideAccesos, padre = partes.at(-2), sitio = (r) => enSegura ? { tipo: "boveda", id, ruta: r } : { tipo: "disco", ruta: r }, aqui = sitio(ruta);
  if (enSegura) partes.slice(1, -1).forEach((p) => X.abiertas.add(id + ":" + p.ruta));
  const k = X.orden === "fecha" && enSegura ? "nombre" : X.orden, valor = { nombre: () => 0, tipo: tipoDe, tam: (x) => x.tam, fecha: (x) => x.fecha }[k];
  xs.sort((p, q) => { const c = (x) => x.tipo !== "archivo"; if (c(p) !== c(q)) return c(p) ? -1 : 1; const u = valor(p), v = valor(q); return X.sentido * ((typeof u === "string" ? nat(u, v) : u - v) || nat(p.nombre, q.nombre)); });
  const de = (n) => xs.find((x) => x.nombre === n); X.sel = new Set([...X.sel].filter(de));
  const elegidos = () => [...X.sel].map(de), rutas = () => elegidos().map((x) => x.ruta), otra = (foco) => { X.sel = new Set(); X.foco = foco; return ir("explorar", false); };

  // ----- acciones -----
  const sirve = (x) => x.tipo === "carpeta" || x.visible;
  const puede = () => { const s = elegidos(); return !L.copias && (s.length ? s.some(sirve) && !s.some((x) => x.tipo === "segura") : !L.general && xs.some(sirve)); };
  const anon = con(async () => { if (!puede() || !await dejarTrabajo()) return; const rs = X.sel.size ? rutas() : [ruta]; usarSeleccion(await (enSegura ? api("elegir_boveda", { id, rutas: rs }) : api("elegir_rutas", { rutas: rs }))); });
  const abrir = con(async (x) => {
    if (x.tipo === "carpeta") return irA(sitio(x.ruta));
    if (x.tipo === "segura") {
      const y = E.bovedas.find((z) => z.id === x.id); if (y) return abrirSegura(y);
      if (!await dialogo("Esta es una carpeta segura", h("p", {}, `«${x.nombre}» no está en tu lista. Añádela para abrirla con su contraseña.`), { aceptar: "Añadir" })) return;
      const nueva = await api("boveda_anadir", { ruta: x.ruta }); await refrescar(); return abrirSegura(E.bovedas.find((z) => z.id === nueva));
    }
    if (x.visible) return verDocumento(enSegura ? { tipo: "boveda", id, ruta: x.ruta } : { tipo: "disco", ruta: x.ruta }, x.nombre, "explorar");
    avisar("La app no puede mostrar este tipo de archivo.");
  });
  const nueva = con(async () => { const n = await dialogo("Nueva carpeta", [h("p", { class: "mu rompe" }, "En " + partes.map((p) => p.nombre).join(" › ")), campo("nombre", "Nombre", { required: true, maxlength: 120 })], { aceptar: "Crear", hacer: (fd) => api(enSegura ? "boveda_crear_carpeta" : "crear_carpeta", { ...(enSegura && { id }), ruta, nombre: fd.get("nombre") }) }); if (n) { avisar(`Carpeta «${n}» creada`); await otra(n); } });
  const importar = (carpeta) => con(async () => { const n = await api("boveda_importar", { id, ruta, carpeta }); if (n != null) { anadidos(X, n); await otra(); } });
  const copia = (cortar) => { if (!X.sel.size) return; E.porta = { tipo: X.tipo, id, rutas: rutas(), cortar }; marcar(); avisar(`${plural(X.sel.size, "elemento", "elementos")} para ${cortar ? "mover" : "copiar"}. Ve a la carpeta de destino y pulsa «Pegar».`); };
  const pega = () => { if (E.porta) pegar(E.porta, aqui); };
  const renombrar = con(async () => {
    const x = elegidos()[0], punto = x.tipo === "archivo" ? x.nombre.lastIndexOf(".") : -1;
    const p = dialogo("Cambiar nombre", campo("nombre", "Nombre", { required: true, maxlength: 120, value: x.nombre }), { aceptar: "Cambiar", hacer: (fd) => api("boveda_renombrar", { id, ruta: x.ruta, nombre: fd.get("nombre") }) });
    const c = $("dialog #nombre"); c.focus(); c.setSelectionRange(0, punto > 0 ? punto : x.nombre.length);
    const n = await p; if (n) { avisar("Nombre cambiado"); await otra(n); }
  });
  const moverA = con(async () => {
    const rs = rutas(), libres = ["", ...carpetas].filter((c) => c !== ruta && !rs.some((r) => c === r || c.startsWith(r + "/")));
    if (!libres.length) throw new Error("No hay otra carpeta. Crea una primero con «Añadir».");
    const s = h("select", { id: "destino", name: "destino", class: "fld", size: Math.min(10, Math.max(4, libres.length)), required: true, style: "width:100%;height:auto;padding:6px" }, libres.map((c) => h("option", { value: "/" + c }, c ? c.split("/").join(" › ") : b.nombre))); s.selectedIndex = 0;
    const n = await dialogo(`Mover ${plural(rs.length, "elemento", "elementos")}`, [h("label", { for: "destino", style: "font-weight:600" }, "Carpeta de destino"), s], { aceptar: "Mover", hacer: (fd) => api("boveda_mover", { id, rutas: rs, destino: fd.get("destino").slice(1) }) });
    if (n) { avisar(plural(n, "elemento movido", "elementos movidos")); await otra(); }
  });
  const extraer = con(async () => { const n = await api("boveda_extraer", { id, rutas: rutas() }); if (n != null) avisar(`${plural(n, "copia guardada", "copias guardadas")} sin cifrar`); });
  const mostrar = con(() => api("mostrar", { ruta: X.sel.size === 1 ? rutas()[0] : ruta }));
  const borrar = con(async () => {
    const s = elegidos(); if (!s.length) return;
    if (await dialogo(s.length === 1 ? `¿Borrar «${s[0].nombre}»?` : `¿Borrar ${s.length} elementos?`, [s.length > 1 && h("p", { class: "rompe" }, s.slice(0, 8).map((x) => x.nombre).join(", ") + (s.length > 8 ? "…" : "")), h("p", {}, (s.some((x) => x.tipo === "carpeta") ? "Se borra también lo que hay dentro de las carpetas. " : "") + (enSegura ? "No va a la papelera y no se puede deshacer." : "Va a la papelera. Desde allí lo puedes recuperar."))], { aceptar: enSegura ? "Borrar" : "Enviar a la papelera", peligro: true, hacer: async () => { await (enSegura ? api("boveda_borrar", { id, rutas: rutas() }) : api("borrar", { rutas: rutas() })); return true; } })) { avisar(plural(s.length, "elemento", "elementos") + (enSegura ? (s.length > 1 ? " borrados" : " borrado") : " en la papelera")); await otra(); }
  });
  const todo = () => { X.sel = new Set(xs.map((x) => x.nombre)); marcar(); }, sistema = E.ini.mac ? "Mostrar en el Finder" : "Mostrar en el Explorador";
  const anadir = () => [["Nueva carpeta…", nueva], enSegura && ["Archivos…", importar(false)], enSegura && ["Una carpeta entera…", importar(true)]];
  const mas = () => { const no = !X.sel.size; return [...(enSegura ? [["Mover a…", moverA, "", no], ["Guardar copia sin cifrar…", extraer, "", no]] : [[sistema, mostrar]]), null, ["Seleccionar todo", todo, "", !xs.length], ["Actualizar", () => ir("explorar", false)]]; };
  const contexto = () => { const s = elegidos(), uno = s.length === 1; return [uno && (s[0].tipo !== "archivo" || s[0].visible) && ["Abrir", () => abrir(s[0])], uno && s[0].tipo === "carpeta" && ["Abrir en otra pestaña", con(() => nuevaPestana(sitio(s[0].ruta)))], puede() && ["Anonimizar", anon], null, ["Cortar", () => copia(true)], ["Copiar", () => copia(false)], null, ...(enSegura ? [uno && ["Renombrar…", renombrar], ["Mover a…", moverA], ["Guardar copia sin cifrar…", extraer], null, ["Borrar…", borrar, "pel"]] : [[sistema, mostrar], null, ["Borrar…", borrar, "pel"]])]; };

  // ----- barra: los mismos botones siempre en el mismo sitio; los que no tocan se apagan -----
  const B = { anon: btn("Anonimizar", anon, "pri", { "data-k": "anon" }), cortar: btn("Cortar", () => copia(true)), copiar: btn("Copiar", () => copia(false)), pegar: btn("Pegar", pega), nombre: enSegura && btn("Renombrar…", renombrar), borrar: btn("Borrar…", borrar) };
  const barra = h("div", { class: "fila barra", role: "group", "aria-label": "Acciones" }, !L.copias && B.anon, desplegable("Añadir", anadir), h("span", { class: "sep" }), B.cortar, B.copiar, B.pegar, B.nombre, B.borrar, desplegable("Más", mas));

  // ----- selección -----
  const filas = new Map(), pie = h("p", { class: "mu pq pie", role: "status" }), todos = h("input", { type: "checkbox", "aria-label": "Seleccionar todo", onchange: () => { X.sel = new Set(todos.checked ? xs.map((x) => x.nombre) : []); marcar(); } });
  const marcar = () => {
    const n = X.sel.size;
    filas.forEach((f, m) => { const s = X.sel.has(m); f.classList.toggle("sel", s); f.classList.toggle("cortada", !!E.porta?.cortar && E.porta.tipo === X.tipo && E.porta.id === id && E.porta.rutas.includes(de(m).ruta)); f.querySelector("input").checked = s; });
    todos.checked = xs.length > 0 && n === xs.length; todos.indeterminate = n > 0 && !todos.checked;
    B.anon.textContent = n ? "Anonimizar" : "Anonimizar todo"; B.anon.disabled = !puede(); B.cortar.disabled = B.copiar.disabled = B.borrar.disabled = !n; B.pegar.disabled = !E.porta; if (enSegura) B.nombre.disabled = n !== 1;
    pie.textContent = plural(xs.length, "elemento", "elementos") + (L.cortada ? " (hay más, no caben todos)" : "") + (n ? `, ${plural(n, "seleccionado", "seleccionados")}` : "");
  };
  const elegir = (n, e) => {
    if (e.shiftKey && X.ancla) { const i = xs.findIndex((x) => x.nombre === X.ancla), j = xs.findIndex((x) => x.nombre === n); X.sel = new Set(xs.slice(Math.min(i, j), Math.max(i, j) + 1).map((x) => x.nombre)); }
    else { if (e.ctrlKey || e.metaKey) X.sel.has(n) ? X.sel.delete(n) : X.sel.add(n); else X.sel = new Set([n]); X.ancla = n; }
    marcar();
  };
  const menu = (e, n) => { e.preventDefault(); e.stopPropagation(); if (!X.sel.has(n)) { X.sel = new Set([n]); X.ancla = n; marcar(); } const f = filas.get(n), q = f.getBoundingClientRect(); abrirMenu(contexto(), e.clientX || q.left + 60, e.clientY || q.bottom, f.querySelector(".nombre")); };
  const fila = (x) => {
    const n = x.nombre, f = h("tr", { draggable: x.tipo === "segura" ? null : "true" }, h("td", { class: "marca" }, h("input", { type: "checkbox", "aria-label": "Seleccionar " + n, onclick: (e) => e.stopPropagation(), onchange: (e) => { e.target.checked ? X.sel.add(n) : X.sel.delete(n); X.ancla = n; marcar(); } })),
      h("td", {}, h("button", { type: "button", class: "nombre", "aria-label": "Abrir " + n, onclick: (e) => { e.stopPropagation(); if (e.ctrlKey || e.metaKey || e.shiftKey) elegir(n, e); else abrir(x); } }, ico(x.tipo === "segura" ? "candado" : x.tipo === "carpeta" ? "carpeta" : "doc"), h("span", { class: "rompe" }, n))),
      !enSegura && h("td", { class: "mu pq fecha" }, cuando(x.fecha)), h("td", { class: "mu pq col2" }, tipoDe(x)), h("td", { class: "mu pq num" }, x.tipo === "archivo" ? peso(x.tam) : ""));
    f.addEventListener("click", (e) => elegir(n, e)); f.addEventListener("dblclick", (e) => { if (!e.target.closest("button,input")) abrir(x); }); f.addEventListener("contextmenu", (e) => menu(e, n));
    f.addEventListener("dragstart", (e) => { if (!X.sel.has(n)) { X.sel = new Set([n]); marcar(); } E.arrastra = { tipo: X.tipo, id, rutas: rutas(), padre: ruta, arrastre: true }; e.dataTransfer.effectAllowed = "copyMove"; e.dataTransfer.setData("application/x-anonimizador", "1"); }); f.addEventListener("dragend", () => { E.arrastra = null; });
    if (x.tipo === "carpeta") recibe(f, sitio(x.ruta)); filas.set(n, f); return f;
  };
  const orden = (c, t, cl) => h("th", { scope: "col", class: cl, "aria-sort": k === c ? (X.sentido > 0 ? "ascending" : "descending") : null }, h("button", { type: "button", onclick: () => { X.sentido = k === c ? -X.sentido : 1; X.orden = c; ir("explorar", false); } }, t, k === c && h("span", { "aria-hidden": "true" }, X.sentido > 0 ? " ▴" : " ▾")));
  X.tecla = (e) => {
    const act = document.activeElement, f = [...filas].find(([, f]) => f.contains(act))?.[0], ns = [...filas.keys()], libre = f || act === document.body || act.tagName === "H1", cmd = e.ctrlKey || e.metaKey, t = e.key.toLowerCase();
    const usar = () => { if (!X.sel.size && f) { X.sel = new Set([f]); marcar(); } return X.sel.size; };
    if (e.altKey && ["ArrowLeft", "ArrowRight"].includes(e.key)) porHistoria(e.key === "ArrowLeft" ? -1 : 1);
    else if ((e.key === "Backspace" && !cmd || e.altKey && e.key === "ArrowUp") && padre) irA(sitio(padre.ruta), partes.at(-1).nombre);
    else if (e.key === "F5") ir("explorar", false);
    else if (cerrada || falla) return;
    else if (e.key === "Escape" && X.sel.size) { X.sel.clear(); marcar(); }
    else if (e.key === "Escape" && E.porta?.cortar) { E.porta = null; marcar(); avisar("Ya no se va a mover nada"); }
    else if (cmd && t === "v" && E.porta) pega();
    else if (cmd && t === "c" && !String(getSelection()) && usar()) copia(false);
    else if (cmd && t === "x" && !String(getSelection()) && usar()) copia(true);
    else if (cmd && t === "a" && ns.length) todo();
    else if ((e.key === "Delete" || E.ini.mac && e.metaKey && e.key === "Backspace") && libre && usar()) borrar(); else if (enSegura && e.key === "F2" && usar() === 1) renombrar();
    else if (["ArrowDown", "ArrowUp"].includes(e.key) && ns.length && libre) { const n = ns[f ? Math.max(0, Math.min(ns.length - 1, ns.indexOf(f) + (e.key === "ArrowDown" ? 1 : -1))) : 0]; if (e.shiftKey) { X.ancla ||= f; elegir(n, e); } filas.get(n).querySelector(".nombre").focus(); }
    else return;
    e.preventDefault();
  };
  const cuerpo = xs.map(fila); marcar();
  const vacio = (icono, t, d, ...bs) => h("div", { class: "vacio col pad" }, ico(icono, 40), h("div", {}, h("h2", {}, t), d && h("p", { class: "mu rompe" }, d)), h("div", { class: "fila", style: "justify-content:center" }, bs));
  const tabla = () => { const l = h("div", { class: "lista" }, xs.length ? h("table", { "aria-label": "Contenido" }, h("thead", {}, h("tr", {}, h("th", { class: "marca" }, todos), orden("nombre", "Nombre"), !enSegura && orden("fecha", "Modificado", "fecha"), orden("tipo", "Tipo", "col2"), orden("tam", "Tamaño", "num"))), h("tbody", {}, cuerpo)) : vacio("carpeta", "Está vacía", enSegura ? "Añade archivos o arrástralos aquí." : null, enSegura && btn("Añadir archivos…", importar(false), "pri")));
    l.addEventListener("contextmenu", (e) => { e.preventDefault(); abrirMenu([["Pegar", pega, "", !E.porta], null, ...anadir(), null, ["Actualizar", () => ir("explorar", false)]], e.clientX, e.clientY, null); }); return recibe(l, aqui); };
  const sub = enSegura ? null : L.copias ? "Aquí van las copias anónimas. Es la carpeta que puedes dar a la IA." : null;
  return [cab(partes.at(-1).nombre, sub, enSegura ? botonesDe(b, true) : h("span", { class: "chapa " + (L.copias ? "ok" : "") }, L.copias ? "Copias anónimas" : "Carpeta normal, sin cifrar")),
    marco(lugares(accesos, { [id]: carpetas }),
      h("nav", { "aria-label": "Ruta", class: "migas" }, historial(), h("button", { type: "button", class: "btn ico", "aria-label": "Subir una carpeta", title: "Subir una carpeta", disabled: !padre, onclick: () => irA(sitio(padre.ruta), partes.at(-1).nombre) }, ico("arriba")), partes.length > 4 && h("button", { type: "button", class: "miga", "aria-label": "Carpetas anteriores", title: partes.slice(0, -3).map((p) => p.nombre).join(" › "), onclick: (e) => { const q = e.currentTarget, r = q.getBoundingClientRect(); abrirMenu(partes.slice(0, -3).map((p) => [p.nombre, () => irA(sitio(p.ruta))]), r.left, r.bottom + 4, q); } }, "…"),
        partes.slice(partes.length > 4 ? -3 : 0).map((p, i) => [(i > 0 || partes.length > 4) && h("span", { class: "mu", "aria-hidden": "true" }, "›"), recibe(h("button", { type: "button", class: "miga rompe", "aria-current": p.ruta === ruta ? "page" : null, onclick: () => irA(sitio(p.ruta)) }, p.nombre), sitio(p.ruta))])),
      cerrada ? vacio("candado", b.existe ? "Está cerrada" : "No se encuentra", b.existe ? "Tus documentos están cifrados. Escribe la contraseña para verlos." : b.ruta, b.existe && btn("Abrir…", con(() => abrirSegura(b)), "pri"))
        : falla ? vacio("alerta", "No se puede abrir", ruta, btn("Volver a intentarlo", () => ir("explorar", false)))
        : [barra, X.nota && h("div", { class: "nota fila" }, h("p", { style: "flex:1 1 260px" }, "Los archivos que has añadido siguen también donde estaban, sin cifrar. Bórralos allí si ya no los necesitas."), btn("Entendido", () => { X.nota = false; ir("explorar", false); })),
          enSegura && !b.copias_existe && h("div", { class: "nota fila" }, h("p", { class: "rompe", style: "flex:1 1 260px" }, b.copias ? "No se encuentra su carpeta de copias anónimas: " + b.copias : "Le falta una carpeta normal para las copias anónimas."), btn("Crear carpeta…", crearLasCopias(id)), btn("Usar otra…", usarOtrasCopias(id))),
          tabla(), pie])];
};
PINTA.explorar.luego = async () => { const X = E.explorar, n = X?.foco; if (!n) return; X.foco = null; [...document.querySelectorAll(".lista .nombre")].find((x) => x.getAttribute("aria-label") === "Abrir " + n)?.focus(); };
document.addEventListener("keydown", (e) => { if (E.vista === "explorar" && E.explorar?.tecla && !$("dialog")) E.explorar.tecla(e); });
/* Al volver a la ventana se ve lo que haya cambiado fuera */
window.addEventListener("focus", () => { if (E.vista === "explorar" && E.explorar?.tipo === "disco" && !$("dialog") && !$("#menu")) ir("explorar", false).catch(() => {}); });
/* Archivos soltados desde el escritorio: en el explorador se copian a la carpeta que se ve */
window.dondeSoltar = () => { const X = E.vista === "explorar" && !$("dialog") && E.explorar; return X && (X.tipo === "disco" || E.bovedas.find((b) => b.id === X.id)?.abierta) ? sitioDe(X) : null; };
window.alImportar = con(async (r) => { if (!r.error) anadidos(E.explorar, r.n); if (E.vista === "explorar") await ir("explorar", false); if (r.error) throw new Error(r.error); });

/* ---------- recuperar ---------- */
PINTA.recuperar = () => {
  const sal = h("p", { style: "white-space:pre-wrap;flex:1;min-height:180px", class: "rompe" }), falta = h("p", { class: "nota", hidden: true, role: "status" }); let t, ultimo = ""; const copia = btn("Copiar texto", () => copiar(ultimo), "pri", { disabled: true });
  const cambia = (e) => { clearTimeout(t); const v = E.pegado = e.target.value; t = setTimeout(con(async () => { const r = await api("restaurar", { texto: v }); ultimo = sal.textContent = r.texto; copia.disabled = !r.texto; falta.hidden = !r.faltan.length; falta.textContent = "No sé a qué dato corresponde: " + r.faltan.join(", "); }), 200); };
  const pega = h("textarea", { id: "resp", class: "fld", rows: 14, spellcheck: "false", oninput: cambia, value: E.pegado || "" }); if (E.pegado) cambia({ target: pega });
  return [cab("Volver a poner los datos", "Pega el texto que te ha dado la IA y cambia las etiquetas por los datos reales. Se hace en tu equipo: la IA no los ve."),
    h("section", { class: "card pad ejemplo", "aria-label": "Ejemplo" }, h("div", {}, h("p", { class: "mu pq" }, "La IA te responde"), h("p", {}, "Estimada ", h("mark", { class: "dato" }, "[PERSONA_1]"), ": hemos recibido su contrato.")), ico("dcha"), h("div", {}, h("p", { class: "mu pq" }, "Aquí obtienes"), h("p", {}, "Estimada ", h("mark", { class: "dato" }, "Laura Gómez"), ": hemos recibido su contrato."))), h("div", { class: "tarjetas", style: "grid-template-columns:repeat(auto-fit,minmax(min(320px,100%),1fr))" },
    h("section", { class: "card pad", style: "align-items:stretch" }, h("label", { for: "resp" }, h("h2", {}, "Pega la respuesta de la IA")), pega),
    h("section", { class: "card pad", style: "align-items:stretch", "aria-label": "Con tus datos" }, h("h2", {}, "Con tus datos"), sal, falta, h("p", { class: "nota" }, "Este texto vuelve a tener datos reales. No lo pegues en la IA."), copia))];
};

/* ---------- riesgos de la IA ---------- */
const TARJETAS = [["riesgo", "Riesgo", "alto"], ["atencion", "Atención", "alerta"], ["partido", "Sacar partido", "bien"]];
PINTA.riesgos = async () => {
  const g = E.guia ||= await api("guia"), s = g.secciones.find((x) => x.id === E.tema) || g.secciones[0];
  const ver = (id) => { E.tema = id; ir("riesgos", false).then(() => $("#tema-" + id)?.focus()); };
  return [cab("Riesgos de la IA", "Qué puede hacer cada herramienta, a qué prestar atención y cómo aprovecharla bien."),
    h("section", { class: "card pad col", "aria-label": "Antes de dar un permiso" }, h("h2", {}, "Antes de dar un permiso, hazte 5 preguntas"), h("ol", { class: "preguntas" }, g.preguntas.map((p) => h("li", {}, p))), h("p", { class: "mu pq" }, "Son las que propone la Agencia Española de Protección de Datos.")),
    h("div", { class: "fichas", role: "group", "aria-label": "Temas" }, g.secciones.map((x) => h("button", { type: "button", id: "tema-" + x.id, class: "ficha", "aria-pressed": String(x === s), onclick: () => ver(x.id) }, x.titulo))),
    h("section", { class: "card pad col", "aria-label": s.titulo }, h("h2", {}, s.titulo), h("p", {}, s.que),
      h("table", { class: "guia" }, h("caption", { class: "oculto" }, s.titulo), h("thead", {}, h("tr", {}, h("th", { scope: "col" }, "Qué"), TARJETAS.map(([k, t, i]) => h("th", { scope: "col" }, h("span", { class: "cabeza " + k }, ico(i, 18), t))))),
        h("tbody", {}, s.filas.map((f) => h("tr", {}, h("th", { scope: "row" }, f.nombre, h("span", { class: "mu pq" }, f.detalle)), TARJETAS.map(([k, t, i]) => h("td", { class: f[k] ? null : "vacia" }, f[k] && h("div", { class: "tarjeta " + k }, h("p", { class: "solo", "aria-hidden": "true" }, ico(i, 18), t), h("p", {}, f[k])))))))),
      h("div", { class: "col fuentes" }, h("h3", {}, "Fuentes"), h("ul", {}, s.fuentes.map((x) => h("li", {}, h("button", { type: "button", class: "miga", onclick: con(() => api("abrir_fuente", { id: x })) }, g.fuentes[x][0])))), h("p", { class: "mu pq" }, `Se abren en tu navegador. Revisado en ${g.revisado}: estas herramientas cambian rápido.`))),
    h("section", { class: "card pad fila", "aria-label": "Siguiente paso" }, h("p", { style: "flex:1 1 260px" }, "¿Vas a usar una IA con acceso a tu equipo? Protege antes tus carpetas."), btn("Proteger de la IA", () => ir("ia"), "pri"))];
};

/* ---------- mascota ---------- */
let globoT = 0;
function callar() { clearTimeout(globoT); const b = $("#bocadillo"); b.classList.remove("ver"); b.replaceChildren(); }
function saludar(ms = 5000) {
  const m = $("#mascota"), b = $("#bocadillo"); if (!m) return; clearTimeout(globoT);
  b.replaceChildren(h("p", {}, "Protégete de la IA con cabeza. ¡Usa protección!")); const r = m.getBoundingClientRect();
  b.style.left = r.right + scrollX + 14 + "px"; b.style.top = r.top + scrollY + 6 + "px"; b.classList.add("ver"); globoT = setTimeout(callar, ms);
}

/* ---------- proteger de la IA ---------- */
PINTA.ia = async () => {
  const x = await api("aviso_ia"), ab = E.bovedas.filter((b) => b.abierta), n = E.bovedas.length;
  const paso = (num, t, ...c) => h("section", { class: "card pad col", "aria-label": t }, h("h2", {}, `${num}. ${t}`), ...c);
  const codigo = (t) => h("p", { class: "codigo", style: "white-space:pre-wrap", tabindex: "0" }, t);
  const elegirDestino = btn(E.ajustes.ultimo_destino ? "Cambiar carpeta…" : "Elegir carpeta…", con(async () => { const r = await api("elegir_destino"); if (r) { E.ajustes.ultimo_destino = E.destino = r; ir("ia", false); } }));
  return [cab("Proteger de la IA", "Tres pasos antes de abrir una IA con acceso a tu equipo. El primero es el que protege de verdad.", btn("Conocer los riesgos", () => ir("riesgos"))),
    paso(1, "Cierra tus carpetas seguras", n ? h("ul", {}, E.bovedas.map((b) => h("li", { class: "row", style: "padding:10px 0" }, h("div", { class: "rompe", style: "flex:1 1 260px" }, h("p", { style: "font-weight:600" }, b.nombre), h("p", { class: "mu pq" }, b.ruta)), h("span", { class: "chapa " + (b.abierta ? "wa" : "ok") }, b.abierta ? "Abierta" : "Cerrada"), b.abierta && btn("Cerrar ahora", con(async () => { await cerrarBoveda(b); ir("ia", false); }), "", { "aria-label": "Cerrar ahora " + b.nombre })))) : h("p", { class: "mu" }, "Todavía no tienes carpetas seguras."),
      h("div", { class: "fila" }, ab.length > 1 && btn("Cerrar todas", con(async () => { await api("boveda_cerrar_todas"); await refrescar(); ir("ia", false); }), "pri"), !n && btn("Ir a carpetas seguras", () => ir("carpetas")))),
    paso(2, "Da acceso solo a la carpeta de las copias", x.destinos.length ? h("ul", {}, x.destinos.map((d) => h("li", { class: "row", style: "padding:10px 0" }, h("p", { class: "rompe", style: "flex:1 1 260px" }, d), btn("Copiar ruta", () => copiar(d), "", { "aria-label": "Copiar ruta " + d })))) : h("p", {}, "Aún no has elegido dónde se guardan las copias."), h("div", { class: "fila" }, elegirDestino)),
    paso(3, "Pega estas instrucciones en tu IA", h("p", { class: "mu" }, "Ponlas en sus instrucciones personalizadas, o en el archivo CLAUDE.md. Es una petición, no un candado, y la IA verá el nombre y la ruta de esas carpetas."), codigo(x.instrucciones), h("div", {}, x.destinos.length ? btn("Copiar instrucciones", () => copiar(x.instrucciones), "pri") : h("p", { class: "nota" }, "Elige antes la carpeta de las copias, en el paso 2."))),
    h("section", { class: "card pad col", "aria-label": "Bloqueo en Claude Code" }, h("div", { class: "cab" }, h("h2", {}, "Si usas Claude Code"), n > 0 && !x.error && h("span", { class: "chapa " + (x.faltan.length ? "wa" : "ok") }, x.faltan.length ? "Sin bloquear" : "Bloqueo activado")),
      h("p", { class: "mu" }, "Además de pedirlo, puedes prohibírselo. No es total: un script puede saltarse la regla."), x.error && h("p", { class: "nota err" }, x.error), h("p", { class: "rompe" }, "Archivo: " + x.archivo), n > 0 && codigo(x.regla),
      n > 0 && h("div", { class: "fila" }, x.faltan.length > 0 && !x.error && btn("Activar bloqueo…", con(async () => { if (await dialogo("Activar el bloqueo en Claude Code", [h("p", {}, "Se añadirán estas reglas a tus ajustes. Lo demás no cambia y se guarda una copia del archivo anterior."), codigo(x.faltan.join("\n"))], { aceptar: "Activar" })) { await api("bloquear_claude_code"); avisar("Bloqueo activado"); ir("ia", false); } }), "pri"),
        btn("Copiar regla", () => copiar(x.regla)), x.protegidas.length > 0 && btn("Quitar bloqueo", con(async () => { await api("desbloquear_claude_code"); avisar("Bloqueo quitado"); ir("ia", false); }))))];
};

/* ---------- actualizaciones ---------- */
const ACT = { info: null, buscando: false, prog: null };
const megas = (n) => `${Math.round(n / 1048576)} MB`;
const repintarAct = async () => { if (E.vista === "actualizar") await ir("actualizar", false); };
const buscarVersion = con(async () => {
  if (ACT.buscando) return;
  ACT.buscando = true; ACT.info = ACT.prog = null; await repintarAct();
  try {
    ACT.info = await api("actualizacion_buscar");
    decir(ACT.info.hay ? `Hay una versión nueva, la ${ACT.info.version}` : "Tienes la última versión");
  } finally { ACT.buscando = false; await repintarAct(); }
});
const instalarVersion = con(async () => { await api("actualizacion_instalar"); ACT.prog = { estado: "instalando" }; await repintarAct(); });
async function seguirDescarga() {
  while (ACT.prog?.estado === "descargando") {
    await new Promise((f) => setTimeout(f, 400));
    ACT.prog = await api("actualizacion_progreso");
    const b = $("#barraAct"); if (b) { b.max = ACT.prog.total || 1; b.value = ACT.prog.hechos; $("#vaAct").textContent = `${megas(ACT.prog.hechos)} de ${megas(ACT.prog.total)}`; }
  }
  await repintarAct();
  if (ACT.prog.estado === "error") return alerta(new Error(ACT.prog.error));
  // Solo se instala sola si la persona sigue aquí: así no se cierra la app mientras hace otra cosa
  if (E.vista === "actualizar" && !$("dialog")) await instalarVersion(); else avisar("Actualización descargada. Instálala desde «Actualizaciones».");
}
const actualizarYa = con(async () => {
  await api("actualizacion_descargar"); ACT.prog = { estado: "descargando", hechos: 0, total: ACT.info.tam };
  await repintarAct(); await seguirDescarga();
});
function versionNueva() {
  const i = ACT.info, p = ACT.prog?.estado, mac = E.ini.mac;
  let accion;
  if (p === "descargando") accion = [h("p", { role: "status" }, "Descargando…"), h("progress", { id: "barraAct", max: ACT.prog.total || 1, value: ACT.prog.hechos, "aria-label": "Descarga" }), h("p", { class: "mu pq", id: "vaAct" }, `${megas(ACT.prog.hechos)} de ${megas(ACT.prog.total)}`)];
  else if (p === "instalando") accion = h("p", { role: "status" }, mac ? "La app se va a cerrar. Arrastra preservatIAs a Aplicaciones y ábrela otra vez." : "La app se va a cerrar, se instalará la versión nueva y se abrirá sola.");
  else if (!i.instalable) accion = [h("p", {}, "Desde aquí no se puede instalar. Descárgala e instálala encima."), h("div", {}, btn("Abrir la página de descargas", con(() => api("web_descargas")), "pri"))];
  else accion = [h("p", { class: "mu" }, mac ? "Se descarga, se comprueba y se abre. La app se cerrará para que arrastres la nueva a Aplicaciones." : "Se descarga, se comprueba y se instala. La app se cerrará y volverá a abrirse."),
    h("div", { class: "fila" }, p === "lista" ? btn(mac ? "Abrir el instalador" : "Instalar y reiniciar", instalarVersion, "pri") : btn(`Actualizar ahora (${megas(i.tam)})`, actualizarYa, "pri"), btn("Ver en el navegador", con(() => api("web_descargas"))))];
  return h("section", { class: "card pad col" }, h("h2", {}, `Hay una versión nueva: ${i.version}`), i.novedades && h("div", {}, h("h3", {}, "Sobre esta versión"), h("p", { class: "rompe", style: "white-space:pre-line" }, i.novedades)), h("p", {}, "Conservas tus ajustes, carpetas seguras y etiquetas."), accion);
}
PINTA.actualizar = () => {
  const ocupado = ACT.buscando || ["descargando", "instalando"].includes(ACT.prog?.estado);
  return [cab("Actualizaciones", "Comprueba si hay una versión nueva. Tú decides si instalarla."),
    h("section", { class: "card pad col" }, h("p", {}, `Tienes preservatIAs ${E.ini.version}.`),
      h("div", {}, btn(ACT.buscando ? "Buscando…" : "Buscar actualizaciones", buscarVersion, ACT.info?.hay ? "" : "pri", { disabled: ocupado })),
      ACT.info && !ACT.info.hay && h("p", { class: "nota ok" }, "Tienes la última versión."),
      h("p", { class: "mu pq" }, "La app solo se conecta a GitHub cuando pulsas el botón. No envía tus documentos ni datos sobre ti.")),
    ACT.info?.hay && versionNueva()];
};

/* ---------- ajustes ---------- */
const TIEMPO = { 0: "Nunca", 1: "1 minuto", 5: "5 minutos", 15: "15 minutos", 30: "30 minutos", 60: "1 hora" };
PINTA.ajustes = () => {
  const g = (c) => con(async () => { E.ajustes = await api("guardar_ajustes", { cambios: c }); document.documentElement.dataset.tema = E.ajustes.tema; });
  const casilla = (k, t, ayuda, dis) => h("label", { class: "row op" }, h("span", {}, t, ayuda && h("span", { class: "mu pq", style: "display:block" }, ayuda)), h("input", { type: "checkbox", checked: E.ajustes[k] && !dis, disabled: dis, onchange: (e) => g({ [k]: e.target.checked })() }));
  const nunca = E.ajustes.cierre_minutos === 0;
  const cierre = h("select", { id: "cierre", class: "fld", onchange: con(async (e) => { await g({ cierre_minutos: +e.target.value })(); await ir("ajustes", false); $("#cierre").focus(); }) }, E.ini.tiempos.map((t) => h("option", { value: t }, TIEMPO[t]))); cierre.value = E.ajustes.cierre_minutos;
  const tema = h("select", { id: "tema", class: "fld", onchange: (e) => g({ tema: e.target.value })() }, [["sistema", "Como el sistema"], ["claro", "Claro"], ["oscuro", "Oscuro"]].map(([v, t]) => h("option", { value: v }, t))); tema.value = E.ajustes.tema;
  const guardarLista = con(async () => { E.ini.mi_lista = await api("guardar_mi_lista", { palabras: lista.value.split("\n") }); avisar("Lista guardada"); }), lista = h("textarea", { id: "milista", class: "fld", rows: 4, spellcheck: "false", onchange: guardarLista }); lista.value = E.ini.mi_lista.join("\n");
  return [h("h1", {}, "Ajustes"),
    h("section", { class: "card", "aria-label": "Carpetas seguras" }, h("div", { class: "row" }, h("h2", {}, "Carpetas seguras")), h("div", { class: "row" }, h("div", { style: "flex:1 1 280px" }, h("label", { for: "cierre" }, "Cierre automático por inactividad"), h("p", { class: "mu pq" }, nunca ? "Menos seguro: solo pide la contraseña al reiniciar el equipo o salir de la app. Al cerrar la ventana, se minimiza." : "Al pasar ese tiempo, pedirá la contraseña otra vez.")), cierre),
      casilla("cerrar_al_terminar", "Cerrar al guardar las copias", "Cuando no quede ningún documento por guardar"), casilla("cerrar_al_bloquear", "Cerrar al bloquear o suspender el equipo", nunca ? "No se aplica con «Nunca»" : null, nunca)),
    h("section", { class: "card", "aria-label": "General" }, h("div", { class: "row" }, h("h2", {}, "General")), h("div", { class: "row" }, h("div", { style: "flex:1 1 280px" }, h("label", { for: "paisAj" }, "País de los documentos"), h("p", { class: "mu pq" }, "Andorra incluye también los datos españoles.")), elegirPais("paisAj")), h("div", { class: "row" }, h("label", { for: "tema" }, "Apariencia"), tema), casilla("recordar_destino", "Recordar la última ubicación de guardado"), casilla("quitar_imagenes", "Quitar imágenes de las copias", "Logos, firmas, fotos y códigos QR")),
    h("section", { class: "card pad col" }, h("div", {}, h("h2", {}, "Qué se oculta por defecto"), h("p", { class: "mu" }, "Todo se detecta. Aquí eliges qué sale ya marcado para ocultar.")), h("div", { class: "fila", style: "gap:4px 22px" }, E.ini.categorias.map((c) => h("label", { class: "op" }, h("input", { type: "checkbox", checked: c.activa, onchange: (e) => { c.activa = e.target.checked; g({ categorias: Object.fromEntries(E.ini.categorias.map((x) => [x.id, x.activa])) })(); } }), c.nombre)))),
    h("section", { class: "card pad col" }, h("div", {}, h("label", { for: "milista" }, h("h2", {}, "Mi lista")), h("p", { class: "mu" }, "Palabras que siempre se ocultan, una por línea. Aquí se añade también lo que ocultas a mano al revisar. Borra lo que ya no quieras. Se guarda sola y cifrada.")), lista),
    h("section", { class: "card pad col" }, h("div", {}, h("h2", {}, "Tabla de etiquetas"), h("p", { class: "mu" }, "Une cada etiqueta, como [PERSONA_1], con su dato real. Se guarda cifrada en este equipo.")), h("div", {}, btn("Borrar la tabla…", con(async () => { if (await dialogo("¿Borrar la tabla de etiquetas?", h("p", {}, "No podrás recuperar los datos reales de las copias que ya has hecho."), { aceptar: "Borrar", peligro: true })) { await api("borrar_equivalencias"); avisar("Tabla borrada"); } }), "pel"))),
    h("section", { class: "card pad col" }, h("div", {}, h("h2", {}, "Acerca de"), h("p", { class: "mu" }, `preservatIAs ${E.ini.version}. Software libre con licencia AGPL 3.0, sin garantía. Puedes usarlo, estudiarlo, cambiarlo y compartirlo.`)),
      h("div", { class: "fila" }, btn("Ver el código y las novedades", con(() => api("web_codigo")))), h("p", { class: "mu pq" }, "Se abre en tu navegador. La app solo se conecta a internet si buscas o instalas una actualización en «Actualizaciones»."))];
};

/* ---------- arranque ---------- */
document.addEventListener("keydown", (e) => {
  if ((E.ini?.mac ? e.metaKey : e.ctrlKey) && !e.altKey && !e.shiftKey && e.key.toLowerCase() === "f") { e.preventDefault(); abrirBuscador(); }
});
document.addEventListener("dragover", (e) => e.preventDefault()); document.addEventListener("drop", (e) => e.preventDefault());
let ultima = 0; ["pointerdown", "keydown", "wheel"].forEach((x) => document.addEventListener(x, () => { if (E.ini && Date.now() - ultima > 15000) { ultima = Date.now(); api("actividad").catch(() => {}); } }, { passive: true }));
async function arrancar() {
  if (E.ini) return; E.ini = await api("inicio"); E.ajustes = E.ini.ajustes; E.bovedas = E.ini.bovedas; document.documentElement.dataset.tema = E.ajustes.tema;
  await ir("anonimizar", false); if (E.ini.aviso) alerta(new Error(E.ini.aviso)); setInterval(() => refrescar().catch(() => {}), 3000); setTimeout(saludar, 1000);
}
if (window.pywebview?.api) arrancar(); else window.addEventListener("pywebviewready", arrancar);
if (window.puentePruebas) arrancar();
document.addEventListener("keydown", (e) => { if (e.key === "Escape") callar(); if (e.key === "Escape") document.querySelectorAll("details.filtros[open]").forEach((x) => { x.open = false; }); });
document.addEventListener("pointerdown", (e) => document.querySelectorAll("details.filtros[open]").forEach((x) => { if (!x.contains(e.target)) x.open = false; }));
