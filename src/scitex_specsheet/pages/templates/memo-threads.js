"use strict";

const newMemoThread = () => crypto.getRandomValues(new Uint32Array(4)).join("-");
const memoNumber = note => JSON.stringify([!!note.row, note.id]);
const memoKey = note => note.thread || memoNumber(note);
function memoRecordKey(note) {
  const content = [note.rev, note.date, note.text];
  if (note.thread) return JSON.stringify(["thread", note.thread, ...content]);
  return JSON.stringify(["legacy", memoNumber(note), ...content, note.party || "",
    note.row || "", note.file || "", note.chapter || "", note.time ?? null]);
}
// Old letters only recorded the minute and the displayed number of seconds.
function letterMemoKey(note, currentRow) {
  const place = note.row ? ["row", currentRow(note)] : ["film", note.chapter, Math.floor(note.time)];
  return JSON.stringify([place, note.party, note.date.slice(0,16), note.text.trim()]);
}

const legacyThread = note =>
  "legacy:" + JSON.stringify([memoNumber(note), note.date, note.text]);

const legacyPlace = note => note.row ? ["row", note.row] : ["film", note.file, note.chapter, note.time];
const placedLegacyThread = note =>
  "legacy-place:" + JSON.stringify([legacyThread(note), legacyPlace(note), note.party]);

function groupMemos(notes, locate = note => note) {
  const ordered = [...notes].sort((a, b) =>
    a.date.localeCompare(b.date) || (a.text < b.text ? -1 : Number(a.text > b.text)));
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
  const oldId = note => {
    const key = legacyThread(note);
    return (places.get(key)?.size ?? 0) > 1 ? placedLegacyThread(locate(note)) : key;
  };
  for (const note of ordered) {
    if (note.thread) continue;
    const number = memoNumber(note);
    if (!first.has(number)) first.set(number, note);
    const id = oldId(note);
    for (const key of new Set([legacyThread(note), placedLegacyThread(note), id])) {
      if (!aliases.has(key)) aliases.set(key, new Map());
      aliases.get(key).set(id, location(note));
    }
    if (note.rev !== 1) continue;
    if (!roots.has(number)) roots.set(number, new Set());
    roots.get(number).add(id);
  }
  for (const note of ordered) {
    if (!note.thread || !note.predecessor) continue;
    const candidates = [...(aliases.get(note.predecessor) || [])];
    // An edit made before the second root arrived can still carry a short
    // predecessor. Resolve it against the edit location if there is a tie.
    const matches = candidates.length === 1 ? candidates : candidates.filter(([, at]) => at === location(note));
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
      const [root] = starts || [];
      const [owner] = [...(kept.get(number) || [])].sort();
      return {...note, thread:owner || root || legacyThread(first.get(number)), oldKey:placedLegacyThread(note)};
    }
    const id = oldId(note);
    const oldKey = placedLegacyThread(note);
    const owners = linked.get(id);
    if (owners?.size === 1) return {...note, thread:[...owners][0], oldKey};
    return {...note, thread:id, oldKey, uncertain:note.rev !== 1};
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

function importedMemos(incoming, existing, currentRow) {
  const recordKey = note => JSON.stringify([note.rev, note.date, note.text, note.party || "",
    ...(note.row ? ["row", currentRow(note)] : ["film", note.file, note.chapter, note.time])]);
  const known = new Map();
  const exact = new Set(existing.map(memoRecordKey));
  const ids = new Map();
  for (const note of existing) {
    const record = recordKey(note);
    if (!known.has(record)) known.set(record, new Set());
    known.get(record).add(note.thread);
    ids.set(note.thread, note.id);
  }
  const grouped = groupMemos(incoming, note => ({...note, row:currentRow(note)}));
  const matches = new Map();
  // 0.6.0 kept the words and time on import, but assigned its own number.
  for (const note of grouped) {
    if (!note.oldKey) continue;
    const before = known.get(recordKey(note));
    if (!before) continue;
    if (!matches.has(note.thread)) matches.set(note.thread, new Set());
    for (const thread of before) matches.get(note.thread).add(thread);
  }
  const owners = new Map();
  for (const sources of matches.values()) {
    for (const source of sources) owners.set(source, (owners.get(source) || 0) + 1);
  }
  let next = Math.max(0, ...ids.values()) + 1;
  const added = [];
  for (const note of grouped) {
    const matchesForThread = matches.get(note.thread);
    const [source] = matchesForThread || [];
    const thread = matchesForThread?.size === 1 && owners.get(source) === 1 ? source : note.thread;
    const candidate = {...note, thread};
    const recordId = memoRecordKey(candidate);
    if (exact.has(recordId)) continue;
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
