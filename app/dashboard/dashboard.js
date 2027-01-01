"use strict";

const byId = id => document.getElementById(id);
const offline = location.protocol === "file:";
const demo = offline || location.hash === "#demo";
let services = [];
let recovered = false;
let failingOnly = false;
let selected = 0;

function element(tag, text, className) {
  const node = document.createElement(tag);
  if (text != null) node.textContent = text;
  if (className) node.className = className;
  return node;
}

const millis = value => Number.isFinite(value) ? Math.round(value) + " ms" : "—";
const percent = checks => checks.length
  ? +(100 * checks.filter(c => c.healthy).length / checks.length).toFixed(1) + "%"
  : "—";
const time = check => new Date(check.checked_at).toISOString().slice(11, 19);
const state = check => !check ? "blank" : check.healthy ? "good" : "bad";

// Fixed, illustrative checks. This branch never contacts the API or writes to storage.
function sampleData(recovery) {
  const latency = [88,104,93,120,110,136,128,188,204,127,116,98,142,126,117,
    144,158,242,190,146,128,149,125,161,180,152,194,326,408,382,91];
  return ["Checkout API", "Storefront", "Auth service", "Catalog API"].map((name, i) => {
    const checks = latency.map((ms, j) => {
      const failed = (i === 0 && [17,27,28,29].includes(j)) ||
        (i === 2 && [7,8].includes(j));
      return {
        checked_at: new Date(Date.UTC(2027, 0, 1, 9, j)).toISOString(),
        healthy: !failed,
        response_time_ms: i ? 26 + (j * 37 + 31 * i) % (60 + 14 * i) : ms,
        status_code: failed ? 503 : 200,
      };
    });
    return {name, checks: recovery ? checks.slice(1) : checks.slice(0, 30)};
  });
}

function renderChart() {
  const checks = services[byId("service").selectedIndex]?.checks || [];
  const times = checks.map(c => c.response_time_ms).filter(Number.isFinite).sort((a,b) => a-b);
  const plot = byId("plot");
  plot.replaceChildren();
  const timing = byId("timing");
  timing.replaceChildren();
  if (!times.length) {
    plot.append(element("p", demo ? "No samples" : "Run checks to collect the first reading."));
    return;
  }
  const p95 = times[Math.ceil(times.length * .95) - 1];
  timing.append(element("b", millis(checks.at(-1).response_time_ms)), "latest",
    element("span", "P95  " + millis(p95)));
  const width = plot.clientWidth;
  const left = 43, right = width - 12, bottom = 124, top = 9;
  const x = i => left + (right-left) * (checks.length === 1 ? .5 : i/(checks.length-1));
  const step = Math.max(1, 10 ** Math.floor(Math.log10(Math.max(1, times.at(-1) / 3))) / 2);
  const max = Math.max(3, Math.ceil(times.at(-1) / (3*step)) * 3*step);
  const y = value => bottom - value / max * (bottom-top);
  const svg = document.createElementNS("http://www.w3.org/2000/svg", "svg");
  svg.setAttribute("role", "img");
  svg.setAttribute("aria-label", "Response time by check, in milliseconds. Red points failed. Open the service for exact values.");
  // Only constant SVG markup. Service names and all dynamic labels use textContent.
  svg.innerHTML = '<defs><linearGradient id="fill" x2="0" y2="1">' +
    '<stop stop-color="#68b5ff" stop-opacity=".32"/><stop offset="1" stop-color="#68b5ff" stop-opacity=".01"/></linearGradient></defs>';
  function draw(tag, attrs, label) {
    const node = document.createElementNS(svg.namespaceURI, tag);
    for (const [name, value] of Object.entries(attrs)) node.setAttribute(name, value);
    if (label != null) node.textContent = label;
    svg.append(node);
    return node;
  }
  for (let j = 0; j <= 3; j++) {
    const v = max * j / 3;
    draw("line", {x1:left, x2:right, y1:y(v), y2:y(v), stroke:"#304052", "stroke-dasharray":"3 4"});
    draw("text", {x:0, y:y(v)+4}, v);
  }
  const n = Math.min(checks.length, width < 460 ? 3 : 6);
  for (let j = 0; j < n; j++) {
    const i = n === 1 ? 0 : Math.round(j * (checks.length - 1) / (n-1));
    draw("text", {x:x(i), y:146, "text-anchor": n > 1 && j === n-1 ? "end" : "middle"},
      time(checks[i]).slice(0,5));
  }
  // Space by check order. Missing durations leave a gap instead of a false zero.
  let segment = [];
  checks.forEach((c,i) => {
    if (Number.isFinite(c.response_time_ms)) segment.push([x(i), y(c.response_time_ms)]);
    if (!Number.isFinite(checks[i+1]?.response_time_ms) && segment.length) {
      const path = "M" + segment.join(" L");
      draw("path", {d:path + " V" + bottom + " H" + segment[0][0] + " Z", fill:"url(#fill)"});
      draw("path", {d:path, stroke:"#79b5ff", fill:"none", "stroke-width":2.5, "stroke-linejoin":"round"});
      segment = [];
    }
  });
  const tip = element("div", null, "tip");
  tip.hidden = true;
  plot.append(svg, tip);
  checks.forEach((c,i) => {
    if (!Number.isFinite(c.response_time_ms)) return;
    const cx = x(i), cy = y(c.response_time_ms);
    const radius = !c.healthy || i === checks.length-1 || checks.length < 3 ? 4.5 : 2;
    draw("circle", {cx, cy, r:radius, fill:c.healthy ? "#79b5ff" : "#ff8089",
      stroke:"#111923", "stroke-width":radius > 2 ? 2 : 0});
  });
  svg.onpointermove = event => {
    const pos = (event.clientX - svg.getBoundingClientRect().left - left) / (right-left);
    const i = Math.round(Math.min(1, Math.max(0, pos)) * (checks.length-1));
    const c = checks[i];
    tip.textContent = [time(c) + " UTC", millis(c.response_time_ms), c.status_code ?? "No response"].join(" · ");
    tip.hidden = false;
    tip.style.left = Math.max(0, Math.min(x(i)-75, width-tip.offsetWidth)) + "px";
  };
  svg.onpointerleave = () => { tip.hidden = true; };
}

function showHistory(service, index) {
  const dialog = document.querySelector("dialog");
  byId("name").textContent = service.name;
  const rows = [...service.checks].reverse().map(check => {
    const tr = element("tr");
    const stamp = new Date(check.checked_at).toISOString().slice(0,19).replace("T", " ");
    tr.append(element("td", stamp), element("td", check.healthy ? "Passed" : "Failed", state(check)),
      element("td", check.status_code ?? "—"), element("td", check.response_time_ms ?? "—"));
    return tr;
  });
  byId("history").replaceChildren(...rows);
  byId("focusChart").onclick = () => {
    dialog.close();
    byId("service").selectedIndex = index;
    byId("service").focus();
    renderChart();
  };
  dialog.showModal();
  dialog.scrollTop = 0;
}

function renderServices() {
  const list = byId("list");
  list.replaceChildren();
  byId("all").setAttribute("aria-pressed", !failingOnly);
  byId("failing").setAttribute("aria-pressed", failingOnly);
  services.forEach((service, index) => {
    const latest = service.checks.at(-1);
    if (failingOnly && (!latest || latest.healthy)) return;
    const row = element("button", null, "columns");
    const name = element("span", null, "name");
    name.innerHTML = '<svg aria-hidden="true" viewBox="0 0 24 24"><rect x="2" y="3" width="20" height="7" rx="2"/><rect x="2" y="14" width="20" height="7" rx="2"/><path d="M6 6.5h2m-2 11h2"/></svg>';
    name.append(element("b", service.name));
    const label = !latest ? "Pending" : latest.healthy ? "Healthy" : "Failing";
    const status = element("span", label, "status " + state(latest));
    status.prepend(element("i"));
    const bars = element("span", null, "bars");
    bars.setAttribute("aria-hidden", "true");
    for (let i = service.checks.length - 30; i < service.checks.length; i++) {
      const check = service.checks[i];
      const bar = element("span", null, state(check));
      if (check) bar.title = time(check) + " UTC · " + (check.healthy ? "Passed" : "Failed");
      bars.append(bar);
    }
    const rate = percent(service.checks);
    row.append(name, status, element("span", millis(latest?.response_time_ms)), bars,
      element("span", rate, "rate"), element("span", "›", "chev"));
    row.title = service.name + (latest ? " · View check history" : " · No checks yet");
    row.setAttribute("aria-label", [service.name, label, millis(latest?.response_time_ms), rate, "Check history"].join(", "));
    row.disabled = !latest;
    row.onclick = () => showHistory(service, index);
    list.append(row);
  });
  byId("empty").hidden = list.childElementCount > 0;
  byId("empty").textContent = services.length ? "No services are currently failing." : "No targets configured. Set PROBE_TARGETS and restart PulseBoard.";
}

function render() {
  const checks = services.flatMap(s => s.checks);
  const passed = checks.filter(c => c.healthy).length;
  const failing = services.filter(s => s.checks.at(-1)?.healthy === false).length;
  const pending = services.filter(s => !s.checks.length).length;
  const summary = byId("summary");
  summary.replaceChildren(element("span", services.length + (services.length === 1 ? " service" : " services")));
  if (pending) summary.append(element("span", pending + " pending"));
  if (checks.length) {
    const current = element("strong", failing ? failing + " failing" : "All checked services healthy",
      failing ? "bad" : "good");
    current.prepend(element("i"));
    const latest = checks.reduce((a,b) => Date.parse(a.checked_at) > Date.parse(b.checked_at) ? a : b);
    const stamp = new Date(latest.checked_at).toISOString().slice(0,19).replace("T"," ");
    summary.append(current, element("time", "Last check " + stamp + " UTC"));
  }
  byId("service").replaceChildren(...services.map(s => element("option", s.name)));
  byId("service").selectedIndex = Math.min(selected, services.length-1);
  byId("service").disabled = !services.length;
  byId("passed").textContent = passed;
  byId("failed").textContent = checks.length - passed;
  byId("total").textContent = checks.length;
  byId("percent").textContent = percent(checks);
  const arc = byId("ratio");
  arc.setAttribute("stroke-dasharray", (checks.length ? 100*passed/checks.length : 0) + " 100");
  arc.previousElementSibling.style.stroke = checks.length ? "var(--rose)" : "var(--line)";
  byId("run").querySelector("span").textContent = demo
    ? (recovered ? "Reset demo" : "Simulate recovery") : "Run checks";
  byId("failing").textContent = "Failing (" + failing + ")";
  renderChart();
  renderServices();
}

async function load(run = false) {
  const button = byId("run");
  selected = Math.max(0, byId("service").selectedIndex);
  button.disabled = byId("switch").disabled = true;
  byId("error").hidden = true;
  try {
    if (demo) {
      if (run) recovered = !recovered;
      services = sampleData(recovered);
    } else {
      if (run) {
        button.querySelector("span").textContent = "Checking…";
        const response = await fetch("/probes/run", {method:"POST"});
        if (response.status === 409) throw Error("A check is already running. Refresh in a moment.");
        if (!response.ok) throw Error("Check failed. Review the server logs.");
      }
      const response = await fetch("/services", {cache:"no-store"});
      if (!response.ok) throw Error("Could not read check history. Verify /readyz.");
      services = (await response.json()).services;
    }
    render();
  } catch (error) {
    byId("error").textContent = error.message + " Displayed readings may be out of date.";
    byId("error").hidden = false;
    if (!services.length) byId("summary").textContent = "History unavailable";
    button.querySelector("span").textContent = "Run checks";
  } finally {
    button.disabled = byId("switch").disabled = false;
  }
}

byId("mode").textContent = demo ? "Demo data" : "Live API";
byId("mode").classList.toggle("live", !demo);
byId("docs").hidden = offline;
byId("switch").hidden = offline;
byId("switch").textContent = demo ? "Back to live" : "Try demo";
byId("switch").onclick = () => { location.hash = demo ? "" : "demo"; };
window.onhashchange = () => location.reload();
byId("source").textContent = demo ? "Simulated data · No requests sent" : "On-demand checks · Refresh to reload history";
byId("service").onchange = renderChart;
byId("all").onclick = () => { failingOnly = false; renderServices(); };
byId("failing").onclick = () => { failingOnly = true; renderServices(); };
byId("run").onclick = () => load(true);
byId("close").onclick = () => document.querySelector("dialog").close();
new ResizeObserver(renderChart).observe(byId("plot"));
load();
