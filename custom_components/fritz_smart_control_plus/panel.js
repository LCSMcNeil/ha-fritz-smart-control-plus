/** Self-contained Home Assistant admin panel. All edits stay in memory until review. */
const days = ["mon", "tue", "wed", "thu", "fri", "sat", "sun"];
const dayNames = [
  "Montag",
  "Dienstag",
  "Mittwoch",
  "Donnerstag",
  "Freitag",
  "Samstag",
  "Sonntag",
];
const esc = (v) =>
  String(v).replace(
    /[&<>"']/g,
    (x) =>
      ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[
        x
      ],
  );
const clock = (n) =>
  [Math.floor(n / 4), (n % 4) * 15]
    .map((x) => String(x).padStart(2, "0"))
    .join(":");
const slot = (t) => Number(t.slice(0, 2)) * 4 + Number(t.slice(3)) / 15;
const ranges = (line) =>
  line === "-" ? [] : line.split(", ").map((s) => s.split("-").map(slot));
const label = (line) =>
  line === "-"
    ? "Ganztägig Eco"
    : line.replaceAll("-", "–").replaceAll(", ", " · ");
const val = (k, v) =>
  k.startsWith("summer")
    ? v || "Kein Zeitraum"
    : k === "adaptive"
      ? v
        ? "Ein"
        : "Aus"
      : days.includes(k)
        ? label(v)
        : String(v).replace(".", ",") + " °C";
const btn = (a, txt, cls = "", disabled = false) =>
  `<button data-a="${a}" class="${cls}" ${disabled ? "disabled" : ""}>${txt}</button>`;
const select = (key, values, selected, title) =>
  `<select aria-label="${title}" data-key="${key}">${values.map(([k, v]) => `<option value="${esc(k)}" ${String(k) === String(selected) ? "selected" : ""}>${esc(v)}</option>`).join("")}</select>`;
const times = Array.from({ length: 97 }, (_, i) => [i, clock(i)]);
const calendar = [
  ["", "Auswählen"],
  ...Array.from({ length: 366 }, (_, i) => {
    const d = new Date(Date.UTC(2000, 0, i + 1));
    const v =
      String(d.getUTCDate()).padStart(2, "0") +
      "." +
      String(d.getUTCMonth() + 1).padStart(2, "0") +
      ".";
    return [v, v];
  }),
];
const temps = Array.from({ length: 41 }, (_, i) => [
  8 + i / 2,
  val("temp", 8 + i / 2),
]);
const regLabels = {
  sensor: "Temperatursensor",
  boost: "Boost",
  summer: "Sommerbetrieb",
  holiday: "Urlaub",
};
const regReasons = {
  locked: "Bedienung über die Schnittstelle gesperrt",
  boost: "Boost aktiv",
  window: "Fenster-offen-Modus aktiv",
  holiday: "Urlaub aktiv",
  summer: "Sommerbetrieb aktiv",
  range: "Temperaturbereich gesperrt",
  state: "Gerätestatus unklar",
};
const regNotes = {
  sensor: "Nur die von der Box angebotenen Sensoren sind wählbar.",
  boost: "Volle Heizleistung mit fester Endzeit in der FRITZ!Box.",
  summer:
    "Jährlicher Frostschutz bis einschließlich Enddatum. Ausschalten löscht den Zeitraum.",
  holiday:
    "Jährlich wiederkehrend. Speichern ersetzt alle Urlaubszeiten dieses Reglers. Der Endtag bleibt für weitere Zeiträume gesperrt.",
};
const errors = {
  bad_name:
    "Bitte einen Namen mit 1 bis 39 Zeichen und höchstens 79 UTF-8-Bytes eingeben.",
  duplicate:
    "Dieser Vorlagenname ist bereits vergeben. Bitte einen anderen Namen wählen.",
  no_rooms: "Bitte mindestens einen verbundenen Einzelregler wählen.",
  changed:
    "Der Stand hat sich geändert oder die Vorschau ist abgelaufen. Bitte neu laden.",
  invalid:
    "Bitte Zeiten und Temperaturen prüfen. Mindestens eine Komfortzeit pro Woche und höchstens vier Wechsel je Richtung am Tag.",
  verification:
    "Ergebnis unklar. Vor einem weiteren Versuch direkt in der FRITZ!Box prüfen.",
  access: "Die FRITZ!Box hat den Zugriff verweigert.",
  unsupported: "Dieser Wochenplan kann nicht verlustfrei bearbeitet werden.",
  unsafe_template:
    "Vorlage nicht eindeutig lesbar. Bitte direkt in der FRITZ!Box prüfen.",
};
const windowReasons = {
  names: "Namen fehlen oder sind mehrdeutig. Bitte in der FRITZ!Box prüfen.",
  offline:
    "Mindestens ein Kontakt ist offline oder kein bestätigtes Einzelgerät.",
  state:
    "Der Regler meldet einen Sonderbetrieb, eine Sperre oder keinen eindeutigen Betriebszustand.",
  empty: "Die FRITZ!Box bietet diesem Regler keine externen Kontakte an.",
  incomplete:
    "Die FRITZ!Box meldet unvollständige oder unbekannte Fensterdaten. Bitte dort prüfen.",
};
function detection({ mode, names }) {
  const title =
    mode === "internal"
      ? "Interne Erkennung"
      : mode === "external"
        ? "Externe Kontakte"
        : "Erkennung unbekannt";
  return `<strong>${title}</strong><div>${names
    .map((name) => `<span class="tag">${esc(name)}</span>`)
    .join("")}</div>`;
}
const lockLabels = {
  local: "Taste am Gerät",
  api: "Benutzeroberfläche und API",
};
const plugReasons = {
  offline: "Steckdose nicht erreichbar. Zum Aktualisieren erneut abrufen.",
  locked:
    "Manuelles Schalten über die Benutzeroberfläche ist gesperrt oder die Freigabe fehlt.",
  state: "Schaltzustand oder Relais nicht eindeutig. Bitte an der Box prüfen.",
  names: "Gerätename nicht eindeutig. Bitte in der FRITZ!Box prüfen.",
};
const numberDE = new Intl.NumberFormat("de-DE", { maximumFractionDigits: 3 });
const measure = (value, unit) =>
  Number.isFinite(value) ? numberDE.format(value) + " " + unit : "–";
const onOff = (value) =>
  value === true ? "Ein" : value === false ? "Aus" : "Unbekannt";
const hhmm = (minute) =>
  [Math.floor(minute / 60) % 24, minute % 60]
    .map((v) => String(v).padStart(2, "0"))
    .join(":");
const timerNotes = {
  missing: "Die FRITZ!Box liefert keine Zeitplandaten.",
  invalid: "Die Zeitplandaten sind unvollständig oder widersprüchlich.",
  additional:
    "Die FRITZ!Box meldet zusätzliche Einstellungen. Bitte dort bearbeiten.",
  unsupported:
    "Diese Art der Zeitschaltung lässt sich nur in der FRITZ!Box bearbeiten.",
};
function timerProblem({ daily, weekly }) {
  if (daily && daily.turnOn.time === daily.turnOff.time)
    return "Wähle unterschiedliche Uhrzeiten zum Ein- und Ausschalten.";
  if (!weekly) return "";
  if (weekly.length < 2)
    return "Füge mindestens eine Einschaltzeit und eine Ausschaltzeit hinzu.";
  // Keep the edit order stable. The box runs the week as a cycle.
  const sorted = [...weekly].sort((a, b) => a.time - b.time);
  const when = (event) =>
    `${dayNames[Math.floor(event.time / 1440)]} um ${hhmm(event.time)} Uhr`;
  const duplicate = sorted.find((e, i) => i && e.time === sorted[i - 1].time);
  if (duplicate) return `${when(duplicate)} ist doppelt belegt.`;
  for (const [i, event] of sorted.entries()) {
    const previous = sorted.at(i - 1);
    if (previous.onOff === event.onOff)
      return `${when(previous)} und ${when(event)} stehen beide auf „${onOff(event.onOff)}“. Ein und Aus müssen sich abwechseln.`;
  }
  return "";
}
const describePlug = ({ active, timer, timerInfo, autoRule }) => {
  if (autoRule)
    return autoRule.enabled
      ? `${autoRule.type === "standby" ? "Standby unter" : "Überlast über"} ${measure(autoRule.powerThreshold / 100, "W")} für ${autoRule.duration} s`
      : "Abschaltautomatik aus";
  if (typeof active === "boolean") return onOff(active);
  if (!timer && timerInfo?.fields?.includes("astronomic"))
    return timerInfo.mode === "disabled"
      ? "Die Zeitschaltung ist aus. Die Box meldet zusätzliche Einstellungen für Sonnenaufgang oder Sonnenuntergang."
      : "Die Box meldet zusätzliche Einstellungen für Sonnenaufgang oder Sonnenuntergang.";
  if (!timer && timerInfo?.mode === "disabled")
    return "Die Zeitschaltung ist aus. Bitte die gespeicherten Einstellungen in der FRITZ!Box prüfen.";
  if (!timer) return timerNotes[timerInfo?.status] || "In der FRITZ!Box prüfen";
  if (timer.timerMode === "disabled") return "Keine Zeitschaltung";
  if (timer.timerMode === "weekly")
    return timer.weekly
      .map(
        ({ time, onOff: state }) =>
          `<div>${dayNames[Math.floor(time / 1440)]} · ${hhmm(time)} · ${onOff(state)}</div>`,
      )
      .join("");
  if (timer.timerMode === "daily") {
    const { turnOn, turnOff } = timer.daily;
    return `Täglich · Ein ${hhmm(turnOn.time)} · Aus ${hhmm(turnOff.time)}${turnOn.time > turnOff.time ? " am Folgetag" : ""}`;
  }
  if (timer.timerMode === "rhythmic")
    return `Abwechselnd ${timer.rhythmic.onTime} Min. ein und ${timer.rhythmic.offTime} Min. aus`;
  const c = timer.countdown;
  return `${c.time} Min. nach dem ${c.mode === "turnOff" ? "Einschalten ausschalten" : "Ausschalten einschalten"}`;
};
const plotNames = { hour: "Stunde", day: "Tag", week: "Woche", month: "Monat" };
function plot(history, period) {
  const available = Object.entries(plotNames).filter(([k]) => history[k]);
  if (!available.length)
    return '<p class="dim">Keine bestätigte Statistik verfügbar.</p>';
  const { interval, values } = history[period];
  const unit = period === "hour" ? "W" : "kWh";
  const samples = values.filter(Number.isFinite);
  const high = Math.max(...samples);
  const sum = samples.reduce((a, b) => a + b, 0);
  const metric = period === "hour" ? "Ø Leistung" : "Summe";
  const amount = period === "hour" ? sum / samples.length : sum;
  const gaps = values.length - samples.length;
  const bars = values
    .map((value, i) =>
      value === null
        ? ""
        : `<rect x="${i}" width="0.88" y="${100 - Math.max(0.9, (100 * value) / (high || 1))}" height="${Math.max(0.9, (100 * value) / (high || 1))}"><title>${measure(value, unit)}</title></rect>`,
    )
    .join("");
  const caption = period === "hour" ? "Leistung" : "Verbrauch je Intervall";
  return `<div class="row"><h3>${caption}</h3>${select("periodPlug", available, period, "Zeitraum")}</div>
    <div><div class="row"><strong>${metric} ${measure(amount, unit)}</strong><small>Maximum ${measure(high, unit)}</small></div>
    ${gaps ? `<small>Nur gemeldete Werte · ${gaps} fehlend</small>` : ""}
    <svg class="powerPlot" role="img" aria-label="${caption} in ${unit}, älteste Werte links" viewBox="0 0 ${values.length} 100" preserveAspectRatio="none">${bars}</svg>
    <div class="row"><small>Älter</small><small>Zuletzt ${measure(values.at(-1), unit)}</small></div></div>
    <small>Intervall ca. ${interval % 60 ? measure(interval, "s") : measure(interval / 60, "min")} · ${values.filter(Number.isFinite).length} von ${values.length} Werten verfügbar</small>`;
}
const css = /*css*/ `
:host{color-scheme:light;display:block;height:100vh;height:100dvh;min-height:0;--paper:#fff;--bg:#f1f5f6;--ink:#172e37;--muted:#526a74;--line:#dce6e8;--accent:#006c72;--selected:#e1f3f1;--warm:#f6a538;--track:#dbe8eb;--warn:#923714;color:var(--ink);background:var(--bg);font:15px/1.45 var(--paper-font-body1_-_font-family,system-ui,sans-serif);font-variant-numeric:tabular-nums}
:host([dark]){color-scheme:dark;--paper:#1d3039;--bg:#12232b;--ink:#f2f7f8;--muted:#b0c5ce;--line:#3a525c;--accent:#78dcd4;--selected:#22494a;--track:#44606a;--warn:#ffbe8e}
*{box-sizing:border-box}main{height:100%;overflow:auto;overscroll-behavior:contain;padding-bottom:calc(26px + env(safe-area-inset-bottom))}
header,footer,.row,.tabs,.bar,.pill,.range,.choices{display:flex;align-items:center;gap:10px}
header{background:#084c58;color:white;padding:10px max(12px,env(safe-area-inset-left));font-weight:600;letter-spacing:.2px}
header h1{font-size:19px;letter-spacing:0;margin-right:auto}header small{color:#c0e0df;margin-left:auto;margin-right:10px}header button{background:transparent;color:inherit;font-size:21px;padding:0;width:44px}
.wrap{max-width:1130px;margin:auto;padding:5px max(16px,env(safe-area-inset-left),env(safe-area-inset-right))}
h1,h2,h3,p{margin:0}h1{font-size:27px;letter-spacing:-.7px}h2{font-size:19px}h3{font-size:16px}small,.dim{font-size:13px;color:var(--muted)}
.library input[type=text]{display:block;width:100%;margin:6px 0 16px;font:inherit;font-size:16px;background:var(--paper);color:inherit;border:1px solid var(--line);border-radius:11px;padding:12px}
.library .sources{display:grid;grid-template-columns:repeat(auto-fit,minmax(min(100%,210px),1fr));gap:8px}.sources label{min-width:0;display:flex;align-items:center;gap:8px;padding:10px;border:1px solid var(--line);border-radius:11px}.sources input{width:20px;height:20px;flex-shrink:0}.sources button,.sources label,dialog h3{overflow-wrap:anywhere;white-space:normal}
button,select{font:inherit;color:inherit;background:var(--paper);border:1px solid var(--line);border-radius:11px;padding:8px 13px;min-height:44px;min-width:0;cursor:pointer;max-width:100%}
button{color:var(--accent);font-weight:600;border-color:transparent}select{appearance:none;-webkit-appearance:none;font-size:16px;font-weight:600;padding-right:30px;background-image:linear-gradient(45deg,transparent 50%,var(--ink) 50%),linear-gradient(135deg,var(--ink) 50%,transparent 50%);background-size:5px 5px;background-position:right 16px center,right 11px center;background-repeat:no-repeat}
@media(forced-colors:active){select{appearance:auto;background-image:none}}
button:disabled{opacity:.52;cursor:default}button:enabled:hover{filter:brightness(.94)}
:focus-visible{outline:3px solid #3099fa;outline-offset:1px}
.primary{color:white;background:#006c72}.soft{background:var(--selected)}.outline{border-color:var(--line)}
.row,footer{justify-content:space-between;flex-wrap:wrap}.bar{justify-content:space-between;margin:18px 0;flex-wrap:wrap}
.tabs{flex-wrap:wrap;gap:3px;background:var(--track);border-radius:14px;padding:4px}.tabs button{flex:auto;background:transparent;color:var(--muted);white-space:nowrap}.tabs .on{background:var(--paper);color:var(--ink);box-shadow:0 1px 5px #00283314}
.loading{display:flex;align-items:center;gap:9px;color:var(--muted);margin:12px 0}
.loading::before{content:"";width:14px;height:14px;border:2px solid var(--track);border-top-color:var(--accent);border-radius:50%;animation:turn 1s linear infinite}
@keyframes turn{to{transform:rotate(360deg)}}@media(prefers-reduced-motion:reduce){.loading::before{animation:none}}
.regNav{display:flex;gap:8px;margin-bottom:16px;flex-wrap:wrap}
.regNav button{flex:1 1 auto}
.regGrid{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:16px;align-items:start}
.regGrid .card,.regTrip{display:grid;gap:12px;overflow-wrap:anywhere;grid-template-columns:minmax(0,1fr)}
.regGrid .regEdit{border-color:var(--accent)}
.regGrid label{display:grid;gap:4px;min-width:0;font-size:14px}
.regGrid select{width:100%}.regGrid footer{margin:0}
.regSummary{white-space:pre-line;overflow-wrap:anywhere;font-weight:600;color:var(--accent)}
.regTrip{padding-top:10px;border-top:1px solid var(--line)}
.regLine{display:flex;gap:10px;flex-wrap:wrap}.regLine label{flex:1 1 105px}
@media(max-width:680px){.regGrid{grid-template-columns:minmax(0,1fr);gap:12px}}
.windows{display:grid;grid-template-columns:minmax(0,2fr) minmax(0,3fr);gap:16px;align-items:start;overflow-wrap:anywhere}
.windows .card{display:grid;gap:12px}.windows .adapt{min-height:50px;border-radius:12px;border:1px solid var(--line);padding:10px;overflow-wrap:anywhere}
.windows .adapt:has(:checked){background:var(--selected);border-color:var(--accent)}
.windows .contacts{display:grid;gap:7px}.windows footer{margin-top:0}
@media(max-width:720px){.windows{grid-template-columns:minmax(0,1fr);gap:12px}}
.plugs{grid-template-columns:repeat(2,minmax(0,1fr))}
.plugs .card{grid-template-columns:minmax(0,1fr)}
.locks legend{font-size:19px;font-weight:700;padding:0 0 8px}.locks .adapt{display:flex;align-items:center;gap:12px;margin-bottom:8px}.locks:disabled{opacity:.6}.locks input{width:21px;height:21px;flex-shrink:0;accent-color:var(--accent)}
.plugs input:not([type=checkbox]){font:inherit;font-size:16px;min-height:44px;width:100%;min-width:0;border:1px solid var(--line);border-radius:11px;background:var(--paper);color:inherit;padding:5px}
.meters,.event{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:7px}
.meters>div{background:var(--bg);border-radius:12px;padding:10px}
.meters strong{font-size:19px;display:block}
.powerPlot{display:block;width:100%;height:130px;fill:var(--accent);border-bottom:1px solid var(--line);background:repeating-linear-gradient(0deg,transparent 0 calc(25% - 1px),var(--line) calc(25% - 1px) 25%)}
.autoEditor{display:grid;min-width:0;gap:14px}.plugs .event:has(label){grid-template-columns:repeat(2,minmax(0,1fr))}.event{padding-block:8px;border-block-start:1px solid var(--line)}
.event select{width:100%;padding-left:6px;padding-right:24px;background-position:right 12px center,right 7px center}
@media(min-width:1000px){.event{grid-template-columns:1.55fr 1.15fr .85fr 1.1fr}.event button{padding-inline:3px}}
@media(max-width:720px){.plugs{grid-template-columns:minmax(0,1fr)}}
.inventory ul{list-style:none;padding:0;margin:16px 0 0}.inventory li{display:grid;align-items:center;grid-template-columns:minmax(0,2fr) minmax(0,1fr) minmax(0,1fr);gap:10px;overflow-wrap:anywhere;border-top:1px solid var(--line);padding:14px 0}.inventory li span{justify-self:end;text-align:right}.inventory small{display:block}.inventory h2{margin-bottom:4px}
@media(max-width:650px){.inventory li{grid-template-columns:minmax(0,2fr) minmax(0,1fr)}.inventory li div+div{text-align:right}.inventory li span{grid-column:1/-1;justify-self:start;margin:0}.tabs{display:grid;width:100%;grid-template-columns:repeat(6,minmax(0,1fr))}.tabs button{grid-column:span 2;font-size:14px;padding-inline:2px}.tabs button:nth-child(-n+2){grid-column:span 3}}
@media(max-width:350px){.tabs button{font-size:13px;white-space:normal;overflow-wrap:anywhere}}
.card{background:var(--paper);border:1px solid var(--line);border-radius:19px;padding:20px;min-width:0;box-shadow:0 3px 9px #0e404405}
.prefs{display:grid;grid-template-columns:1fr 1fr 1.4fr;align-items:center;gap:18px;margin-bottom:16px}
.pill{justify-content:space-between;font-weight:600}.pill select{padding-left:7px}.dot{display:inline-block;width:11px;height:11px;border-radius:4px;background:var(--warm);margin-right:7px}.eco{background:var(--track);border:1px solid var(--muted)}
.adapt{display:flex;align-items:center;gap:10px;cursor:pointer}input{width:21px;height:21px;accent-color:#007674;flex-shrink:0}.adapt small{display:block}
.grid{display:grid;grid-template-columns:minmax(0,1.8fr) minmax(325px,1fr);gap:16px;align-items:start}
.scale,.day{display:grid;grid-template-columns:52px minmax(0,1fr);align-items:center;width:100%;gap:8px;text-align:left;padding:9px 12px}
.scale{color:var(--muted);font-size:12px;padding-top:16px;padding-bottom:6px}.scale div{display:flex;justify-content:space-between}
.day{color:var(--ink);padding-block:11px;border-radius:12px}.day[aria-pressed=true]{background:var(--selected);border-color:var(--accent)}
.day small{display:block;margin-top:5px;font-weight:500;overflow-wrap:anywhere}
.track{display:block;height:14px;border-radius:5px;position:relative;background:var(--track);overflow:hidden}
.track i{position:absolute;background:var(--warm);height:100%;border-radius:3px}
.track:after{content:"";position:absolute;inset:0;background:repeating-linear-gradient(90deg,transparent 0 calc(25% - 1px),var(--paper) calc(25% - 1px) 25%)}
.range{display:grid;grid-template-columns:1fr 1fr 44px;gap:8px;margin:12px 0}.range select{width:100%;padding-left:6px}.range button{font-size:22px;padding:0}
hr{border:none;border-top:1px solid var(--line);margin:18px 0}
.wide{width:100%}.choices{display:grid;grid-template-columns:repeat(3,1fr);gap:7px;margin:14px 0}.choices button{border-color:var(--line)}.choices .soft{border-color:var(--accent)}
footer{margin-top:16px;gap:6px}footer small{margin-right:auto}.msg{padding:12px;margin:12px 0;background:var(--selected);border-radius:12px}.error{color:var(--warn);font-weight:600}.hint{margin-top:12px;display:block}
dialog{border:none;background:var(--paper);color:inherit;border-radius:20px;max-width:min(500px,94vw);width:100%;max-height:88dvh;padding:20px}dialog::backdrop{background:#001e2f80}
dialog.comparison{max-width:min(660px,94vw);overscroll-behavior:contain}
.comparison .compareRoom{border-top:1px solid var(--line);padding:14px 0;overflow-wrap:anywhere}
.compareRoom h3{margin-bottom:3px}.compareRoom>small{display:block}
.compareRow{display:grid;grid-template-columns:repeat(2,minmax(0,1fr));gap:4px 12px;padding:10px 0 0}
.compareRow>b{grid-column:1/-1;font-size:14px}.compareRow small{display:block;margin-bottom:2px}
.compareRow strong{color:var(--accent)}.compareRoom p{margin-top:7px}
.comparison footer{position:sticky;bottom:0;background:var(--paper);border-top:1px solid var(--line);padding:10px 0 2px}
@media(max-width:480px){.compareRow{grid-template-columns:1fr}.compareRow small{display:inline-block;margin:0 6px 0 0}.compareRow{font-size:14px}.comparison footer{position:static}}
.diff{display:grid;gap:4px;margin:12px 0;padding-top:10px;border-top:1px solid var(--line)}.diff strong{color:var(--accent)}
.tag{display:inline-block;background:var(--selected);color:var(--accent);padding:5px 10px;border-radius:10px;font-weight:600;margin:5px 4px 5px 0}
h2,.msg,.tag,.dim,.diff{overflow-wrap:anywhere}fieldset{padding:0;border:0;margin:0;min-width:0}
@media(max-width:850px){.grid{grid-template-columns:1fr}.prefs{grid-template-columns:1fr 1fr}.adapt{grid-column:1/-1}.pill{justify-content:flex-start}.range{max-width:480px}.card{padding:15px}.day{padding-block:9px}.wrap{max-width:710px}.day b{font-size:15px}}
@media(max-width:560px){.wrap{padding:2px max(10px,env(safe-area-inset-left),env(safe-area-inset-right))}header{padding-block:5px}.bar{margin:12px 0}.bar select,.tabs{width:100%}.bar select{flex:auto}.prefs{gap:12px;margin-bottom:12px}.pill{display:grid;grid-template-columns:1fr;gap:6px}.pill select{width:100%}.day,.scale{grid-template-columns:33px minmax(0,1fr);padding-inline:7px}.card{padding:13px}.grid{gap:12px}footer small{width:100%}footer button{flex:auto;padding-inline:8px}header small{display:none}.day small{font-size:12px}.day{padding-block:6px}.track{height:12px}dialog{padding:16px}}
`;
function week(fields, selected) {
  return (
    `<div class="scale"><span></span><div><span>00</span><span>06</span><span>12</span><span>18</span><span>24</span></div></div>` +
    days
      .map((k, i) => {
        const blocks = ranges(fields[k])
          .map(
            ([a, b]) =>
              `<i style="left:${a / 0.96}%;width:${(b - a) / 0.96}%"></i>`,
          )
          .join("");
        const item = `<b>${dayNames[i].slice(0, 2)}</b><span><span aria-hidden="true" class="track">${blocks}</span><small>${esc(label(fields[k]))}</small></span>`;
        return selected === undefined
          ? `<div class="day">${item}</div>`
          : `<button class="day" data-a="day-${i}" aria-pressed="${selected === i}">${item}</button>`;
      })
      .join("")
  );
}
class HeatWeek extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this.day = 0;
    this.targets = new Set();
    this.cache = new Map();
    this.reads = new Map();
    this.last = new Map();
    this.tab = "plan";
    this.shadowRoot.innerHTML = `<style>${css}</style><main><header>${btn("menu", "☰")}<h1>Smart Control+</h1><small>0.9.11</small><button aria-label="Neu laden" data-a="reload">↻</button></header><div class="wrap"></div></main>`;
    this.shadowRoot
      .querySelector("header button")
      .setAttribute("aria-label", "Menü");
    this.wrap = this.shadowRoot.querySelector(".wrap");
    this.shadowRoot.addEventListener("click", (e) => {
      const a = e.target.closest("button")?.dataset.a;
      if (a === "menu")
        this.dispatchEvent(
          new CustomEvent("hass-toggle-menu", {
            bubbles: true,
            composed: true,
          }),
        );
      else if (
        a &&
        (!this.busy || (this.canNavigate && e.target.closest(".tabs, .regNav")))
      )
        this.action(a);
    });
    this.shadowRoot.addEventListener("input", (e) => {
      if (!this.busy && this.library && e.target.dataset.key === "title")
        this.library.title = e.target.value;
    });
    this.shadowRoot.addEventListener("change", (e) => {
      if (!this.busy || (this.canPick && e.target.dataset.key === "item"))
        this.change(e.target);
    });
  }
  set hass(hass) {
    if (this.started && this.ha?.user?.id !== hass.user?.id) {
      this.clearCache();
      this.last.clear();
      this.routers = this.entry = null;
      this.submitting = false;
      this.started = false;
    }
    this.ha = hass;
    this.toggleAttribute("dark", !!hass.themes?.darkMode);
    if (!this.started) {
      this.started = true;
      this.session = Symbol();
      this.load("routers");
    }
  }
  get canNavigate() {
    return !!this.pendingLoad && !this.submitting;
  }
  get canPick() {
    return this.canNavigate && this.loadingItem && !this.cached;
  }
  async call(op, extra = {}) {
    const session = this.session;
    const result = await this.ha.callWS({
      type: op.startsWith("lock_")
        ? "fritz_smart_control_plus/plug_locks"
        : "fritz_smart_control_plus/week",
      op,
      ...(this.entry ? { entry: this.entry } : {}),
      ...extra,
    });
    if (session !== this.session) throw { code: "changed" };
    return result;
  }
  clearCache() {
    this.cache.clear();
    this.reads.clear();
  }
  async readView(op, params) {
    // Only share an unfinished request for this exact view during rapid navigation.
    const key = JSON.stringify([this.entry, this.tab, op, params]);
    const pending = this.reads.get(key);
    if (pending && performance.now() - pending.at < 2000) return pending.promise;
    const promise = this.call(op, params);
    this.reads.set(key, { promise, at: performance.now() });
    try {
      return await promise;
    } finally {
      if (this.reads.get(key)?.promise === promise) this.reads.delete(key);
    }
  }
  get locksDirty() {
    return (
      !!this.plug?.locks &&
      ["local", "api"].some((k) => this.plug.locks[k] !== this.lockDraft[k])
    );
  }
  get timerDirty() {
    return (
      !!this.plug &&
      JSON.stringify(this.draft) !== JSON.stringify(this.plug.timer)
    );
  }
  get dirty() {
    if (this.library) return this.library.kind !== "choose";
    if (this.regulator) return !!this.regDraft;
    if (this.plug)
      return !!this.autoDraft || this.locksDirty || this.timerDirty;
    if (this.windows)
      return (
        this.base.mode !== this.draft.mode ||
        this.base.selected.join() !== this.draft.selected.join()
      );
    return (
      !!this.base &&
      Object.keys(this.base).some((k) => this.base[k] !== this.draft[k])
    );
  }
  get key() {
    return days[this.day];
  }
  get target() {
    return {
      uid: this.uid,
      name: this.template ? this.template.name : this.rooms[this.uid],
    };
  }
  reset() {
    this.targets.clear();
    this.copy = false;
    this.notice = "";
    this.error = "";
    this.review = null;
    this.lastSelection = this.base?.selected || [];
  }
  clearDetail() {
    this.library = null;
    this.regulator = this.regDraft = null;
    this.autoDraft =
      this.firmware =
      this.base =
      this.draft =
      this.template =
      this.windows =
      this.plug =
        null;
  }
  showItem(data, at) {
    this.clearDetail();
    if (this.tab === "firmware") this.firmware = data;
    else if (this.tab === "regulator") this.regulator = data;
    else if (this.tab === "plugs") this.setPlug(data);
    else if (this.tab === "windows") this.setWindows(data);
    else if (this.tab === "plan") {
      this.base = data;
      this.draft = { ...data };
    } else this.template = data;
    this.fetched = new Date(at).toLocaleTimeString("de-DE");
  }
  async load(mode, force = false) {
    const request = (this.pendingLoad = Symbol());
    this.reset();
    this.busy = true;
    this.cached = false;
    this.clearDetail();
    if (mode !== "item") {
      this.uid = null;
      this.rooms = this.templates = null;
    }
    if (force || mode === "routers") this.clearCache();
    this.findingRouter = mode === "routers";
    this.loadingItem = mode === "item" && !force;
    try {
      let initial;
      if (mode === "routers") {
        this.render();
        const preferred = this.last.get(JSON.stringify([this.entry, this.tab]));
        const opened = await this.call("open", {
          tab: this.tab,
          ...(preferred ? { uid: preferred } : {}),
        });
        if (request !== this.pendingLoad) return;
        this.findingRouter = false;
        this.routers = opened.routers;
        this.entry = opened.entry;
        if (!this.entry) {
          this.error = "Keine geladene FRITZ!Box.";
          return;
        }
        if (opened.error) throw { code: opened.error };
        initial = opened.view;
        mode = "list";
      }
      const group = JSON.stringify([this.entry, this.tab]);
      const uid = this.uid ?? this.last.get(group);
      const key = (id) => JSON.stringify([this.entry, this.tab, id]);
      const prev = this.cache.get(key(uid));
      const age = prev ? Date.now() - prev.at : Infinity;
      const currentList =
        this.tab === "templates" ? this.templates : this.rooms;
      if (
        age >= 0 &&
        age < 120000 &&
        (mode !== "item" || prev.list?.[uid] === currentList?.[uid])
      ) {
        if (mode === "list") {
          if (this.tab === "templates") this.templates = prev.list;
          else this.rooms = prev.list;
          this.uid = uid;
        }
        this.showItem(structuredClone(prev.data), prev.at);
        this.cached = true;
        if (
          age < 15000 &&
          !["plugs", "firmware", "regulator"].includes(this.tab)
        )
          return;
      }
      if (!initial) this.render();
      let data, related;
      if (this.tab === "firmware") {
        data = initial ?? (await this.call("firmware"));
      } else if (mode === "list" || ["windows", "regulator"].includes(this.tab)) {
        const view = initial ?? (await this.readView("browse", {
          tab: this.tab,
          ...(uid ? { uid } : {}),
        }));
        if (request !== this.pendingLoad) return;
        if (
          mode === "item" &&
          (view.uid !== uid || view.list?.[uid] !== currentList?.[uid])
        )
          throw { code: "changed" };
        if (this.tab === "templates") this.templates = view.list;
        else this.rooms = view.list;
        this.uid = view.uid;
        if (view.error) throw { code: view.error };
        if (!this.uid) {
          this.clearDetail();
          this.cached = false;
          this.cache.delete(key(uid));
          return;
        }
        data = view.item;
        related = view.related;
      } else {
        const op = {
          plan: "read",
          templates: "template",
          plugs: "plug_read",
        }[this.tab];
        data = await this.readView(
          op,
          this.tab === "templates" ? { uid: this.uid } : this.target,
        );
      }
      if (request !== this.pendingLoad) return;
      const at = Date.now();
      this.cached = false;
      this.showItem(data, at);
      this.last.set(group, this.uid);
      this.cache.set(key(this.uid), {
        at,
        list: this.templates ?? this.rooms,
        data: structuredClone(data),
      });
      if (related) {
        for (const tab of ["plan", "windows", "regulator"]) {
          if (tab === this.tab) continue;
          const other = JSON.stringify([this.entry, tab, this.uid]);
          this.cache.delete(other);
          if (related[tab])
            this.cache.set(other, {
              at,
              list: this.rooms,
              data: structuredClone(related[tab]),
            });
        }
      }
      while (this.cache.size > 32)
        this.cache.delete(this.cache.keys().next().value);
    } catch (e) {
      if (request !== this.pendingLoad) return;
      this.clearDetail();
      this.clearCache();
      this.cached = false;
      this.error =
        errors[e.code] ||
        "Abruf fehlgeschlagen. Verbindung und Zugriffsrechte prüfen.";
    } finally {
      if (this.pendingLoad === request) {
        this.pendingLoad = null;
        this.busy = false;
        this.render();
      }
    }
  }
  leave() {
    return (
      !this.dirty || window.confirm("Ungespeicherte Änderungen verwerfen?")
    );
  }
  change(el) {
    const k = el.dataset.key;
    const v = el.value;
    if (["router", "item"].includes(k)) {
      if (!this.leave()) {
        this.render();
        return;
      }
      if (k === "router") {
        this.entry = v;
        this.rooms = this.templates = null;
        this.load("list");
      } else {
        this.uid = v;
        this.load("item");
      }
      return;
    }
    this.notice = this.error = "";
    if (this.library && k === "title") {
      this.library.title = v;
      return;
    }
    if (this.library && k === "libraryTemp") {
      this.library.temperature = Number(v);
      return;
    }
    if (this.library && k?.startsWith("member-")) {
      const i = Number(k.split("-")[1]);
      this.library.selected = this.library.selected.filter((n) => n !== i);
      if (el.checked) this.library.selected.push(i);
      this.render(k);
      return;
    }
    if (this.regulator) return this.regulatorChange(k, v);
    if (this.plug && ["lock-local", "lock-api"].includes(k)) {
      this.lockDraft[k.slice(5)] = el.checked;
      this.render(k);
      return;
    }
    if (this.autoDraft && k?.startsWith("auto-")) {
      const field = k.slice(5);
      if (field === "type") {
        if (v === "off")
          this.autoDraft = { ...this.plug.autoConfig.value, enabled: false };
        else Object.assign(this.autoDraft, { enabled: true, type: v });
        this.render(k);
      } else {
        // Keep invalid input across renders. Only convert a validated value
        // to the integer unit required by the API.
        this.autoDraft[field] = el.validity.valid
          ? field === "powerThreshold"
            ? Math.round(el.valueAsNumber * 100)
            : el.valueAsNumber
          : el.value;
      }
      return;
    }
    if (this.plug) return this.changePlug(k, v);
    if (this.windows) {
      if (k === "internal" || k === "external") {
        if (k === "internal") this.lastSelection = this.draft.selected;
        this.draft.mode = k;
        this.draft.selected = k === "internal" ? [] : this.lastSelection;
      } else if (k?.startsWith("contact-")) {
        const i = Number(k.slice(8));
        this.draft.selected = this.windows.choices
          .map((_, n) => n)
          .filter((n) =>
            n === i ? el.checked : this.draft.selected.includes(n),
          );
      }
    } else if (k === "summerStart" || k === "summerEnd") this.draft[k] = v;
    else if (k === "adaptive") this.draft[k] = el.checked;
    else if (["comfort", "reduced", "temperature"].includes(k))
      this.draft[k] = Number(v);
    else if (k?.startsWith("period")) {
      const [, n, end] = k.split("-");
      const items = ranges(this.draft[this.key]);
      items[n][end] = Number(v);
      this.update(items);
    }
    this.render(k);
  }
  update(items) {
    items.sort((a, b) => a[0] - b[0]);
    if (items.some(([a, b], i) => a >= b || (i && a < items[i - 1][1]))) {
      this.notice =
        "Start muss vor dem Ende liegen. Komfortzeiten dürfen sich nicht überschneiden.";
      return;
    }
    this.draft[this.key] =
      items.map(([a, b]) => clock(a) + "-" + clock(b)).join(", ") || "-";
  }
  action(a) {
    if (a === "weekView") a = "plan";
    this.notice = this.error = "";
    const [kind, num] = a.split("-");
    if (a === "retry" || a === "reload") {
      if (this.leave()) this.load("routers");
      return;
    }
    if (a === "refreshFirmware") return this.load("list", true);
    if (
      [
        "plan",
        "regulator",
        "templates",
        "windows",
        "plugs",
        "firmware",
      ].includes(a)
    ) {
      if (a !== this.tab && this.leave()) {
        const keepRoom =
          this.rooms &&
          this.uid &&
          this.tab !== "plugs" &&
          ["plan", "regulator", "windows"].includes(a);
        this.tab = a;
        if (this.findingRouter || !this.entry) this.load("routers");
        else this.load(keepRoom ? "item" : "list");
      }
      return;
    }
    if (a === "cancel") {
      this.review = null;
      this.render();
      return;
    }
    if (a === "review" || a === "commit") {
      if (a === "review" && this.plug) {
        for (const input of this.wrap.querySelectorAll(".plugs input:not([type=checkbox])"))
          if (!input.reportValidity()) return;
        const problem = timerProblem(this.draft);
        if (problem) {
          const note = this.wrap.querySelector(".timerError");
          note.textContent = problem;
          note.hidden = false;
          return;
        }
      }
      this.submit(a);
      return;
    }
    if (a === "exitLibrary") {
      if (this.leave()) this.load("list");
      return;
    }
    if (kind === "fromRoom")
      return this.beginLibrary("week", this.library.rooms[Number(num)]);
    if (a === "saveWeek") return this.beginLibrary("week");
    if (a === "newWeekly") return this.beginLibrary("choose");
    if (a === "newFixed") return this.beginLibrary("fixed");
    if (a === "copyTemplate") return this.beginLibrary("copy");
    if (a === "renameTemplate") return this.beginLibrary("rename");
    if (this.regulator) return this.regulatorAction(a);
    if (this.plug) {
      if (a === "refreshPlug") {
        if (this.leave()) this.load("item", true);
        return;
      }
      if (a === "editAuto" && !this.dirty && this.plug.autoConfig)
        this.autoDraft = { ...this.plug.autoConfig.value };
      if (a === "discardAuto") this.autoDraft = null;
      if (a === "reviewAuto" && this.autoDraft) {
        for (const input of this.wrap.querySelectorAll(".autoEditor input"))
          if (!input.reportValidity()) return;
        return this.submit("auto");
      }
      if (a === "reviewLocks" && this.locksDirty && !this.timerDirty)
        return this.submit("locks");
      if (a === "discardLocks") this.lockDraft = { ...this.plug.locks };
      if (a === "switchPlug" && !this.dirty && !this.plug.reason)
        return this.submit("switch");
      if (a === "discardPlug") this.draft = structuredClone(this.plug.timer);
      if (a === "addEvent") {
        const events = this.draft.weekly;
        const last = events.at(-1);
        events.push(
          last
            ? { time: (last.time + 60) % 10080, onOff: !last.onOff }
            : { time: 480, onOff: true },
        );
      }
      if (kind === "removeEvent") this.draft.weekly.splice(Number(num), 1);
      this.render(
        a === "addEvent"
          ? "weekday-" + (this.draft.weekly.length - 1)
          : undefined,
      );
      if (a === "addEvent")
        this.wrap
          .querySelector(".event:last-of-type")
          ?.scrollIntoView({ block: "nearest" });
      return;
    }
    if (
      ["compare", "activate"].includes(a) &&
      this.template?.editable &&
      !this.draft
    ) {
      this.submit(a);
      return;
    }
    if (a === "editTemplate" && this.template?.editable) {
      this.reset();
      this.base = { ...this.template.editable };
      this.draft = { ...this.base };
      this.day = 0;
      this.render();
      this.wrap.scrollIntoView({ block: "start" });
      return;
    }
    if (a === "exitTemplate" && this.template && this.leave()) {
      this.base = this.draft = null;
      this.reset();
      this.render();
      return;
    }
    if (!this.draft) return;
    if (kind === "day") {
      this.day = Number(num);
      this.reset();
    }
    if (a === "reset") {
      if (this.leave()) {
        this.draft = { ...this.base };
        this.reset();
      }
    }
    if (kind === "delete")
      this.update(
        ranges(this.draft[this.key]).filter((_, i) => i !== Number(num)),
      );
    if (a === "add") {
      const items = ranges(this.draft[this.key]);
      const start = [24, 68, 48, 80, ...times.map(([v]) => v)].find(
        (t) => t < 96 && !items.some(([a, b]) => a <= t && t < b),
      );
      if (start === undefined)
        this.notice = "Dieser Tag ist bereits vollständig belegt.";
      else
        this.update([
          ...items,
          [
            start,
            Math.min(
              start + 4,
              96,
              ...items.filter(([a]) => a > start).map(([a]) => a),
            ),
          ],
        ]);
    }
    if (a === "copy") {
      this.copy = !this.copy;
      this.targets.clear();
    }
    if (kind === "toggle") {
      const n = Number(num);
      if (this.targets.has(n)) this.targets.delete(n);
      else this.targets.add(n);
    }
    if (a === "all")
      this.targets = new Set(
        days.map((_, i) => i).filter((i) => i !== this.day),
      );
    if (a === "transfer") {
      for (const i of this.targets) this.draft[days[i]] = this.draft[this.key];
      this.copy = false;
      this.targets.clear();
    }
    this.render();
    if (kind === "day" && this.clientWidth <= 850)
      this.wrap.querySelector("#edit").scrollIntoView({ block: "start" });
    if (a === "copy" && this.copy)
      this.wrap.querySelector("#copy").scrollIntoView({ block: "nearest" });
  }
  async beginLibrary(kind, selected) {
    const session = this.session;
    const source = this.targetForLibrary(kind, selected);
    this.busy = true;
    this.render();
    try {
      const flow = { kind, source, title: "" };
      if (kind === "fixed" || kind === "choose") {
        flow.rooms = Object.entries(await this.call("rooms"));
        if (!flow.rooms.length) throw { code: "no_rooms" };
        flow.selected = [];
        flow.temperature = 18;
      } else if (kind === "week") {
        const { fields, revision } = await this.call("library_source", source);
        flow.revision = revision;
        flow.title = source.name + " · Woche";
        this.template = {
          name: source.name,
          rooms: [source.name],
          summer: fields.summerStart
            ? fields.summerStart + " bis " + fields.summerEnd
            : "Aus",
        };
        this.base = fields;
        this.draft = { ...fields };
        this.day = 0;
      } else {
        flow.revision = this.template.revision;
        flow.title = kind === "rename" ? source.name : source.name + " · Kopie";
      }
      this.reset();
      this.library = flow;
    } catch (e) {
      if (session !== this.session) return;
      this.error = errors[e.code] || "Quelle konnte nicht geladen werden.";
    } finally {
      if (session === this.session) {
        this.busy = false;
        this.render();
        this.wrap.querySelector('[data-key="title"]')?.focus();
      }
    }
  }
  targetForLibrary(kind, selected) {
    if (kind === "fixed" || kind === "choose") return null;
    if (selected) return { uid: selected[0], name: selected[1] };
    return this.target;
  }
  libraryDraft() {
    const { kind, title, selected, rooms, temperature, revision, source } =
      this.library;
    const draft = { kind, title: title.trim() };
    let target = source;
    if (kind === "week") draft.fields = { ...this.draft };
    if (kind === "fixed") {
      const picked = rooms.filter((_, i) => selected.includes(i));
      if (!picked.length) throw { code: "no_rooms" };
      draft.rooms = Object.fromEntries(picked);
      draft.temperature = temperature;
      target = { uid: picked[0][0], name: picked[0][1] };
    }
    return { ...target, ...(revision ? { revision } : {}), draft };
  }
  libraryForm() {
    const f = this.library;
    const titles = {
      fixed: "Neue Festtemperatur",
      week: "Neue Wochenvorlage",
      copy: "Vorlage kopieren",
      rename: "Vorlage umbenennen",
      choose: "Neue Wochenvorlage",
    };
    const header = `<section class="card library"><div class="row"><h2>${titles[f.kind]}</h2>${btn("exitLibrary", "Abbrechen", "outline")}</div>`;
    if (f.kind === "choose")
      return (
        header +
        `<p>Wähle einen Regler als Ausgangspunkt. Passe die Woche für Feiertage oder Urlaub an und speichere sie separat.</p><div class="sources">${f.rooms.map(([, n], i) => btn("fromRoom-" + i, esc(n), "soft")).join("")}</div></section>`
      );
    const field = `<label>Name der Vorlage<input type="text" autocomplete="off" data-key="title" placeholder="z. B. Freier Tag" value="${esc(f.title)}"></label>`;
    if (f.kind === "week")
      return (
        header +
        field +
        `<p>Ausgangsplan · ${esc(f.source.name)}</p><small>Wochenzeiten und Sommerbetrieb werden gespeichert. Temperaturen und adaptiver Heizbeginn bleiben am Regler. Sonderwochen später manuell aktivieren und mit der Standardvorlage zurückstellen.</small></section>` +
        this.editor()
      );
    const content =
      f.kind === "fixed"
        ? `<label>Temperatur ${select("libraryTemp", temps, f.temperature, "Festtemperatur")}</label><h3>Regler auswählen</h3><div class="sources">${f.rooms.map(([, n], i) => `<label class="adapt"><input type="checkbox" data-key="member-${i}" ${f.selected.includes(i) ? "checked" : ""}>${esc(n)}</label>`).join("")}</div>`
        : `<p>Vorlage · ${esc(f.source.name)}</p><small>${this.template.rooms.map(esc).join(", ")} · ${f.kind === "rename" ? "Inhalt und Zuordnung bleiben erhalten." : "Die Kopie erhält dieselben Regler und Einstellungen."}</small>`;
    return (
      header +
      field +
      content +
      `</section><footer>${btn("review", "Vorlage prüfen", "primary", f.kind === "fixed" && !f.selected.length)}</footer>`
    );
  }
  libraryDialog() {
    const { kind, title, fields, rooms, summerAction } = this.review.library;
    const rename = kind === "rename";
    const details =
      "temperature" in fields
        ? `<p>Festtemperatur · ${val("temperature", fields.temperature)}</p>`
        : days
            .map(
              (d, i) =>
                `<div class="diff"><b>${dayNames[i]}</b><span>${esc(label(fields[d]))}</span></div>`,
            )
            .join("") +
          `<p>Sommerbetrieb · ${summerAction ? (fields.summerStart ? esc(fields.summerStart + " bis " + fields.summerEnd) : "Aus") : "Keine Änderung"}</p>`;
    return `<dialog aria-labelledby="confirm-title"><small>FRITZ!Box · ${esc(this.routers[this.entry])}</small>
    <h2 id="confirm-title">${rename ? "Umbenennen" : kind === "copy" ? "Kopie erstellen" : "Vorlage erstellen"}</h2>
    ${this.library.source ? `<p>${rename ? "Bisher" : "Quelle"} · ${esc(this.library.source.name)}</p>` : ""}
    <h3>${esc(title)}</h3><p>${rooms.map(esc).join(", ")}</p>${details}
    <p>Nur speichern. Es wird keine Vorlage aktiviert.</p>
    <footer>${btn("cancel", "Zurück", "outline")}${btn("commit", rename ? "Umbenennen" : "Vorlage erstellen", "primary", this.busy)}</footer></dialog>`;
  }
  async submit(op) {
    if (op === "commit" && (!this.review?.ticket || this.review.comparison))
      return;
    const session = this.session;
    this.submitting = true;
    this.clearCache();
    this.cached = false;
    this.busy = true;
    this.render();
    try {
      if (this.library && op === "review") {
        this.review = await this.call("library_review", this.libraryDraft());
      } else if (this.library && op === "commit") {
        const { ticket } = this.review;
        this.review = null;
        const saved = await this.call("library_commit", {
          ticket,
          confirm: true,
        });
        if (!saved?.verified || !saved.uid) throw { code: "verification" };
        this.tab = "templates";
        this.last.set(JSON.stringify([this.entry, this.tab]), saved.uid);
        await this.load("list", true);
        if (session !== this.session) return;
        if (this.uid === saved.uid && this.template)
          this.notice = "Vorlage gespeichert und geprüft. Keine Aktivierung.";
        else this.error = "Gespeichert. Vorschau bitte neu laden.";
      } else if (this.regulator && op === "review") {
        this.review = await this.call("regulator_review", {
          ...this.target,
          revision: this.regulator.revision,
          draft: this.regDraft,
        });
      } else if (this.regulator && op === "commit") {
        const { ticket } = this.review;
        this.review = null;
        this.regulator = await this.call("regulator_commit", {
          ticket,
          confirm: true,
        });
        this.regDraft = null;
        this.notice = "Gespeichert und in der FRITZ!Box geprüft.";
      } else if (this.plug && op === "locks") {
        this.review = await this.call("lock_review", {
          ...this.target,
          revision: this.plug.revision,
          draft: this.lockDraft,
        });
      } else if (this.plug && this.review?.locks && op === "commit") {
        const { ticket } = this.review;
        this.review = null;
        this.setPlug(
          await this.call("lock_commit", {
            ...this.target,
            ticket,
            confirm: true,
          }),
        );
        this.notice =
          "Sperren gespeichert und geprüft. Schaltzustand unverändert.";
      } else if (this.plug && op !== "commit") {
        this.review = await this.call("plug_review", {
          ...this.target,
          revision: this.plug.revision,
          draft:
            op === "switch"
              ? { active: !this.plug.active }
              : op === "auto"
                ? { autoRule: this.autoDraft }
                : { timer: this.draft },
        });
      } else if (this.plug) {
        const { ticket } = this.review;
        this.review = null;
        this.setPlug(await this.call("plug_commit", { ticket, confirm: true }));
        this.notice = "Änderung in der FRITZ!Box geprüft.";
      } else if (this.windows && op === "review") {
        this.review = await this.call("window_review", {
          ...this.target,
          revision: this.windows.revision,
          draft: this.draft,
        });
      } else if (this.windows && op === "commit") {
        const { ticket } = this.review;
        this.review = null;
        const result = await this.call("window_commit", {
          ticket,
          confirm: true,
        });
        this.setWindows(result);
        this.notice = "Zuordnung gespeichert und in der FRITZ!Box geprüft.";
      } else if (op === "compare") {
        this.review = {
          comparison: await this.call("template_compare", {
            ...this.target,
            revision: this.template.revision,
          }),
        };
      } else if (op === "activate") {
        this.review = await this.call("activate_review", {
          ...this.target,
          revision: this.template.revision,
        });
      } else if (op === "review") {
        this.review = await this.call(
          this.template ? "template_review" : "review",
          {
            ...(this.template ? { revision: this.template.revision } : {}),
            ...this.target,
            base: this.base,
            draft: this.draft,
          },
        );
      } else {
        const activating = !!this.review.activation;
        const ticket = this.review.ticket;
        this.review = null;
        if (activating) {
          const result = await this.call("activate_commit", {
            ticket,
            confirm: true,
          });
          await this.load("item");
          if (session !== this.session) return;
          if (this.template)
            this.notice =
              result?.verified === true
                ? "Vorlage aktiviert. In der FRITZ!Box geprüft."
                : "Anforderung gesendet. Ergebnis noch nicht vollständig bestätigt. Bitte vor einem weiteren Versuch in der FRITZ!Box prüfen.";
          return;
        }
        if (this.template) {
          const saved = await this.call("template_commit", {
            ticket,
            confirm: true,
          });
          if (saved?.verified !== true) throw { code: "verification" };
          await this.load("item");
          if (session !== this.session) return;
          if (this.template)
            this.notice =
              "Vorlage gespeichert und geprüft. Die Heizung läuft unverändert weiter.";
          return;
        }
        this.base = await this.call("commit", { ticket, confirm: true });
        this.draft = { ...this.base };
        this.notice = "Gespeichert und in der FRITZ!Box geprüft.";
      }
    } catch (e) {
      if (session !== this.session) return;
      this.review = null;
      if (this.library && (op === "commit" || e.code === "changed"))
        this.clearDetail();
      if (this.regulator && (op === "commit" || e.code === "changed"))
        this.clearDetail();
      if (this.plug && (op === "commit" || e.code === "changed")) {
        this.plug = this.draft = this.autoDraft = null;
      }
      if (this.windows && (op === "commit" || e.code === "changed")) {
        this.windows = this.base = this.draft = null;
      }
      this.error =
        (this.regulator && e.code === "invalid"
          ? "Bitte Änderung, Temperatur und Zeiträume prüfen. Urlaub und Sommerbetrieb dürfen sich nicht überschneiden."
          : null) ||
        (op === "auto" && e.code === "invalid"
          ? "Bitte die Regel ändern und Grenzwert sowie Dauer prüfen."
          : null) ||
        (op === "locks" && e.code === "invalid"
          ? "Bitte die Auswahl der Sperren prüfen."
          : null) ||
        (this.tab === "plugs" && e.code === "invalid"
          ? "Bitte Minuten, doppelte Zeiten und den Wechsel zwischen Ein und Aus prüfen."
          : null) ||
        (this.windows && e.code === "invalid"
          ? "Bitte die Kontaktwahl prüfen."
          : errors[e.code]) ||
        (op === "commit"
          ? errors.verification
          : "Prüfung fehlgeschlagen. Bitte Verbindung prüfen.");
    } finally {
      if (session === this.session) {
        this.submitting = false;
        this.busy = false;
        this.render();
        if (this.error)
          this.wrap
            .querySelector('[role="alert"]')
            ?.scrollIntoView({ block: "nearest" });
      }
    }
  }
  editor() {
    const p = this.draft;
    const banner = this.library
      ? ""
      : this.template
        ? `<section class="card"><div class="row"><h2>${esc(this.template.name)}</h2>${btn("exitTemplate", "Zur Vorschau", "outline")}</div><p class="hint">Nur Vorlage bearbeiten · ${this.template.rooms.map(esc).join(", ")}</p><small>Speichern ändert keinen aktiven Heizplan. </small></section>`
        : "";
    if (this.template && "temperature" in p)
      return (
        banner +
        `<section class="card"><label class="pill">Festtemperatur ${select("temperature", temps, p.temperature, "Festtemperatur")}</label></section><footer>${btn("reset", "Verwerfen", "outline", !this.dirty)}${btn("review", "Änderungen prüfen", "primary", !this.dirty)}</footer>`
      );
    const seasonError =
      this.template &&
      (p.summerStart !== this.base.summerStart ||
        p.summerEnd !== this.base.summerEnd) &&
      (!p.summerStart || !p.summerEnd || p.summerStart === p.summerEnd);
    const season = this.template
      ? `<section class="card"><h3>Sommerbetrieb</h3><small>${this.template.summer ? "Gespeichert · " + esc(this.template.summer) : "Kein Zeitraum in dieser Vorlage. Beide Daten wählen, um ihn hinzuzufügen."}</small><div class="row"><label>Von ${select("summerStart", calendar, p.summerStart, "Sommerbeginn")}</label><label>Bis ${select("summerEnd", calendar, p.summerEnd, "Sommerende")}</label></div><small>Jährlich · In dieser Zeit gilt Frostschutz.</small>${seasonError ? '<p class="msg error">Zwei unterschiedliche Daten wählen oder den Entwurf verwerfen.</p>' : ""}</section>`
      : "";
    const items = ranges(p[this.key]);
    const day = dayNames[this.day];
    const rows = items
      .map(
        ([a, b], i) =>
          `<div class="range">${select("period-" + i + "-0", times.slice(0, b), a, "Beginn " + (i + 1))}${select("period-" + i + "-1", times.slice(a + 1), b, "Ende " + (i + 1))}<button aria-label="Zeit ${i + 1} entfernen" data-a="delete-${i}">×</button></div>`,
      )
      .join("");
    return (
      banner +
      season +
      (this.template
        ? ""
        : `<section class="card prefs">
  ${["comfort", "reduced"].map((k, i) => `<label class="pill"><span><i class="dot ${i ? "eco" : ""}"></i>${i ? "Eco" : "Komfort"}</span>${select(k, temps, p[k], i ? "Eco" : "Komfort")}</label>`).join("")}
  ${p.adaptive === null ? "<small>Adaptiver Heizbeginn wird für diesen Regler nicht gemeldet.</small>" : `<label class="adapt"><input type="checkbox" data-key="adaptive" ${p.adaptive ? "checked" : ""}><span><b>Adaptiver Heizbeginn</b><small>Vor der Komfortzeit vorheizen</small></span></label>`}
  </section>
  ${p.reduced > p.comfort ? '<p class="msg error">Eco darf nicht über Komfort liegen.</p>' : ""}
  `) +
      `<div class="grid"><section class="card"><div class="row"><h2>${this.template ? "Vorlagenwoche" : "Deine Woche"}</h2><small>Tag auswählen</small></div>${week(p, this.day)}</section>
  <section class="card" id="edit"><div class="row"><h2>${day}</h2><small>15-Minuten-Schritte</small></div>
  ${items.length ? '<div class="range dim"><span>Von</span><span>Bis</span></div>' : '<p class="hint">Ganztägig Eco</p>'}
  ${rows}${btn("add", "＋ Komfortzeit", "wide soft", items.length >= 5)}
  ${this.notice ? `<p class="msg" role="status">${esc(this.notice)}</p>` : ""}
  <hr>${btn("copy", this.copy ? "Kopieren abbrechen" : "Tag kopieren", "wide outline")}
  ${this.copy ? `<div id="copy"><p class="hint">Alle Zeiten von ${day} ersetzen die Zeiten der ausgewählten Tage im Entwurf.</p><div class="choices">${days.map((k, i) => (i === this.day ? "" : `<button data-a="toggle-${i}" class="${this.targets.has(i) ? "soft" : ""}" aria-pressed="${this.targets.has(i)}">${this.targets.has(i) ? "✓ " : ""}${dayNames[i].slice(0, 2)}</button>`)).join("")}</div><div class="row">${btn("all", "Alle")}${btn("transfer", "Übernehmen (" + this.targets.size + ")", "primary", !this.targets.size)}</div></div>` : ""}
  </section></div>
  <footer><small>${this.dirty ? "Entwurf · noch nicht gespeichert" : "Stand der FRITZ!Box"}</small>${!this.template && !this.library ? btn("saveWeek", "Als Vorlage speichern", "outline", this.dirty || this.copy) : ""}${btn("reset", "Verwerfen", "outline", !this.dirty)}${btn("review", "Änderungen prüfen", "primary", !this.dirty || p.reduced > p.comfort || this.copy || seasonError)}</footer>`
    );
  }
  setPlug(data) {
    this.autoDraft = null;
    this.plug = data;
    this.lockDraft = { ...data.locks };
    this.period = Object.keys(plotNames).find((k) => data.history[k]);
    this.draft = structuredClone(data.timer);
    this.fetched = new Date().toLocaleTimeString("de-DE");
  }
  changePlug(key, value) {
    if (key === "periodPlug") this.period = value;
    else if (key === "timerMode") {
      this.draft = { timerMode: value };
      if (value === this.plug.timer.timerMode)
        this.draft = structuredClone(this.plug.timer);
      else if (value === "daily")
        this.draft.daily = { turnOn: { time: 480 }, turnOff: { time: 1200 } };
      else if (value === "rhythmic")
        this.draft.rhythmic = { onTime: 30, offTime: 30 };
      else if (value === "weekly") this.draft.weekly = [];
      else if (value === "countdown")
        this.draft.countdown = { mode: "turnOff", time: 30 };
    } else if (key === "direction") this.draft.countdown.mode = value;
    else if (key.startsWith("daily-")) {
      if (!value)
        this.error =
          "Bitte eine Uhrzeit eingeben. Die bisherige Zeit wurde beibehalten.";
      else {
        const [h, m] = value.split(":").map(Number);
        this.draft.daily[key.slice(6)].time = h * 60 + m;
      }
    } else if (key.startsWith("rhythm-"))
      this.draft.rhythmic[key.slice(7)] = Number(value);
    else if (key === "minutes") this.draft.countdown.time = Number(value);
    else {
      const [part, i] = key.split("-");
      const event = this.draft.weekly[i];
      if (part === "weekday")
        event.time = Number(value) * 1440 + (event.time % 1440);
      if (part === "state") event.onOff = value === "on";
      if (part === "at") {
        if (!value) {
          this.error =
            "Bitte eine Uhrzeit eingeben. Die bisherige Zeit wurde beibehalten.";
        } else {
          const [h, m] = value.split(":").map(Number);
          event.time = Math.floor(event.time / 1440) * 1440 + h * 60 + m;
        }
      }
    }
    if ((key === "minutes" || /^(at|daily|rhythm)-/.test(key)) && !this.error) {
      this.wrap.querySelector(".timerError").hidden = true;
      this.wrap.querySelector('[data-a="switchPlug"]').disabled = this.dirty;
      this.wrap.querySelector(".draftHint").hidden = !this.dirty;
      const controls = this.wrap.querySelector(".locks");
      if (controls) controls.disabled = this.timerDirty;
      const edit = this.wrap.querySelector('[data-a="editAuto"]');
      if (edit) edit.disabled = this.dirty;
      for (const action of ["discardPlug", "review"]) {
        this.wrap.querySelector('[data-a="' + action + '"]').disabled =
          !this.dirty;
      }
      return;
    }
    this.render(key);
  }
  lockEditor() {
    if (!this.plug.locks || !["", "locked"].includes(this.plug.reason))
      return "<small>Sperren nicht eindeutig bestätigt. Bitte in der FRITZ!Box prüfen.</small>";
    return `<fieldset class="locks" ${this.timerDirty ? "disabled" : ""}>
      <legend>Bedienung sperren</legend>
      ${Object.entries(lockLabels)
        .map(
          ([k, label]) =>
            `<label class="adapt"><input type="checkbox" data-key="lock-${k}" ${this.lockDraft[k] ? "checked" : ""}>${label}</label>`,
        )
        .join("")}
      <small>Ein Haken sperrt das manuelle Schalten. Zeitpläne laufen weiter.</small>
      ${this.locksDirty ? `<footer>${btn("discardLocks", "Verwerfen", "outline")}${btn("reviewLocks", "Sperren prüfen", "primary")}</footer>` : ""}
    </fieldset>`;
  }
  firmwareView() {
    const rows = this.firmware;
    const count = rows.filter((d) => d.available === true).length;
    const unknown = rows.filter((d) => d.available == null).length;
    return `<section class="card inventory">
      <div class="row"><h2>Gerätefirmware</h2>${btn("refreshFirmware", "Neu laden", "outline")}</div>
      <p role="status">${rows.length} Geräte · ${count} mit Update · ${unknown} ohne Update-Info</p>
      <small>Stand der FRITZ!Box beim Abruf um ${esc(this.fetched)}. DECT-Updates installiert die Box automatisch. Bei getrennten Geräten können Angaben veraltet sein.</small>
      <ul>${rows
        .map(
          (d) => `<li>
        <div><strong>${esc(d.name)}</strong><small>${esc(d.model)}</small></div>
        <div><strong>${esc(d.version || "Version unbekannt")}</strong><small>${d.connected == null ? "Verbindung unbekannt" : d.connected ? "Verbunden" : "Offline"}</small></div>
        <span class="${d.available ? "tag" : "dim"}">${d.available == null ? "Update-Info fehlt" : d.available ? "Update verfügbar" : "Kein Update gemeldet"}</span>
      </li>`,
        )
        .join("")}</ul>
    </section>`;
  }
  automaticEditor() {
    const rule = this.autoDraft;
    const types = [
      ["off", "Aus"],
      ...this.plug.autoConfig.modes.map((t) => [
        t,
        t === "standby" ? "Standby · unter" : "Überlast · über",
      ]),
    ];
    return `<div class="autoEditor"><h2>Abschaltautomatik</h2>
      ${select("auto-type", types, rule.enabled ? rule.type : "off", "Abschaltregel")}
      ${
        rule.enabled
          ? `<div class="event">
        <label>Grenze in Watt<input data-key="auto-powerThreshold" type="number" inputmode="decimal" min="0.1" max="3680" step="0.01" value="${typeof rule.powerThreshold === "number" ? rule.powerThreshold / 100 : esc(rule.powerThreshold ?? "")}" required></label>
        <label>Dauer in Sekunden<input data-key="auto-duration" type="number" inputmode="numeric" min="20" step="10" value="${esc(rule.duration ?? "")}" required></label></div>
        <small>Mindestens 20 Sekunden, danach in 10-Sekunden-Schritten. Beachte die zulässige Last deiner Steckdose. Die Regel ersetzt keine elektrische Schutzeinrichtung.</small>`
          : ""
      }
      <footer>${btn("discardAuto", "Verwerfen", "outline")}${btn("reviewAuto", "Regel prüfen", "primary")}</footer></div>`;
  }
  plugEditor() {
    const {
      measurements: m = {},
      temperature,
      active,
      reason,
      history,
      automatic: t,
    } = this.plug;
    const auto = !t
      ? "Keine Angabe zur Abschaltautomatik"
      : !t.enabled
        ? "Abschaltautomatik aus"
        : `${t.type === "standby" ? "Standby unter" : "Überlast über"} ${measure(t.watts, "W")} für ${t.seconds} s`;
    const stats = [
      ["Leistung", m.power, "W"],
      ["Gesamtverbrauch", m.energy, "kWh"],
      ["Spannung", m.voltage, "V"],
      ["Strom", m.current, "A"],
      ["Temperatur", temperature, "°C"],
    ];
    return `${this.notice ? `<p class="msg" role="status">${esc(this.notice)}</p>` : ""}
    <div class="windows plugs"><section class="card">
    <div class="row"><h2>${esc(this.target.name)}</h2><span class="tag">${onOff(active)}</span></div>
    <div class="row"><small>Abruf um ${esc(this.fetched)}</small>${btn("refreshPlug", "Aktualisieren", "outline")}</div>
    ${
      reason
        ? `<p class="msg">${plugReasons[reason]}</p>`
        : btn(
            "switchPlug",
            active ? "Ausschalten prüfen" : "Einschalten prüfen",
            "primary",
            this.dirty,
          )
    }
    <small class="draftHint" ${this.dirty ? "" : "hidden"}>Zum Schalten zuerst den Entwurf speichern oder verwerfen.</small>
    <div class="meters">${stats
      .map(
        ([name, v, unit]) =>
          `<div><small>${name}</small><strong>${measure(v, unit)}</strong></div>`,
      )
      .join("")}</div>
    ${plot(history, this.period)}</section>
    <section class="card">${
      this.autoDraft
        ? this.automaticEditor()
        : `<div class="row"><h2>Abschaltautomatik</h2>
    ${this.plug.autoConfig && this.plug.locks && !reason ? btn("editAuto", "Bearbeiten", "outline", this.dirty) : ""}</div>
    <p>${auto}</p>
    ${!this.plug.autoConfig && t ? "<small>Regel nur lesbar. Bitte in der FRITZ!Box prüfen.</small>" : ""}
    ${this.lockEditor()}
    <h2>Zeitschaltung</h2>
    ${this.locksDirty ? "<small>Bitte zuerst die Sperren speichern oder verwerfen.</small>" : !this.draft || reason ? `<p>${describePlug({ timer: this.plug.timer, timerInfo: this.plug.timerInfo })}</p><small>Bearbeitung nicht verfügbar. Bestehende Regeln bleiben erhalten.</small>` : this.timerEditor()}
    `
    }</section></div>`;
  }
  timerEditor() {
    const { timerMode: mode, weekly, countdown: c } = this.draft;
    const types = [
      ["disabled", "Keine Zeitschaltung"],
      ["weekly", "Wochenplan"],
      ["daily", "Täglich"],
      ["rhythmic", "Intervall"],
      ["countdown", "Countdown"],
    ];
    const weekdays = dayNames.map((name, i) => [i, name]);
    return `${select("timerMode", types, mode, "Art der Zeitschaltung")}
    ${this.draft.daily ? `<div class="event">${["turnOn", "turnOff"].map((k) => `<label>${k === "turnOn" ? "Ein" : "Aus"} um<input type="time" required data-key="daily-${k}" value="${hhmm(this.draft.daily[k].time)}"></label>`).join("")}</div><small>Liegt das Ende vor dem Beginn, wird am Folgetag ausgeschaltet.</small>` : ""}
    ${this.draft.rhythmic ? `<div class="event">${["onTime", "offTime"].map((k) => `<label>${k === "onTime" ? "Ein" : "Aus"} in Minuten<input type="number" min="1" max="720" step="1" required data-key="rhythm-${k}" value="${this.draft.rhythmic[k]}"></label>`).join("")}</div><small>Fortlaufender Wechsel, jeweils 1 bis 720 Minuten.</small>` : ""}
    ${
      weekly
        ? `<small>Ortszeit der FRITZ!Box · Ein und Aus müssen sich auch über die Wochengrenze abwechseln.</small>
      ${weekly
        .map(
          ({ time, onOff: state }, i) => `<div class="event">
        ${select("weekday-" + i, weekdays, Math.floor(time / 1440), "Wochentag " + (i + 1))}
        <input aria-label="Uhrzeit ${i + 1}" type="time" required data-key="at-${i}" value="${hhmm(time)}">
        ${select(
          "state-" + i,
          [
            ["on", "Ein"],
            ["off", "Aus"],
          ],
          state ? "on" : "off",
          "Zustand " + (i + 1),
        )}
        ${btn("removeEvent-" + i, "Entfernen", "outline")}</div>`,
        )
        .join("")}
      ${btn("addEvent", "＋ Schaltzeit", "soft")}`
        : ""
    }
    ${
      c
        ? `${select(
            "direction",
            [
              ["turnOff", "Nach dem Einschalten aus"],
              ["turnOn", "Nach dem Ausschalten ein"],
            ],
            c.mode,
            "Aktion",
          )}
      <label>Minuten (1 bis 60.000)<input type="number" min="1" max="60000" step="1" required data-key="minutes" value="${c.time}"></label>
      <small>Wiederkehrende Regel in der Box. Der Countdown beginnt mit dem entsprechenden Schaltvorgang.</small>`
        : ""
    }
    <p class="msg error timerError" role="alert" hidden></p>
    <footer>${btn("discardPlug", "Verwerfen", "outline", !this.dirty)}${btn("review", "Zeitplan prüfen", "primary", !this.dirty)}</footer>`;
  }
  plugDialog() {
    const { before, after } = this.review;
    if (this.review.locks) {
      const state = (v) => (v ? "Gesperrt" : "Frei");
      return `<dialog aria-label="Sperren prüfen"><h2>${esc(this.review.name)}</h2>
        ${Object.entries(lockLabels)
          .map(
            ([k, label]) =>
              `<div class="diff"><small>${label}</small><strong>${state(before[k])} ${before[k] === after[k] ? "(unverändert)" : "→ " + state(after[k])}</strong></div>`,
          )
          .join("")}
        <p>Schaltzustand bleibt ${onOff(this.review.active)}. Die Zeitschaltung bleibt erhalten.</p>
        <footer>${btn("cancel", "Zurück", "outline", this.busy)}${btn("commit", "Sperren speichern", "primary", this.busy)}</footer></dialog>`;
    }
    const switching = "active" in after;
    return `<dialog aria-label="Steckdose prüfen"><h2>${esc(this.target.name)}</h2>
      <div class="diff"><small>Bisher</small>${describePlug(before)}</div>
      <div class="diff"><small>Danach</small><strong>${describePlug(after)}</strong></div>
      <p>${
        switching
          ? after.active
            ? "Angeschlossene Geräte erhalten sofort Strom."
            : "Die Stromversorgung wird sofort unterbrochen."
          : after.autoRule
            ? after.autoRule.enabled
              ? "Die Steckdose trennt bei erfüllter Bedingung die Stromversorgung. Nur für Geräte verwenden, die das vertragen."
              : "Die bisherige Abschaltregel entfällt."
            : "Ersetzt die Zeitschaltung in der FRITZ!Box. Der Schaltzustand kann sich sofort ändern."
      }</p>
      <footer>${btn("cancel", "Zurück", "outline", this.busy)}${btn("commit", switching ? (after.active ? "Jetzt einschalten" : "Jetzt ausschalten") : after.autoRule ? "Regel speichern" : "Zeitplan speichern", "primary", this.busy)}</footer></dialog>`;
  }
  setWindows(data) {
    this.base = { mode: data.current.mode, selected: data.selected };
    this.draft = { ...this.base };
    this.windows = data;
    this.lastSelection = data.selected;
  }
  windowEditor() {
    const { current, choices, reason } = this.windows;
    const { mode, selected } = this.draft;
    const external = mode === "external";
    const radio = (key, title, info) =>
      `<label class="adapt"><input type="radio" name="detection" data-key="${key}" ${mode === key ? "checked" : ""}><span><b>${title}</b><small>${info}</small></span></label>`;
    return `<div class="windows">
      <section class="card"><small>Aktuell in der FRITZ!Box</small>
        <h2>${esc(this.target.name)}</h2><div>${detection(current)}</div>
        ${this.notice ? `<p class="msg" role="status">${esc(this.notice)}</p>` : ""}
      </section>
      <section class="card"><h2>Fenstererkennung</h2>
        ${
          reason
            ? `<p class="dim">${esc(windowReasons[reason] || windowReasons.incomplete)}</p>`
            : `
        ${radio("internal", "Intern", "Der Regler erkennt einen Temperaturabfall.")}
        ${radio("external", "Externe Kontakte", "Ein oder mehrere Fenster- und Türkontakte der FRITZ!Box.")}
        ${
          external
            ? `<div class="contacts"><small aria-live="polite">${selected.length ? selected.length + " von " + choices.length + " ausgewählt" : "Mindestens einen Kontakt auswählen"}</small>
        ${choices.map((name, i) => `<label class="adapt"><input type="checkbox" data-key="contact-${i}" ${selected.includes(i) ? "checked" : ""}><span>${esc(name)}</span></label>`).join("")}</div>`
            : ""
        }
        <footer><small>${this.dirty ? "Entwurf" : "Unverändert"}</small>
        ${btn("reset", "Verwerfen", "outline", !this.dirty)}
        ${btn("review", "Zuordnung prüfen", "primary", !this.dirty || (external && !selected.length))}</footer>`
        }
      </section></div>`;
  }
  regulatorAction(a) {
    const { current, ready } = this.regulator;
    if (a === "undoReg") this.regDraft = null;
    if (a.startsWith("editReg-") && ready && !this.regDraft) {
      const field = a.split("-")[1];
      if (!current[field]) return;
      this.regDraft = {
        [field]:
          field === "boost" ? { minutes: 10 } : structuredClone(current[field]),
      };
    }
    const holiday = this.regDraft?.holiday;
    if (a === "addTrip" && holiday && holiday.periods.length < 4) {
      holiday.temperature ??= { mode: "temperature", celsius: 16 };
      holiday.periods.push({
        startTime: null,
        endTime: null,
        deleteAfterEndActive: false,
      });
    }
    if (a.startsWith("removeTrip-") && holiday) {
      holiday.periods.splice(Number(a.split("-")[1]), 1);
      if (!holiday.periods.length)
        holiday.temperature = structuredClone(current.holiday.temperature);
    }
    this.render();
    if (a.startsWith("editReg-"))
      this.wrap.querySelector(".regEdit")?.scrollIntoView({ block: "nearest" });
  }
  regulatorChange(k, v) {
    const d = this.regDraft;
    if (!d) return;
    const [key, index, field, part] = k.split("-");
    const n = Number(v);
    if (key === "source")
      d.sensor =
        v === "internal"
          ? {
              mode: "internal",
              offset: this.regulator.current.sensor.offset ?? 0,
            }
          : { mode: "external", index: n };
    if (key === "offset") d.sensor.offset = n;
    if (key === "minutes") d.boost.minutes = n;
    if (key === "enabled")
      d.summer =
        v === "yes"
          ? this.regulator.current.summer.enabled
            ? { ...this.regulator.current.summer }
            : { enabled: true, startTime: null, endTime: null }
          : { enabled: false };
    if (key === "temp") d.holiday.temperature.celsius = n;
    if (key === "period") {
      const p = d.summer || d.holiday.periods[Number(index)];
      const old = p[field] ?? 0;
      p[field] =
        v === ""
          ? null
          : part === "date"
            ? n + (old % 1440)
            : old - (old % 1440) + n;
    }
    this.render(k);
  }
  regValue(kind, value) {
    if (kind === "sensor" && !value && this.regulator.sensorInfo) {
      const { reason, name } = this.regulator.sensorInfo;
      return name && reason === "unlisted"
        ? "Extern · " + name
        : "Extern · Zuordnung unklar";
    }
    if (!value) return "Angaben fehlen oder sind nicht eindeutig";
    const when = (n) =>
      calendar[Math.floor(n / 1440) + 1][0] +
      (kind === "holiday" ? " " + clock((n % 1440) / 15) : "");
    const range = (p) => when(p.startTime) + " – " + when(p.endTime);
    if (kind === "sensor")
      return value.mode === "internal"
        ? "Intern · " +
            (value.offset > 0 ? "+" : "") +
            val("temp", value.offset)
        : "Extern · " + this.regulator.choices[value.index];
    if (kind === "boost") {
      if (value.minutes) return value.minutes + " Minuten ab Bestätigung";
      if (value.enabled === false) return "Aus";
      if (value.enabled !== true) return "Status unbekannt";
      return value.endTime > 0
        ? "Aktiv bis " + new Date(value.endTime * 1000).toLocaleString("de-DE")
        : "Aktiv · Ende unbekannt";
    }
    if (kind === "summer") return value.enabled ? range(value) : "Aus";
    return value.periods.length
      ? [
          val("temp", value.temperature.celsius),
          ...value.periods.map(range),
        ].join("\n")
      : "Kein Urlaub eingetragen";
  }
  regForm(kind, value) {
    const field = (label, key, opts, selected) =>
      `<label>${label}${select(key, opts, selected, label)}</label>`;
    const days = calendar.map(([, label], i) => [
      i ? (i - 1) * 1440 : "",
      label,
    ]);
    const hours = Array.from({ length: 24 }, (_, i) => [i * 60, clock(i * 4)]);
    const period = (p, i) =>
      ["startTime", "endTime"]
        .map((k, j) => {
          const x = p[k],
            key = "period-" + i + "-" + k,
            title = j ? "Bis" : "Von";
          return `<div class="regLine">${field(title, key + "-date", days, x == null ? "" : x - (x % 1440))}
        ${kind === "holiday" && x != null ? field(title + " Uhrzeit", key + "-hour", hours, x % 1440) : ""}</div>`;
        })
        .join("");
    if (kind === "boost")
      return field(
        "Dauer",
        "minutes",
        [5, 10, 15, 20, 30, 45, 60].map((n) => [n, n + " Minuten"]),
        value.minutes,
      );
    if (kind === "sensor")
      return (
        field(
          "Temperaturquelle",
          "source",
          [
            ["internal", "Interner Sensor"],
            ...this.regulator.choices.map((s, i) => [i, "Extern · " + s]),
          ],
          value.index ?? "internal",
        ) +
        (value.mode === "internal"
          ? field(
              "Manueller Offset",
              "offset",
              Array.from({ length: 21 }, (_, i) => [
                i / 2 - 5,
                val("temp", i / 2 - 5),
              ]),
              value.offset,
            )
          : "<small>Der externe Sensor bestimmt die Korrektur automatisch.</small>")
      );
    if (kind === "summer")
      return (
        field(
          "Jährlicher Frostschutz",
          "enabled",
          [
            ["no", "Aus"],
            ["yes", "Ein"],
          ],
          value.enabled ? "yes" : "no",
        ) + (value.enabled ? period(value, 0) : "")
      );
    return (
      (value.periods.length
        ? field(
            "Temperatur für alle Urlaube",
            "temp",
            temps,
            value.temperature.celsius,
          )
        : "<p>Keine Zeiträume</p>") +
      value.periods
        .map(
          (p, i) =>
            `<div class="regTrip"><div class="row"><b>Urlaub ${i + 1}</b>${btn("removeTrip-" + i, "Entfernen", "outline")}</div>${period(p, i)}</div>`,
        )
        .join("") +
      (value.periods.length < 4
        ? btn("addTrip", "Zeitraum hinzufügen", "soft")
        : "")
    );
  }
  regulatorView() {
    const { current, ready } = this.regulator;
    const edit = this.regDraft && Object.keys(this.regDraft)[0];
    const card = (kind) => {
      const value = current[kind],
        editing = edit === kind;
      const d = this.regDraft?.[kind];
      const sensorIssue = this.regulator.sensorInfo?.reason;
      const note =
        kind === "sensor" && !value
          ? (sensorIssue === "unlisted"
              ? "Der eingestellte Sensor fehlt in der Auswahlliste der FRITZ!Box."
              : sensorIssue === "missing"
                ? "Die FRITZ!Box meldet keinen gültigen externen Sensor."
                : "Die Sensorliste ist unvollständig, mehrdeutig oder ein Gerät ist offline.") +
            " Bitte die Zuordnung in der FRITZ!Box prüfen und danach neu laden."
          : regNotes[kind];
      const incomplete = (p) =>
        p.startTime == null || p.endTime == null || p.startTime === p.endTime;
      const invalid =
        editing &&
        ((kind === "summer" && d.enabled && incomplete(d)) ||
          (kind === "holiday" && d.periods.some(incomplete)) ||
          JSON.stringify(d) === JSON.stringify(value));
      return `<section class="card ${editing ? "regEdit" : ""}">
        <h2>${regLabels[kind]}</h2><div class="regSummary">${esc(this.regValue(kind, value))}</div>
        <small>${note}</small>
        ${
          editing
            ? this.regForm(kind, d) +
              `<footer>${btn("undoReg", "Verwerfen", "outline")}${btn("review", "Prüfen", "primary", invalid)}</footer>`
            : ready && value
              ? btn(
                  "editReg-" + kind,
                  kind === "boost" ? "Dauer wählen" : "Bearbeiten",
                  "outline",
                  !!edit,
                )
              : ""
        }
      </section>`;
    };
    return `${this.notice ? `<p class="msg" role="status">${esc(this.notice)}</p>` : ""}
      ${!ready ? `<p class="msg">Nur Anzeige · ${esc(regReasons[this.regulator.reason] || regReasons.state)}. Zum Aktualisieren ↻ wählen.</p>` : ""}
      <div class="regGrid">${Object.keys(regLabels).map(card).join("")}</div>`;
  }
  regulatorDialog() {
    const { kind, before, after } = this.review;
    return `<dialog aria-labelledby="checkReg"><small>${esc(this.routers[this.entry])} · ${esc(this.target.name)}</small>
      <h2 id="checkReg">${regLabels[kind]} prüfen</h2>
      <div class="diff"><small>Bisher</small><div class="regSummary">${esc(this.regValue(kind, before))}</div></div>
      <div class="diff"><small>Nach Bestätigung</small><div class="regSummary">${esc(this.regValue(kind, after))}</div></div>
      <p>${regNotes[kind]}</p>
      <footer>${btn("cancel", "Zurück", "outline", this.busy)}${btn("commit", kind === "boost" ? "Boost starten" : "Speichern", "primary", this.busy)}</footer></dialog>`;
  }
  dialog() {
    if (this.review.library) return this.libraryDialog();
    if (this.regulator) return this.regulatorDialog();
    if (this.plug) return this.plugDialog();
    if (this.windows) {
      return `<dialog aria-label="Fensterzuordnung prüfen"><h2>${esc(this.target.name)}</h2>
        <div class="diff"><small>Bisher</small>${detection(this.review.before)}</div>
        <div class="diff"><small>Nach dem Speichern</small>${detection(this.review.after)}</div>
        <p>Die neue Auswahl ersetzt die bisherige Fenstererkennung dieses Reglers. Offene Kontakte können die Heizung sofort beeinflussen.</p>
        <footer>${btn("cancel", "Zurück", "outline", this.busy)}${btn("commit", "Zuordnung speichern", "primary", this.busy)}</footer></dialog>`;
    }
    if (this.review.comparison || this.review.activation)
      return this.comparisonDialog();
    const { before, after } = this.review;
    const names = {
      reduced: "Eco",
      comfort: "Komfort",
      adaptive: "Adaptiver Heizbeginn",
      temperature: "Festtemperatur",
      summerStart: "Sommerbeginn",
      summerEnd: "Sommerende",
    };
    return `<dialog aria-labelledby="confirm-title"><small>FRITZ!Box · ${esc(this.routers[this.entry])}</small><h2 id="confirm-title">${esc(this.target.name)} · Änderungen</h2><small>${this.template ? "Vorlage für " + this.template.rooms.map(esc).join(", ") : esc(this.uid)}</small>
  ${Object.keys(before)
    .filter((k) => before[k] !== after[k])
    .map(
      (k) =>
        `<div class="diff"><b>${names[k] || dayNames[days.indexOf(k)]}</b><small>Bisher · ${esc(val(k, before[k]))}</small><strong>Neu · ${esc(val(k, after[k]))}</strong></div>`,
    )
    .join("")}
  <p>${this.template ? "Nur die gespeicherte Vorlage wird geändert. Sie wird jetzt nicht angewendet. Verknüpfungen nutzen beim nächsten Aufruf die neuen Werte." : "Der Wochenplan wird direkt in der FRITZ!Box geändert."}</p>
  <footer>${btn("cancel", "Zurück", "outline")}${btn("commit", this.template ? "Vorlage speichern" : "Jetzt speichern", "primary", this.busy)}</footer></dialog>`;
  }
  comparisonDialog() {
    const readOnly = !!this.review.comparison;
    const { fields, summer, devices } =
      this.review.comparison || this.review.activation;
    const fixed = "temperature" in fields;
    const pair = (heading, oldValue, nextValue) =>
      `<div class="compareRow"><b>${esc(heading)}</b><span><small>Aktuell</small>${esc(oldValue)}</span><strong><small>Vorlage</small>${esc(nextValue)}</strong></div>`;
    const rooms = devices
      .map((device) => {
        const adaptive =
          typeof device.adaptive === "boolean"
            ? " · Adaptiv " + (device.adaptive ? "ein" : "aus")
            : "";
        const schedule = device.changes
          .map((k) =>
            pair(
              dayNames[days.indexOf(k)],
              device.previous?.[k] ? label(device.previous[k]) : "Unbekannt",
              label(fields[k]),
            ),
          )
          .join("");
        const target = fixed
          ? pair(
              "Solltemperatur",
              device.target || "Unbekannt",
              val("temperature", fields.temperature),
            )
          : "";
        const season =
          summer && device.summer !== summer
            ? pair("Sommerbetrieb", device.summer || "Unbekannt", summer)
            : "";
        return `<section class="compareRoom"><h3>${esc(device.name)}</h3>
        ${
          fixed
            ? target
            : `<small>Komfort ${esc(val("comfort", device.comfort))} · Eco ${esc(val("reduced", device.reduced))}${adaptive}</small>
        ${schedule || "<p>Wochenzeiten unverändert</p>"}`
        }
        ${season || (summer ? "<small>Sommerbetrieb unverändert</small>" : "")}</section>`;
      })
      .join("");
    return `<dialog class="comparison" aria-labelledby="confirm-title">
      <small>${esc(this.routers[this.entry])} · ${devices.length} Regler</small>
      <h2 id="confirm-title">${esc(this.template.name)}${readOnly ? " im Vergleich" : " aktivieren?"}</h2>
      <p class="hint">${readOnly ? "Nur Ansicht. Die Einstellungen bleiben unverändert." : fixed ? "Übernimmt den Sollwert für alle angezeigten Regler." : "Ersetzt die Wochenpläne. Komfort, Eco und adaptiver Heizbeginn bleiben je Regler erhalten."}</p>
      ${fixed ? "" : `<p class="msg"><b>Sommerbetrieb</b> · ${esc(summer || "Keine Änderung am Regler")}</p>`}
      ${rooms}
      ${readOnly || fixed ? "" : `<details><summary>Gesamte Woche anzeigen</summary>${week(fields)}</details>`}
      <footer>${btn("cancel", readOnly ? "Schließen" : "Abbrechen", "outline", this.busy)}
      ${readOnly ? "" : btn("commit", "Jetzt aktivieren", "primary", this.busy)}</footer></dialog>`;
  }
  preview() {
    const t = this.template;
    const actions = t.actions || [];
    const hasSummer = actions.includes("thermostatOnOff");
    const hasPlan = actions.includes("thermostatTimetable");
    const hasTarget = actions.includes("thermostatTemperature");
    const minutes = t.times
      ? days
          .flatMap((day) => ranges(t.times[day]))
          .reduce((sum, [a, b]) => sum + (b - a) * 15, 0)
      : 0;
    const duration = [
      minutes >= 60 && Math.floor(minutes / 60) + " Std.",
      minutes % 60 && (minutes % 60) + " Min.",
    ]
      .filter(Boolean)
      .join(" ");
    const reasons = {
      actions:
        hasSummer && t.times && actions.length === 2
          ? "Die Box meldet neben den Zeiten eine weitere Heizfunktion."
          : "Die Box meldet weitere Aktionen.",
      extra:
        "Die Box meldet zusätzliche Einstellungen, die hier nicht vollständig geprüft werden können.",
      delay: "Die Vorlage enthält weitere Ausführungsbedingungen.",
      devices:
        "Die Zuordnung der Regler konnte nicht vollständig geprüft werden.",
      connection: "Die Regler konnten nicht vollständig abgefragt werden.",
    };
    const editNotes = {
      members:
        "Mindestens ein Regler ist offline oder nicht eindeutig zugeordnet.",
      interfaces: "Die Vorlage enthält weitere Gerätefunktionen.",
      mode: "Diese Betriebsart unterstützt der Editor noch nicht.",
      periods: "Die Box meldet ein unbekanntes Urlaubsformat.",
      summer: "Der Sommerbetrieb ist nicht eindeutig lesbar.",
      format:
        "Die Kombination der gespeicherten Funktionen wird nicht unterstützt.",
    };
    const devices = t.rooms
      .map((room, i) => {
        const presets = t.presets?.[i];
        const values = [
          ["comfort", "Komfort"],
          ["reduced", "Eco"],
        ]
          .filter(([key]) => Number.isFinite(presets?.[key]))
          .map(([key, title]) => title + " " + val(key, presets[key]))
          .join(" · ");
        return `<div class="diff"><b>${esc(room)}</b>${values ? `<small>${esc(values)}</small>` : ""}</div>`;
      })
      .join("");
    const temperatures = t.presets?.some((p) => Object.keys(p).length);
    return `<div class="grid"><section class="card">
    ${this.notice ? `<p class="msg" role="status">${esc(this.notice)}</p>` : ""}
    <div class="row"><h2>${esc(t.name)}</h2><span class="tag">Vorschau</span></div>
    ${t.editable ? btn("editTemplate", "Vorlage bearbeiten", "wide primary") + `<div class="row">${btn("copyTemplate", "Kopieren", "outline")}${btn("renameTemplate", "Umbenennen", "outline")}</div>` : ""}
    ${t.setting ? `<div class="diff"><small>Sollwert der Vorlage</small><h2>${esc(t.setting)}</h2></div>` : ""}
    ${t.times ? `<p class="hint"><i class="dot"></i>${minutes ? "Komfort " + duration + " pro Woche" : "Die ganze Woche Eco"}</p>${week(t.times)}` : ""}
    ${hasPlan && !t.times ? '<p class="msg">Wochenplan vorhanden, Zeiten nicht eindeutig lesbar.</p>' : ""}
    ${hasTarget && !t.setting ? '<p class="msg">Temperaturvorgabe nicht eindeutig lesbar.</p>' : ""}
    ${!hasPlan && !hasTarget && !hasSummer && !t.setting && !t.times ? '<p class="hint">Keine eindeutigen Zeit- oder Temperaturangaben verfügbar.</p>' : ""}
    <div class="diff"><b>Sommerbetrieb</b><span>${hasSummer ? esc(t.summer || "Zeitraum oder Schaltzustand unklar") : "Keine Änderung am Regler"}</span></div>
    ${t.delay > 0 ? `<p>Verzögerung · ${esc(t.delay)} Sekunden</p>` : ""}
    </section><section class="card"><h2>Betroffene Regler</h2>
    ${devices || "Keine Regler gemeldet"}
    ${temperatures ? "<small>Aktuelle Komfort- und Eco-Sollwerte aus den Geräteeinstellungen.</small>" : ""}
    ${t.times && !hasTarget && !t.setting ? '<p class="hint">Der Wochenplan legt die Zeiten fest. Komfort und Eco richten sich nach dem jeweiligen Regler.</p>' : ""}
    <hr>
    ${!t.editable ? `<p class="hint">${esc(editNotes[t.edit_reason] || "Keine bearbeitbare Zeit- oder Temperaturvorgabe verfügbar.")}</p>` : ""}
    ${t.editable ? `${btn("compare", "Mit Reglern vergleichen", "wide soft")}<small class="hint">Vor dem Aktivieren prüfst du die Änderungen nochmals.</small>${btn("activate", "Vorlage aktivieren", "wide outline")}` : t.limited ? `<div class="msg" role="status">${esc(reasons[t.reason] || "Bitte direkt in der FRITZ!Box prüfen.")}</div>` : "<small>Zum Anwenden den bisherigen Dialog unter „Konfigurieren“ öffnen.</small>"}
    </section></div>`;
  }
  render(focus) {
    const plugTab = this.tab === "plugs";
    const plan = this.tab !== "templates";
    const list = plan ? this.rooms : this.templates;
    const options = Object.entries(list || {}).map(([id, name], _, all) => [
      id,
      all.filter((x) => x[1] === name).length > 1
        ? name + " (" + id + ")"
        : name,
    ]);
    this.shadowRoot.querySelector('[data-a="reload"]').disabled = this.busy;
    const locked = this.busy ? "disabled" : "";
    const navLocked = this.canNavigate ? "" : locked;
    this.wrap.innerHTML = `<fieldset ${locked}>
  <div class="row">${Object.keys(this.routers || {}).length > 1 ? select("router", Object.entries(this.routers), this.entry, "FRITZ!Box") : ""}</div>
  </fieldset><div class="bar"><fieldset class="tabs" aria-label="Bereiche" ${navLocked}>${btn("plan", "Thermostate", ["plan", "regulator"].includes(this.tab) ? "on" : "")}${btn("windows", "Fenster", this.tab === "windows" ? "on" : "")}${btn("templates", "Vorlagen", plan ? "" : "on")}${btn("plugs", "Steckdosen", plugTab ? "on" : "")}${btn("firmware", "Firmware", this.tab === "firmware" ? "on" : "")}</fieldset>
  ${options.length && !this.library ? select("item", options, this.uid, plugTab ? "Steckdose" : plan ? "Heizkörperregler" : "Vorlage") : ""}</div>
  ${["plan", "regulator"].includes(this.tab) && this.uid && !this.library ? `<fieldset class="regNav" aria-label="Thermostatansicht" ${navLocked}>${btn("weekView", "Wochenplan", this.tab === "plan" ? "primary" : "outline")}${btn("regulator", "Regler & Boost", this.tab === "regulator" ? "primary" : "outline")}</fieldset>` : ""}
  ${this.cached ? `<small class="${this.busy ? "loading" : "hint"}" role="status">Stand ${esc(this.fetched)} · ${this.busy ? "Wird aktualisiert …" : "Zum Aktualisieren oben ↻ wählen"}</small>` : this.busy ? `<p class="loading" role="status">${this.submitting ? "Bitte warten …" : this.findingRouter ? "Lade Daten der FRITZ!Box …" : "Daten werden geladen …"}</p>` : ""}
  <fieldset aria-busy="${!!this.busy}" ${locked}>
  ${this.error ? `<p class="msg error" role="alert">${esc(this.error)}</p>` : ""}
  ${!plan && !this.library && !this.draft && this.entry ? `<div class="row">${btn("newWeekly", "＋ Wochenvorlage", "soft")}${btn("newFixed", "＋ Festtemperatur", "soft")}</div>` : ""}
  ${this.library ? this.libraryForm() : this.regulator ? this.regulatorView() : this.firmware ? this.firmwareView() : this.plug ? this.plugEditor() : this.windows ? this.windowEditor() : this.draft ? this.editor() : this.template ? this.preview() : !this.busy && !this.error ? `<p class="card">Keine ${plugTab ? "Einzelsteckdosen" : plan ? "Einzelregler" : "Heizvorlagen"} gefunden.</p>` : ""}
  </fieldset>${this.review ? this.dialog() : ""}`;
    const picker = this.wrap.querySelector('[data-key="item"]');
    if (picker) picker.disabled = !!this.busy && !this.canPick;
    for (const button of this.wrap.querySelectorAll(
      ".tabs button, .regNav button",
    ))
      button.setAttribute(
        "aria-pressed",
        String(button.matches(".on, .primary")),
      );
    const dialog = this.wrap.querySelector("dialog");
    if (dialog) {
      dialog.addEventListener("cancel", (e) => {
        e.preventDefault();
        if (!this.busy) this.action("cancel");
      });
      dialog.showModal();
    }
    if (focus)
      this.wrap
        .querySelector('[data-key="' + focus + '"]')
        ?.focus({ preventScroll: true });
  }
}
if (!customElements.get("fritz-heat-week"))
  customElements.define("fritz-heat-week", HeatWeek);
