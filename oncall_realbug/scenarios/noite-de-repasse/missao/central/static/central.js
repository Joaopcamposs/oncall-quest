// Busca o estado a cada 2 segundos e redesenha a página.
"use strict";

const byId = (id) => document.getElementById(id);
const number = (value, digits) => value.toFixed(digits).replace(".", ",");
let shown = 0;

function element(tag, text, className) {
  const node = document.createElement(tag);
  node.textContent = text;
  if (className) node.className = className;
  return node;
}

function drawMessages(messages) {
  const list = byId("messages");
  if (messages.length < shown) { list.replaceChildren(); shown = 0; }
  const atBottom = list.scrollHeight - list.scrollTop - list.clientHeight < 40;
  for (const message of messages.slice(shown)) {
    const item = document.createElement("li");
    item.append(element("span", message.who, "who"), element("span", message.clock, "when"), element("p", message.text));
    list.append(item);
  }
  if (messages.length > shown && atBottom) list.scrollTop = list.scrollHeight;
  shown = messages.length;
}

function drawRoutes(routes, limit) {
  byId("routes").replaceChildren(...routes.map((route) => {
    const row = document.createElement("tr");
    const idle = route.count === 0;
    row.append(
      element("td", route.route),
      element("td", number(route.rps, 1)),
      element("td", idle ? "-" : `${number(route.error_rate * 100, 1)}%`, route.error_rate >= 0.01 ? "high" : ""),
      element("td", idle ? "-" : `${number(route.p95, 2)} s`, route.p95 >= limit ? "high" : ""),
    );
    return row;
  }));
}

function drawChart(id, values, floor) {
  const top = Math.max(floor, ...values);
  const line = document.createElementNS("http://www.w3.org/2000/svg", "polyline");
  const step = 300 / Math.max(1, 119);
  const start = 300 - step * (values.length - 1);
  line.setAttribute("points", values.map((v, i) => `${start + i * step},${57 - (v / top) * 52}`).join(" "));
  byId(id).replaceChildren(line);
}

function drawCards(cards) {
  byId("cards").replaceChildren(...cards.map((card) => {
    const box = document.createElement("div");
    const value = element("dd", card.value);
    value.append(element("small", card.note));
    box.append(element("dt", card.label), value);
    return box;
  }));
}

function notice(text) {
  const box = byId("notice");
  box.hidden = !text;
  box.textContent = text;
}

async function refresh() {
  try {
    const state = await (await fetch("/api/state", { cache: "no-store" })).json();
    byId("title").textContent = state.title;
    document.title = state.title;
    byId("clock").textContent = state.clock;
    notice(state.paused ? "Verificação em andamento: os clientes estão em pausa e só o verificador usa o sistema." : "");
    drawMessages(state.messages);
    drawRoutes(state.routes, state.p95_limit);
    byId("board-title").textContent = state.board_title;
    const last = state.history.at(-1);
    byId("now-errors").textContent = last ? number(last.errors, 1) : "";
    byId("now-p95").textContent = last ? number(last.p95, 2) : "";
    drawChart("chart-errors", state.history.map((h) => h.errors), 10);
    drawChart("chart-p95", state.history.map((h) => h.p95), 5);
    drawCards(state.cards);
  } catch {
    notice("A central não respondeu. Ela volta sozinha quando o serviço subir.");
  }
  setTimeout(refresh, 2000);
}

refresh();
