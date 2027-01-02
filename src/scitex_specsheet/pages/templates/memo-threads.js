"use strict";

const randomMemoId = () => crypto.getRandomValues(new Uint32Array(4)).join("-");
const newMemoThread = () => "memo:" + randomMemoId();
const memoNumber = note => JSON.stringify([!!note.row, note.id]);
const memoKey = note => note.thread || memoNumber(note);
function memoRecordKey(note) {
  const content = [note.rev, note.date, note.text];
  if (note.thread) {
    const thread = shortLegacyId(note) ? qualifyLegacyId(note.thread, note) : note.thread;
    return JSON.stringify(["thread", thread, ...content]);
  }
  return JSON.stringify(["legacy", memoNumber(note), ...content, note.party || "",
    note.row || "", note.file || "", note.chapter || "", note.time ?? null]);
}
const legacyThread = note =>
  "legacy:" + JSON.stringify([memoNumber(note), note.date, note.text]);

const legacyPlace = note => note.row ? ["row", note.row] : ["film", note.file, note.chapter, note.time];
const LEGACY_PLACE = "legacy-place:";
const shortLegacyId = note => typeof note.thread === "string" &&
  note.thread.startsWith("legacy:");
const qualifyLegacyId = (id, note) =>
  LEGACY_PLACE + JSON.stringify([id, legacyPlace(note), note.party]);
const placedLegacyThread = note => qualifyLegacyId(legacyThread(note), note);

// The old number, words and time can be the same on two devices.
// The first record also identifies its row or film position and writer.
function locatedLegacyId(note, locate) {
  const id = note.thread;
  if (shortLegacyId(note)) return qualifyLegacyId(id, note.row ? locate(note) : note);
  if (!note.row || typeof id !== "string" || !id.startsWith(LEGACY_PLACE)) return id;
  try {
    const [original, place, party] = JSON.parse(id.slice(LEGACY_PLACE.length));
    if (place[0] === "row") {
      const row = locate({...note, row:place[1]}).row;
      if (row !== place[1]) return LEGACY_PLACE + JSON.stringify([original, ["row", row], party]);
    }
  } catch { /* Leave an unrecognized identifier intact. */ }
  return id;
}

function groupMemos(notes, locate = note => note) {
  const ordered = notes.map(note => note.thread ? {...note, thread:locatedLegacyId(note, locate)} : note)
    .sort((a, b) => a.date.localeCompare(b.date) || (a.text < b.text ? -1 : Number(a.text > b.text)));
  const first = new Map();
  const roots = new Map();
  const linked = new Map();
  const aliases = new Map();
  const places = new Map();
  const location = note => JSON.stringify(legacyPlace(locate(note)));
  // Copies with different row names can still share one resolved location.
  for (const note of ordered) {
    if (note.thread || note.rev !== 1) continue;
    const key = legacyThread(note);
    if (!places.has(key)) places.set(key, new Set());
    places.get(key).add(placedLegacyThread(locate(note)));
  }
  const anchored = note => placedLegacyThread(note.row ? locate(note) : note);
  const oldId = note => {
    const key = legacyThread(note);
    return (places.get(key)?.size ?? 0) > 1 ? placedLegacyThread(locate(note)) : key;
  };
  for (const note of ordered) {
    if (note.thread) continue;
    const number = memoNumber(note);
    if (!first.has(number)) first.set(number, note);
    const id = oldId(note);
    for (const key of new Set([legacyThread(note), placedLegacyThread(note), anchored(note), id])) {
      if (!aliases.has(key)) aliases.set(key, new Map());
      aliases.get(key).set(id, {at:location(note), party:note.party});
    }
    if (note.rev !== 1) continue;
    if (!roots.has(number)) roots.set(number, new Map());
    if (!roots.get(number).has(id)) roots.get(number).set(id, anchored(note));
  }
  for (const note of ordered) {
    if (!note.thread || typeof note.predecessor !== "string") continue;
    const candidates = [...(aliases.get(note.predecessor) || [])];
    // An edit made before the second root arrived can still carry a short
    // predecessor. Resolve it against the edit location if there is a tie.
    const short = note.predecessor.startsWith("legacy:");
    const matches = candidates.length === 1 && !short ? candidates :
      candidates.filter(([, source]) => source.at === location(note) && (!short || source.party === note.party));
    if (matches.length !== 1) continue;
    const [[id]] = matches;
    if (!linked.has(id)) linked.set(id, new Set());
    linked.get(id).add(note.thread);
  }
  const kept = new Map();
  for (const note of ordered) {
    if (note.thread || (roots.get(memoNumber(note))?.size ?? 0) > 1) continue;
    const owners = linked.get(oldId(note));
    if (!owners?.size) continue;
    const number = memoNumber(note);
    if (!kept.has(number)) kept.set(number, new Set());
    for (const thread of owners) kept.get(number).add(thread);
  }
  const merged = new Map();
  for (const owners of kept.values()) {
    const [thread] = [...owners].sort();
    for (const owner of owners) merged.set(owner, thread);
  }
  const grouped = ordered.map(note => {
    if (note.thread) return {...note, thread:merged.get(note.thread) || note.thread};
    const number = memoNumber(note);
    const starts = roots.get(number);
    if ((starts?.size ?? 0) < 2) {
      const [root] = starts?.values() || [];
      const [owner] = [...(kept.get(number) || [])].sort();
      return {...note, thread:owner || root || anchored(first.get(number)), oldKey:placedLegacyThread(note)};
    }
    const id = oldId(note);
    const oldKey = placedLegacyThread(note);
    const owners = linked.get(id);
    if (owners?.size === 1) return {...note, thread:[...owners][0], oldKey};
    return {...note, thread:starts.get(id) || anchored(note), oldKey, uncertain:note.rev !== 1};
  });
  const numbers = new Map();
  const choices = new Map();
  for (const note of grouped) {
    const number = memoNumber(note);
    if (!numbers.has(number)) numbers.set(number, new Set());
    numbers.get(number).add(note.thread);
    if (!note.oldKey) continue;
    if (!choices.has(note.thread)) choices.set(note.thread, new Set());
    const keys = choices.get(note.thread);
    keys.add(legacyThread(note));
    keys.add(note.oldKey);
    keys.add(placedLegacyThread(locate(note)));
    keys.add("choice:" + note.oldKey);
  }
  return grouped.map(note => {
    const peers = [...numbers.get(memoNumber(note))];
    return {...note, legacyChoices:[...(choices.get(note.thread) || [])],
      ...(peers.length > 1 ? {occurrence:peers.indexOf(note.thread) + 1} : {})};
  });
}

// Before 0.6.2 a local number or a generated 0.6.1 ID could change on
// import. Letters also kept only minutes and whole seconds of film position.
function oldMemoKey(note, currentRow) {
  const at = note.row ? ["row", currentRow(note)] :
    ["film", note.file, note.chapter, Math.floor(note.time)];
  const words = note.text.split("\n").map(line => line.trimEnd()).join("\n").trim();
  return words ? JSON.stringify([at, note.party || "", words, note.date.slice(0,16)]) : null;
}

function isOldMemo(note) {
  const thread = note.thread;
  return Boolean(note.oldKey || (typeof thread === "string" &&
    (thread.startsWith(LEGACY_PLACE) || /^\d+(?:-\d+){3}$/.test(thread))));
}

function legacyOrigin(note, currentRow) {
  if (typeof note.thread !== "string" || !note.thread.startsWith(LEGACY_PLACE)) return null;
  try {
    const [id, place, party] = JSON.parse(note.thread.slice(LEGACY_PLACE.length));
    if (!id.startsWith("legacy:")) return null;
    const [, date, text] = JSON.parse(id.slice("legacy:".length));
    const at = place[0] === "row" ? {row:place[1]} :
      {file:place[1], chapter:place[2], time:place[3]};
    return oldMemoKey({...at, party, date, text}, currentRow);
  } catch { return null; }
}

function importedMemos(incoming, existing, currentRow) {
  const known = new Map();
  const seen = new Set();
  const exact = new Set(existing.map(memoRecordKey));
  const ids = new Map();
  const keys = note => [oldMemoKey(note, currentRow), legacyOrigin(note, currentRow)];
  for (const note of existing) {
    ids.set(note.thread, note.id);
    if (!isOldMemo(note)) continue;
    seen.add(oldMemoKey(note, currentRow));
    for (const key of keys(note)) {
      if (!key) continue;
      if (!known.has(key)) known.set(key, new Set());
      known.get(key).add(note.thread);
    }
  }
  const grouped = groupMemos(incoming, note => ({...note, row:currentRow(note)}));
  const matches = new Map();
  for (const note of grouped) {
    if (!isOldMemo(note) || ids.has(note.thread)) continue;
    for (const key of keys(note)) {
      const before = known.get(key);
      if (!before) continue;
      if (!matches.has(note.thread)) matches.set(note.thread, new Set());
      for (const thread of before) matches.get(note.thread).add(thread);
    }
  }
  let next = Math.max(0, ...ids.values()) + 1;
  const added = [];
  for (const note of grouped) {
    const matchesForThread = matches.get(note.thread);
    const [source] = matchesForThread || [];
    const thread = matchesForThread?.size === 1 ? source : note.thread;
    const candidate = {...note, thread};
    const recordId = memoRecordKey(candidate);
    const key = isOldMemo(note) ? oldMemoKey(note, currentRow) : null;
    if (exact.has(recordId) || (key && seen.has(key))) continue;
    if (key) seen.add(key);
    if (!ids.has(thread)) ids.set(thread, next++);
    exact.add(recordId);
    added.push({...candidate, id:ids.get(thread)});
  }
  return added;
}

function numberLabel(note) {
  return String(note.id) + (note.occurrence ?
    "（同じ番号の" + note.occurrence + "件目）" : "");
}
