(() => {
  "use strict";

  const $ = (id) => document.getElementById(id);
  const money = new Intl.NumberFormat("en-US", { style: "currency", currency: "USD" });
  const state = {
    token: localStorage.getItem("electra_token"),
    thread: localStorage.getItem("electra_thread") || "web",
    products: [],
    category: "Todas",
    mode: "login",
    busy: false,
  };

  /* ---------- API ---------- */
  async function api(path, { method = "GET", body } = {}) {
    const headers = { "content-type": "application/json" };
    if (state.token) headers.authorization = `Bearer ${state.token}`;
    const res = await fetch(path, { method, headers, body: body ? JSON.stringify(body) : undefined });
    const data = await res.json().catch(() => ({}));
    if (!res.ok) {
      if (res.status === 401 && state.token && path !== "/auth/login") logout();
      const detail = Array.isArray(data.detail) ? "Revisa los datos ingresados." : data.detail;
      throw new Error(detail || `Error ${res.status}`);
    }
    return data;
  }

  /* ---------- Iconos de producto (SVG en línea) ---------- */
  const ICONS = {
    headphones: '<path d="M10 29v-5a14 14 0 0 1 28 0v5"/><rect x="8" y="28" width="8" height="12" rx="2"/><rect x="32" y="28" width="8" height="12" rx="2"/>',
    webcam: '<circle cx="24" cy="20" r="11"/><circle cx="24" cy="20" r="4.5"/><path d="M24 31v7M16 38h16"/>',
    security: '<rect x="7" y="13" width="28" height="15" rx="3"/><circle cx="21" cy="20.5" r="4"/><path d="M35 20h5v14M14 28v7h8"/>',
    laptop: '<rect x="10" y="12" width="28" height="19" rx="2"/><path d="M5 37h38"/>',
    controller: '<path d="M14 18h20a8 8 0 0 1 8 8l1 7a4 4 0 0 1-7 2l-3-4H15l-3 4a4 4 0 0 1-7-2l1-7a8 8 0 0 1 8-8z"/><path d="M16 23v6M13 26h6"/><circle cx="32" cy="24" r="1"/><circle cx="35.5" cy="28" r="1"/>',
  };
  function iconFor(p) {
    const n = p.name.toLowerCase();
    if (n.includes("control") || n.includes("mando")) return "controller";
    if (n.includes("audífono") || n.includes("auricular")) return "headphones";
    if (n.includes("seguridad")) return "security";
    if (n.includes("cámara") || n.includes("webcam")) return "webcam";
    return "laptop";
  }

  /* ---------- Tienda ---------- */
  function el(tag, attrs = {}, ...kids) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs)) {
      if (k === "class") node.className = v;
      else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
      else node.setAttribute(k, v);
    }
    for (const kid of kids.flat()) node.append(kid instanceof Node ? kid : document.createTextNode(kid ?? ""));
    return node;
  }

  function svg(inner, cls) {
    const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
    s.setAttribute("viewBox", "0 0 48 48");
    s.setAttribute("aria-hidden", "true");
    if (cls) s.setAttribute("class", cls);
    s.innerHTML = inner; // contenido estático definido arriba, no viene del usuario
    return s;
  }

  // Sin tildes ni mayúsculas: "camara" encuentra "Cámara".
  const fold = (t) => t.normalize("NFD").replace(/\p{Diacritic}/gu, "").toLowerCase();

  function renderStore() {
    const q = fold($("q").value.trim());
    const cats = ["Todas", ...new Set(state.products.map((p) => p.category))];
    $("cats").replaceChildren(
      ...cats.map((c) =>
        el("button", { type: "button", "aria-pressed": String(c === state.category), onclick: () => { state.category = c; renderStore(); } }, c)
      )
    );
    const list = state.products.filter(
      (p) => (state.category === "Todas" || p.category === state.category) && (!q || fold(`${p.name} ${p.description}`).includes(q))
    );
    $("grid").replaceChildren(
      ...(list.length
        ? list.map((p) =>
            el("li", { class: "tile" },
              el("div", { class: "art" }, svg(ICONS[iconFor(p)])),
              el("h3", {}, p.name),
              el("span", { class: "cat" }, p.category),
              el("span", { class: "price" }, money.format(p.price)),
              el("span", { class: "stock" + (p.in_stock ? "" : " out") }, p.in_stock ? "En stock" : "Agotado"),
              el("button", { class: "ask", type: "button", onclick: () => askAbout(p) }, "Preguntar al agente")
            )
          )
        : [el("li", { class: "empty" }, "No hay productos que coincidan. Prueba con otra búsqueda o categoría.")])
    );
  }

  function askAbout(p) {
    openChat();
    if (!state.token) { $("demo").focus(); return; }
    send(`¿Tienen stock de ${p.name} y cuánto cuesta?`);
  }

  /* ---------- Chat: render ---------- */
  const log = $("log");
  const scrollDown = () => (log.scrollTop = log.scrollHeight);

  // Texto del agente: párrafos y **negritas** sin usar innerHTML.
  function richText(text) {
    const frag = document.createDocumentFragment();
    for (const para of String(text).split(/\n{2,}/)) {
      const p = document.createElement("p");
      para.split("\n").forEach((line, i) => {
        if (i) p.append(document.createElement("br"));
        line.split(/(\*\*[^*]+\*\*)/).forEach((part) => {
          if (part.startsWith("**") && part.endsWith("**") && part.length > 4) p.append(el("strong", {}, part.slice(2, -2)));
          else p.append(part);
        });
      });
      frag.append(p);
    }
    return frag;
  }

  function badgeFor(status, label) {
    const s = status.toLowerCase();
    const kind = s.includes("deliver") || s.includes("entreg") ? "ok" : s.includes("prepar") || s.includes("ship") || s.includes("transit") ? "warn" : "neutral";
    return el("span", { class: `badge ${kind}` }, label || status);
  }

  function orderReceipt(o) {
    return el("div", { class: "receipt" },
      el("div", { class: "top" }, el("span", {}, "Pedido consultado"), badgeFor(o.status, o.status_label)),
      el("h4", {}, o.product),
      el("dl", {},
        el("dt", {}, "Seguimiento"), el("dd", {}, o.tracking_number),
        el("dt", {}, "Total"), el("dd", {}, money.format(o.total)),
        el("dt", {}, "Entrega"), el("dd", {}, o.eta || "Sin fecha")
      )
    );
  }

  function ticketReceipt(t) {
    return el("div", { class: "receipt" },
      el("div", { class: "top" }, el("span", {}, "Solicitud registrada"), el("span", { class: "badge warn" }, t.status)),
      el("h4", {}, `Solicitud n.° ${t.ticket_id}`),
      el("dl", {}, el("dt", {}, "Resumen"), el("dd", {}, t.summary))
    );
  }

  function productReceipt(items) {
    return el("div", { class: "receipt" },
      el("div", { class: "top" }, el("span", {}, "Catálogo consultado")),
      el("ul", {}, items.map((p) => el("li", {}, el("span", {}, `${p.name}${p.in_stock ? "" : " (agotado)"}`), el("span", {}, money.format(p.price)))))
    );
  }

  function eventNodes(events) {
    const out = [];
    for (const ev of events || []) {
      const d = ev.data;
      if (ev.tool === "get_order_status" && d && d.order_id) out.push(orderReceipt(d));
      else if (ev.tool === "list_my_orders" && Array.isArray(d)) d.forEach((o) => out.push(orderReceipt(o)));
      else if (ev.tool === "search_products" && Array.isArray(d)) out.push(productReceipt(d));
      else if (ev.tool === "request_human_agent" && d && d.ticket_id) out.push(ticketReceipt(d));
      else if (ev.tool === "search_knowledge_base" && d && d.sources && d.sources.length)
        out.push(el("div", { class: "sources" }, `Fuente: ${d.sources.join(", ")}`));
    }
    return out;
  }

  const THUMB_UP = '<path d="M7 11v9H4v-9zM7 11l4-8a2 2 0 0 1 2 2v4h5.5a2 2 0 0 1 2 2.3l-1.2 6A2 2 0 0 1 17.3 20H7"/>';
  const THUMB_DOWN = '<path d="M7 13V4H4v9zM7 13l4 8a2 2 0 0 0 2-2v-4h5.5a2 2 0 0 0 2-2.3l-1.2-6A2 2 0 0 0 17.3 4H7"/>';

  function ratingRow(messageId) {
    const row = el("div", { class: "rate" }, el("span", {}, "¿Te ayudó?"));
    const mk = (helpful, label, icon) => {
      const b = el("button", { type: "button", "aria-label": label, "aria-pressed": "false" });
      const s = document.createElementNS("http://www.w3.org/2000/svg", "svg");
      s.setAttribute("viewBox", "0 0 24 24"); s.setAttribute("aria-hidden", "true"); s.innerHTML = icon;
      b.append(s);
      b.addEventListener("click", async () => {
        row.querySelectorAll("button").forEach((x) => (x.disabled = true));
        b.setAttribute("aria-pressed", "true");
        try {
          await api("/feedback", { method: "POST", body: { message_id: messageId, helpful } });
          row.firstChild.textContent = "Gracias por tu opinión.";
        } catch (e) {
          row.querySelectorAll("button").forEach((x) => (x.disabled = false));
          b.setAttribute("aria-pressed", "false");
          row.firstChild.textContent = "No se pudo enviar tu opinión. Intenta de nuevo.";
        }
      });
      return b;
    };
    row.append(mk(true, "Sí, me ayudó", THUMB_UP), mk(false, "No me ayudó", THUMB_DOWN));
    return row;
  }

  function addUser(text) { log.append(el("div", { class: "msg user" }, text)); scrollDown(); }
  function addNote(text) { log.append(el("div", { class: "msg note", role: "alert" }, text)); scrollDown(); }
  function addAgent(text, { events = [], messageId = null } = {}) {
    const turn = el("div", { class: "turn" }, ...eventNodes(events), el("div", { class: "msg agent" }, richText(text)));
    if (messageId) turn.append(ratingRow(messageId));
    log.append(turn);
    scrollDown();
  }

  /* ---------- Chat: flujo ---------- */
  const SUGGESTIONS = [
    "¿Dónde está mi pedido 5359139619113?",
    "¿Cuántos días tengo para devolver un producto?",
    "¿Tienen audífonos por menos de 100 dólares?",
  ];

  function showChips(show) {
    const box = $("chips");
    box.hidden = !show;
    if (show) box.replaceChildren(...SUGGESTIONS.map((s) => el("button", { type: "button", onclick: () => send(s) }, s)));
  }

  function setLoggedIn(user) {
    $("gate").hidden = true;
    for (const id of ["log", "composer", "new"]) $(id).hidden = false;
    $("who").textContent = `Conectado como ${user.name}`;
    $("msg").focus({ preventScroll: true });
  }

  function logout() {
    state.token = null;
    localStorage.removeItem("electra_token");
    $("gate").hidden = false;
    for (const id of ["log", "composer", "new", "chips"]) $(id).hidden = true;
    log.replaceChildren();
    $("who").textContent = "Atención al cliente";
  }

  async function startSession(user) {
    setLoggedIn(user);
    log.replaceChildren();
    state.busy = true; // no enviar hasta que el historial esté en pantalla
    const hist = await api(`/chat/history?thread_id=${encodeURIComponent(state.thread)}`).catch(() => []);
    state.busy = false;
    if (hist.length) {
      hist.forEach((m) => (m.role === "user" ? addUser(m.content) : addAgent(m.content, { events: m.tools })));
      showChips(false);
    } else {
      addAgent(`Hola ${user.name}, soy ElectraAI. Puedo revisar tus pedidos, buscar productos y explicarte las políticas de la tienda. ¿En qué te ayudo?`);
      showChips(true);
    }
  }

  // Lee la respuesta línea a línea (un JSON por línea) a medida que llega.
  async function streamChat(body, onEvent) {
    const res = await fetch("/chat/stream", {
      method: "POST",
      headers: { "content-type": "application/json", authorization: `Bearer ${state.token}` },
      body: JSON.stringify(body),
    });
    if (!res.ok) {
      if (res.status === 401) logout();
      const data = await res.json().catch(() => ({}));
      throw new Error(typeof data.detail === "string" ? data.detail : `Error ${res.status}`);
    }
    const reader = res.body.getReader();
    const decoder = new TextDecoder();
    let buffer = "";
    for (;;) {
      const { value, done } = await reader.read();
      buffer += done ? decoder.decode() : decoder.decode(value, { stream: true });
      const lines = buffer.split("\n");
      buffer = lines.pop();
      lines.filter(Boolean).forEach((line) => onEvent(JSON.parse(line)));
      if (done) return;
    }
  }

  async function send(text) {
    text = text.trim();
    if (!text || state.busy) return;
    state.busy = true;
    $("send").disabled = true;
    showChips(false);
    addUser(text);
    $("msg").value = "";
    autosize();
    const pending = el("div", { class: "msg pending" }, el("span", { class: "dot" }), "ElectraAI está consultando…");
    const turn = el("div", { class: "turn" }, pending);
    log.append(turn);
    scrollDown();
    let bubble = null, partial = "", finished = false;
    const write = (content) => {
      if (!bubble) { bubble = el("div", { class: "msg agent" }); turn.append(bubble); }
      bubble.replaceChildren(richText(content));
    };
    try {
      await streamChat({ message: text, thread_id: state.thread }, (ev) => {
        if (ev.type === "tool") eventNodes([ev]).forEach((n) => turn.insertBefore(n, bubble || pending));
        else if (ev.type === "token") { pending.remove(); partial += ev.text; write(partial); }
        else if (ev.type === "reset") { partial = ""; bubble?.remove(); bubble = null; turn.append(pending); }
        else if (ev.type === "done") { finished = true; pending.remove(); write(ev.reply); turn.append(ratingRow(ev.message_id)); }
        else if (ev.type === "error") throw new Error(ev.detail);
        scrollDown();
      });
      if (!finished) throw new Error("La respuesta se cortó. Intenta de nuevo.");
    } catch (e) {
      pending.remove();
      bubble?.remove();
      if (!turn.childElementCount) turn.remove();
      addNote(e.message);
    } finally {
      state.busy = false;
      $("send").disabled = false;
      $("msg").focus({ preventScroll: true });
    }
  }

  function autosize() {
    const t = $("msg");
    t.style.height = "auto";
    t.style.height = Math.min(t.scrollHeight, 140) + "px";
  }

  /* ---------- Autenticación ---------- */
  async function authenticate(email, password, name) {
    const path = state.mode === "login" ? "/auth/login" : "/auth/register";
    const body = state.mode === "login" ? { email, password } : { email, password, name };
    const { access_token } = await api(path, { method: "POST", body });
    state.token = access_token;
    localStorage.setItem("electra_token", access_token);
    await startSession(await api("/me"));
  }

  function setMode(mode) {
    state.mode = mode;
    const reg = mode === "register";
    $("name-row").hidden = !reg;
    $("auth-submit").textContent = reg ? "Crear cuenta" : "Entrar";
    $("auth-toggle").textContent = reg ? "Ya tengo una cuenta" : "Crear una cuenta";
    $("password").autocomplete = reg ? "new-password" : "current-password";
    $("auth-error").textContent = "";
  }

  /* ---------- Chat móvil ---------- */
  function openChat() { document.body.classList.add("chat-open"); }
  function closeChat() { document.body.classList.remove("chat-open"); }

  /* ---------- Eventos ---------- */
  $("q").addEventListener("input", renderStore);
  $("open-chat").addEventListener("click", openChat);
  $("close").addEventListener("click", closeChat);
  $("auth-toggle").addEventListener("click", () => setMode(state.mode === "login" ? "register" : "login"));

  $("demo").addEventListener("click", async () => {
    setMode("login");
    try { await authenticate("demo@electra.ai", "demo12345"); }
    catch (e) { $("auth-error").textContent = e.message; }
  });

  $("auth-form").addEventListener("submit", async (e) => {
    e.preventDefault();
    $("auth-error").textContent = "";
    const email = $("email").value.trim(), password = $("password").value, name = $("name").value.trim();
    if (!email || !password || (state.mode === "register" && !name)) {
      $("auth-error").textContent = "Completa todos los campos.";
      return;
    }
    try { await authenticate(email, password, name); }
    catch (err) { $("auth-error").textContent = err.message; }
  });

  $("composer").addEventListener("submit", (e) => { e.preventDefault(); send($("msg").value); });
  $("msg").addEventListener("input", autosize);
  $("msg").addEventListener("keydown", (e) => {
    if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); send($("msg").value); }
  });
  $("new").addEventListener("click", async () => {
    state.thread = "web-" + Date.now().toString(36);
    localStorage.setItem("electra_thread", state.thread);
    await startSession(await api("/me"));
  });
  document.addEventListener("keydown", (e) => { if (e.key === "Escape") closeChat(); });

  /* ---------- Arranque ---------- */
  (async function init() {
    try {
      state.products = await api("/products");
    } catch {
      $("grid").replaceChildren(el("li", { class: "empty" }, "No se pudo cargar el catálogo. Recarga la página."));
    }
    renderStore();
    if (state.token) {
      try { await startSession(await api("/me")); } catch { logout(); }
    }
  })();
})();
