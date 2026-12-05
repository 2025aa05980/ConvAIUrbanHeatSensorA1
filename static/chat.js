// All server text is inserted with textContent, never as HTML.
let sessionId = null;
const log = document.getElementById("log");
const input = document.getElementById("message");

function add(who, text, actions) {
  const box = document.createElement("div");
  box.className = "msg " + who;
  const body = document.createElement("pre");
  body.textContent = text;
  box.appendChild(body);
  (actions || []).forEach((a) => {
    const badge = document.createElement("span");
    badge.className = "badge " + a.status;
    badge.textContent = a.name + ": " + a.status;
    box.appendChild(badge);
  });
  log.appendChild(box);
  log.scrollTop = log.scrollHeight;
}

async function send(text) {
  add("user", text);
  try {
    const res = await fetch("/api/chat", {
      method: "POST",
      headers: { "Content-Type": "application/json" },
      body: JSON.stringify({ message: text, session_id: sessionId }),
    });
    const data = await res.json();
    if (!res.ok) { add("bot", "FAILED: " + data.error); return; }
    sessionId = data.session_id;
    add("bot", data.reply, data.actions);
    const c = data.context;
    document.getElementById("context").textContent =
      "Context: sensor " + (c.sensor_id || "-") + " | zone " + (c.zone_id || "-") +
      " | window " + (c.time_window ? c.time_window.label : "-") +
      (c.pending_action ? " | awaiting approval for " + c.pending_action.sensor_id : "");
  } catch (err) {
    add("bot", "FAILED: the server could not be reached. Nothing was done.");
  }
}

document.getElementById("form").addEventListener("submit", (e) => {
  e.preventDefault();
  const text = input.value.trim();
  if (!text) return;
  input.value = "";
  send(text);
});
document.querySelectorAll("#samples button").forEach((b) =>
  b.addEventListener("click", () => send(b.textContent)));
