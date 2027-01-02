  let shared = "", sending = null, lastQueued = 0;
  const sendFailed = "共有先に保存できませんでした。";
  const requestTimeout = 8000;
  const queuePrefix = "specsheet-note-outbox/" + JSON.stringify([new URL("api/notes", location.href).pathname, rowScope]) + "/";
  const pending = new Map();

  function queued() {
    const all = new Map(pending);
    try {
      for (const key of Object.keys(localStorage).filter(key => key.startsWith(queuePrefix))) {
        if (all.has(key)) continue;
        const payload = JSON.parse(localStorage.getItem(key));
        if (payload) all.set(key, payload);
      }
    } catch { temporary = true; }
    return [...all].sort(([left], [right]) => left.localeCompare(right));
  }

  const deliveryWarnings = new Set();
  function updateDeliveryWarnings() {
    deliveryWarnings.clear();
    for (const [, note] of queued()) {
      deliveryWarnings.add(note.item.kind === "mark" ? "mark" : note.item.row || "");
    }
    renderStatus(deliveryWarnings.size > 0);
    const marks = byId("markSaveStatus");
    marks.hidden = !deliveryWarnings.has("mark");
    marks.textContent = marks.hidden ? "" : sendFailed;
  }

  window.addEventListener("specsheet-record", event => {
    if (remote) queue(event.detail.scope, event.detail.item);
  });

  function queue(scope, item) {
    const newest = queued().at(-1)?.[0].slice(queuePrefix.length);
    const latestInBrowser = Number.parseInt(newest, 10) || 0;
    lastQueued = Math.max(Date.now(), lastQueued + 1, latestInBrowser + 1);
    const nonce = crypto.getRandomValues(new Uint32Array(3)).join("-");
    const delivery = lastQueued + "-" + nonce;
    const key = queuePrefix + delivery;
    const payload = {scope,item,delivery};
    keepQueued(key, payload);
    sendQueued();
  }

  function keepQueued(key, payload) {
    try {
      localStorage.setItem(key,JSON.stringify(payload));
      pending.delete(key);
    } catch { pending.set(key,payload); temporary = true; }
  }

  function sendQueued() {
    if (!sending) {
      // Persist before asking for the lock so closing this tab leaves the record for the next one.
      const delivery = navigator.locks ? navigator.locks.request(queuePrefix, drain) : drain();
      sending = delivery.finally(() => { sending = null; updateDeliveryWarnings(); });
    }
    return sending;
  }

  async function drain() {
    for (let next; (next = queued().find(([, note]) => !note.refused));) {
      const [key, payload] = next;
      try {
        const response = await fetch("api/notes", {
          method:"POST", headers:{"Content-Type":"application/json"},
          body:JSON.stringify(payload), signal:AbortSignal.timeout(requestTimeout),
        });
        if (response.status >= 400 && response.status < 500 && response.status !== 429) {
          keepQueued(key, {...payload, refused:true});
          continue;
        }
        if (!response.ok) return;
        pending.delete(key);
        localStorage.removeItem(key);
      } catch {
        return;
      }
    }
  }
  async function pull() {
    let changed = false;
    await sendQueued();
    try {
      for (const from of new Set([scope, rowScope])) {
        const query = "api/notes?scope=" + encodeURIComponent(from) + (from === scope ? "&rows=1" : "");
        const r = await fetch(query, {
          cache: "no-store", signal: AbortSignal.timeout(requestTimeout),
        });
        if (!r.ok) throw 0;
        for (const item of await r.json()) {
          if ((from !== scope && !isRowNote(item)) || !valid(item)) continue;
          const key = identity(item);
          const previous = records.get(key);
          if (previous && JSON.stringify(previous) === JSON.stringify(item)) continue;
          records.set(key, item);
          changed = true;
        }
      }
      shared = "";
    } catch { shared = "共有先に接続できません。このブラウザだけに記録しています。"; }
    renderStatus(deliveryWarnings.size > 0);
    return changed;
  }
