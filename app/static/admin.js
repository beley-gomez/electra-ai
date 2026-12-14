(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
  const date = (v) => new Date(v).toLocaleDateString("es", { day: "2-digit", month: "short", year: "numeric" });
  let token = localStorage.getItem("electra_admin_token");
  let current = "stats";

  const ORDER_STATUS = { "Preparing for Shipment": "En preparación", Shipped: "Enviado", Delivered: "Entregado", Cancelled: "Cancelado" };
  const BADGE = { "Preparing for Shipment": "warn", Shipped: "neutral", Delivered: "ok", Cancelled: "bad", Abierta: "warn", "En curso": "neutral", Resuelta: "ok" };
  const TOOL_LABEL = {
    search_products: "Buscar productos", get_order_status: "Estado de un pedido", list_my_orders: "Listar pedidos",
    search_knowledge_base: "Consultar políticas", request_human_agent: "Pedir atención humana", list_my_tickets: "Ver solicitudes",
  };

  /* ---------- Utilidades ---------- */
  // Todo el texto se inserta como nodos de texto: el contenido de clientes nunca se interpreta como HTML.
  function el(tag, attrs = {}, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "class") node.className = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v === true ? "" : v);
    }
    for (const kid of kids.flat()) if (kid !== null && kid !== undefined && kid !== false) node.append(kid instanceof Node ? kid : String(kid));
    return node;
  }

  async function api(path, { method = "GET", body } = {}) {
    const headers = { "content-type": "application/json" };
    if (token) headers.authorization = `Bearer ${token}`;
    const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
    if (res.status === 204) return null;
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 401 && path !== "/auth/login") showLogin("La sesión terminó. Vuelve a entrar.");
      throw new Error(Array.isArray(data.detail) ? "Revisa los datos ingresados." : data.detail || `Error ${res.status}`);
    }
    return data;
  }

  function say(text, isError = false) {
    $("status").textContent = text;
    $("status").classList.toggle("error", isError);
  }

  const badge = (value, label) => el("span", { class: `badge ${BADGE[value] || "neutral"}` }, label || value);
  const two = (main, sub) => el("td", {}, main, el("span", { class: "sub" }, sub));
  const td = (content, cls) => el("td", { class: cls }, content);
  const action = (label, onclick, cls = "") => el("button", { type: "button", class: `small ${cls}`, onclick }, label);

  function table(headers, rows, emptyText) {
    if (!rows.length) return el("div", { class: "empty" }, emptyText);
    // En móvil cada fila se apila; la etiqueta de cada celda sale de la cabecera.
    for (const row of rows) [...row.children].forEach((cell, i) => cell.setAttribute("data-label", headers[i]));
    return el("div", { class: "table-wrap" },
      el("table", {}, el("thead", {}, el("tr", {}, headers.map((h) => el("th", { scope: "col" }, h)))), el("tbody", {}, rows)));
  }

  /* ---------- Diálogos ---------- */
  function openDialog(title, content) {
    $("dialog-title").textContent = title;
    $("dialog-body").replaceChildren(content);
    if (!$("dialog").open) $("dialog").showModal();
  }
  const closeDialog = () => $("dialog").close();

  // fields: {name, label, type: text|number|textarea|select|checkbox|email, value, options, required}
  function openForm(title, fields, submitLabel, onSubmit) {
    const inputs = {};
    const error = el("p", { class: "form-error", role: "alert" });
    const rows = fields.map((f) => {
      let input;
      if (f.type === "textarea") input = el("textarea", { name: f.name, required: f.required });
      else if (f.type === "select") input = el("select", { name: f.name }, f.options.map(([v, l]) => el("option", { value: v }, l)));
      else input = el("input", { name: f.name, type: f.type || "text", required: f.required, step: f.step, min: f.min });
      if (f.type === "checkbox") input.checked = f.value !== false;
      else if (f.value !== undefined) input.value = f.value;
      inputs[f.name] = input;
      return f.type === "checkbox" ? el("label", { class: "check" }, input, f.label) : el("label", {}, f.label, input);
    });
    const submit = el("button", { type: "submit", class: "primary" }, submitLabel);
    const form = el("form", {}, rows, error, submit);
    form.addEventListener("submit", async (e) => {
      e.preventDefault();
      if (!form.reportValidity()) return;
      const values = {};
      for (const f of fields) {
        const i = inputs[f.name];
        values[f.name] = f.type === "checkbox" ? i.checked : f.type === "number" ? Number(i.value) : i.value.trim();
      }
      submit.disabled = true;
      error.textContent = "";
      try {
        const message = await onSubmit(values);
        closeDialog();
        await show(current);
        say(message || "Cambios guardados.");
      } catch (err) {
        error.textContent = err.message;
      } finally {
        submit.disabled = false;
      }
    });
    openDialog(title, form);
  }

  /* ---------- Vistas ---------- */
  function bars(entries) {
    if (!entries.length) return el("p", {}, "Todavía no hay datos.");
    const max = Math.max(...entries.map(([, v]) => v), 1);
    return el("div", { class: "bars" }, entries.flatMap(([label, value]) => [
      el("span", {}, label),
      el("div", { class: "track", title: `${label}: ${value}` }, el("div", { class: "fill", style: value ? `width:${(100 * value) / max}%` : "display:none" })),
      el("span", { class: "value" }, value),
    ]));
  }

  async function statsView() {
    const s = await api("/api/admin/stats");
    const kpi = (label, value) => el("div", { class: "kpi" }, el("span", {}, label), el("strong", {}, value));
    return el("div", {},
      el("div", { class: "kpis" },
        kpi("Ventas (sin cancelados)", money.format(s.revenue)), kpi("Pedidos", s.orders), kpi("Clientes", s.customers),
        kpi("Solicitudes por resolver", s.open_tickets), kpi("Preguntas al agente", s.questions),
        kpi(`Satisfacción (${s.ratings} valoraciones)`, s.satisfaction === null ? "Sin datos" : `${s.satisfaction}%`)),
      el("div", { class: "panels" },
        el("section", { class: "panel" }, el("h2", {}, "Pedidos por estado"),
          bars(Object.entries(s.orders_by_status).map(([k, v]) => [ORDER_STATUS[k] || k, v]))),
        el("section", { class: "panel" }, el("h2", {}, "Qué le piden al agente"),
          bars(Object.entries(s.tool_usage).map(([k, v]) => [TOOL_LABEL[k] || k, v]))),
        el("section", { class: "panel" }, el("h2", {}, "Poco stock"),
          s.low_stock.length ? bars(s.low_stock.map((p) => [p.name, p.stock])) : el("p", {}, "Todos los productos tienen stock suficiente."))));
  }

  function filterSelect(options, selected, onChange) {
    const select = el("select", { "aria-label": "Filtrar por estado", onchange: (e) => onChange(e.target.value) },
      el("option", { value: "" }, "Todos los estados"), options.map(([v, l]) => el("option", { value: v }, l)));
    select.value = selected;
    return select;
  }

  const filters = { orders: "", tickets: "" };

  async function ordersView() {
    const rows = await api(`/api/admin/orders${filters.orders ? `?status=${encodeURIComponent(filters.orders)}` : ""}`);
    $("actions").replaceChildren(
      filterSelect(Object.entries(ORDER_STATUS), filters.orders, (v) => { filters.orders = v; show("orders"); }),
      el("button", { class: "primary", type: "button", onclick: newOrder }, "Crear pedido"));
    return table(["Seguimiento", "Cliente", "Producto", "Total", "Estado", "Entrega", ""], rows.map((o) =>
      el("tr", {}, two(o.tracking_number, date(o.created_at)), two(o.customer, o.email), td(o.product), td(money.format(o.total), "num"),
        td(badge(o.status, ORDER_STATUS[o.status])), td(o.eta || "Sin fecha"), td(action("Editar", () => editOrder(o)), "actions"))),
      "No hay pedidos con este filtro.");
  }

  async function newOrder() {
    const products = (await api("/api/admin/products")).filter((p) => p.active && p.stock > 0);
    openForm("Crear pedido", [
      { name: "email", label: "Correo del cliente", type: "email", required: true },
      { name: "product_id", label: "Producto", type: "select", options: products.map((p) => [p.id, `${p.name} (${money.format(p.price)}, ${p.stock} en stock)`]) },
      { name: "eta", label: "Entrega estimada" },
    ], "Crear pedido", async (v) => {
      const o = await api("/api/admin/orders", { method: "POST", body: { ...v, product_id: Number(v.product_id) } });
      return `Pedido creado con seguimiento ${o.tracking_number}.`;
    });
  }

  function editOrder(o) {
    openForm(`Pedido ${o.tracking_number}`, [
      { name: "status", label: "Estado", type: "select", options: Object.entries(ORDER_STATUS), value: o.status },
      { name: "eta", label: "Entrega estimada", value: o.eta },
    ], "Guardar cambios", async (v) => { await api(`/api/admin/orders/${o.id}`, { method: "PATCH", body: v }); });
  }

  async function productsView() {
    const rows = await api("/api/admin/products");
    $("actions").replaceChildren(el("button", { class: "primary", type: "button", onclick: () => editProduct() }, "Añadir producto"));
    return table(["Producto", "Precio", "Stock", "Visibilidad", ""], rows.map((p) =>
      el("tr", {}, two(p.name, p.category), td(money.format(p.price), "num"), td(p.stock, "num"),
        td(el("span", { class: `badge ${p.active ? "ok" : "neutral"}` }, p.active ? "Publicado" : "Oculto")),
        td(action("Editar", () => editProduct(p)), "actions"))),
      "Aún no hay productos. Añade el primero.");
  }

  function editProduct(p) {
    openForm(p ? "Editar producto" : "Añadir producto", [
      { name: "name", label: "Nombre", value: p?.name, required: true },
      { name: "category", label: "Categoría", value: p?.category, required: true },
      { name: "description", label: "Descripción", type: "textarea", value: p?.description },
      { name: "price", label: "Precio (USD)", type: "number", step: "0.01", min: "0.01", value: p?.price, required: true },
      { name: "stock", label: "Stock", type: "number", step: "1", min: "0", value: p?.stock ?? 0, required: true },
      { name: "active", label: "Publicado en la tienda y visible para el agente", type: "checkbox", value: p ? p.active : true },
    ], p ? "Guardar cambios" : "Añadir producto", async (v) => {
      const saved = await api(p ? `/api/admin/products/${p.id}` : "/api/admin/products", { method: p ? "PUT" : "POST", body: v });
      return saved.indexed ? "Producto guardado." : "Producto guardado, pero sin indexar: por ahora solo se encontrará por texto exacto.";
    });
  }

  const TICKET_OPTIONS = [["Abierta", "Abierta"], ["En curso", "En curso"], ["Resuelta", "Resuelta"]];

  async function ticketsView() {
    const rows = await api(`/api/admin/tickets${filters.tickets ? `?status=${encodeURIComponent(filters.tickets)}` : ""}`);
    $("actions").replaceChildren(filterSelect(TICKET_OPTIONS, filters.tickets, (v) => { filters.tickets = v; show("tickets"); }));
    return table(["N.°", "Cliente", "Solicitud", "Estado", ""], rows.map((t) =>
      el("tr", {}, two(t.id, date(t.created_at)), two(t.customer, t.email),
        el("td", { class: "wide" }, t.summary, t.response ? el("span", { class: "sub" }, `Respuesta: ${t.response}`) : null),
        td(badge(t.status)), td(action("Atender", () => editTicket(t)), "actions"))),
      "No hay solicitudes con este filtro.");
  }

  function editTicket(t) {
    openForm(`Solicitud ${t.id}`, [
      { name: "status", label: "Estado", type: "select", options: TICKET_OPTIONS, value: t.status },
      { name: "response", label: "Respuesta (el cliente la recibe si pregunta al agente)", type: "textarea", value: t.response },
    ], "Guardar respuesta", async (v) => { await api(`/api/admin/tickets/${t.id}`, { method: "PATCH", body: v }); });
  }

  async function kbView() {
    const rows = await api("/api/admin/kb");
    $("actions").replaceChildren(el("button", { class: "primary", type: "button", onclick: () => editDoc() }, "Añadir documento"));
    return table(["Título", "Contenido", ""], rows.map((d) =>
      el("tr", {}, td(d.title), td(d.content, "wide"),
        el("td", { class: "actions" }, action("Editar", () => editDoc(d)), " ", action("Eliminar", () => removeDoc(d), "danger")))),
      "La base de conocimiento está vacía: el agente no puede responder sobre políticas.");
  }

  function editDoc(d) {
    openForm(d ? "Editar documento" : "Añadir documento", [
      { name: "title", label: "Título", value: d?.title, required: true },
      { name: "content", label: "Contenido que leerá el agente", type: "textarea", value: d?.content, required: true },
    ], d ? "Guardar cambios" : "Añadir documento", async (v) => {
      await api(d ? `/api/admin/kb/${d.id}` : "/api/admin/kb", { method: d ? "PUT" : "POST", body: v });
    });
  }

  function removeDoc(d) {
    openForm(`Eliminar "${d.title}"`, [], "Eliminar documento", async () => {
      await api(`/api/admin/kb/${d.id}`, { method: "DELETE" });
      return "Documento eliminado.";
    });
  }

  async function customersView() {
    const rows = await api("/api/admin/customers");
    return table(["Cliente", "Alta", "Pedidos", "Solicitudes", "Preguntas"], rows.map((c) =>
      el("tr", {}, two(c.name, c.email), td(date(c.created_at)), td(c.orders, "num"), td(c.tickets, "num"), td(c.questions, "num"))),
      "Todavía no hay clientes registrados.");
  }

  async function conversationsView() {
    const rows = await api("/api/admin/conversations");
    return table(["Cliente", "Primera pregunta", "Mensajes", "Valoración", ""], rows.map((c) =>
      el("tr", {}, two(c.customer, date(c.last_at)), td(c.preview, "wide"), td(c.messages, "num"),
        td(c.positive || c.negative ? `${c.positive} útil, ${c.negative} no útil` : "Sin valorar"),
        td(action("Leer", () => readThread(c)), "actions"))),
      "Todavía no hay conversaciones.");
  }

  async function readThread(c) {
    try {
      const msgs = await api(`/api/admin/conversations/${c.user_id}/${encodeURIComponent(c.thread_id)}`);
      openDialog(`Conversación con ${c.customer}`, el("div", { class: "thread" }, msgs.map((m) => {
        const meta = [];
        if (m.tools.length) meta.push(`Consultó: ${m.tools.map((t) => TOOL_LABEL[t] || t).join(", ")}`);
        if (m.rating !== null) meta.push(m.rating ? "Valorada como útil" : "Valorada como no útil");
        return el("div", { class: `m ${m.role}` }, m.content, meta.length ? el("span", { class: "meta" }, meta.join(". ")) : null);
      })));
    } catch (e) { say(e.message, true); }
  }

  const VIEWS = {
    stats: ["Resumen", statsView], orders: ["Pedidos", ordersView], products: ["Productos", productsView],
    tickets: ["Solicitudes", ticketsView], kb: ["Conocimiento", kbView], customers: ["Clientes", customersView],
    conversations: ["Conversaciones", conversationsView],
  };

  async function show(name) {
    current = name;
    const [title, render] = VIEWS[name];
    $("title").textContent = title;
    $("actions").replaceChildren();
    $("nav").replaceChildren(...Object.entries(VIEWS).map(([key, [label]]) =>
      el("button", { type: "button", "aria-current": key === name ? "page" : false, onclick: () => show(key) }, label)));
    say("Cargando…");
    try {
      const node = await render();
      if (current !== name) return; // se cambió de sección mientras cargaba
      $("view").replaceChildren(node);
      say("");
    } catch (e) {
      $("view").replaceChildren();
      say(e.message, true);
    }
  }

  /* ---------- Sesión ---------- */
  function showLogin(message = "") {
    token = null;
    localStorage.removeItem("electra_admin_token");
    if ($("dialog").open) closeDialog();
    $("app").hidden = true;
    $("login").hidden = false;
    $("login-error").textContent = message;
  }

  async function enter() {
    const me = await api("/me");
    if (!me.is_admin) return showLogin("Esa cuenta no tiene permisos de administración.");
    $("login").hidden = true;
    $("app").hidden = false;
    await show("stats");
  }

  $("login-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("login-error").textContent = "";
    try {
      token = null;
      const r = await api("/auth/login", { method: "POST", body: { email: $("email").value.trim(), password: $("password").value } });
      token = r.access_token;
      localStorage.setItem("electra_admin_token", token);
      $("password").value = "";
      await enter();
    } catch (err) {
      $("login-error").textContent = err.message;
    }
  });
  $("logout").addEventListener("click", () => showLogin());
  $("dialog-close").addEventListener("click", closeDialog);

  if (token) enter().catch(() => showLogin());
  else showLogin();
})();
