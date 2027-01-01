"use strict";

const newMemoThread = () => crypto.getRandomValues(new Uint32Array(4)).join("-");
const memoNumber = note => JSON.stringify([!!note.row, note.id]);
const memoKey = note => note.thread || memoNumber(note);
const legacyThread = note =>
  "legacy:" + JSON.stringify([memoNumber(note), note.date, note.text]);

function groupMemos(notes) {
  const ordered = [...notes].sort((a, b) =>
    a.date.localeCompare(b.date) || (a.text < b.text ? -1 : Number(a.text > b.text)));
  const first = new Map();
  const roots = new Map();
  const linked = new Map();
  for (const note of ordered) {
    if (note.thread && note.predecessor) {
      if (!linked.has(note.predecessor)) linked.set(note.predecessor, new Set());
      linked.get(note.predecessor).add(note.thread);
    }
    if (note.thread) continue;
    const number = memoNumber(note);
    if (!first.has(number)) first.set(number, note);
    if (note.rev !== 1) continue;
    if (!roots.has(number)) roots.set(number, new Set());
    roots.get(number).add(legacyThread(note));
  }
  const kept = new Map();
  for (const note of ordered) {
    if (note.thread || (roots.get(memoNumber(note))?.size ?? 0) > 1) continue;
    const owners = linked.get(legacyThread(note));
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
      return {...note, thread:owner || root || legacyThread(first.get(number)), oldKey:legacyThread(note)};
    }
    const oldKey = legacyThread(note);
    const owners = linked.get(oldKey);
    if (owners?.size === 1) return {...note, thread:[...owners][0], oldKey};
    return {...note, thread:oldKey, oldKey, uncertain:note.rev !== 1};
  });
  const numbers = new Map();
  for (const note of grouped) {
    const number = memoNumber(note);
    if (!numbers.has(number)) numbers.set(number, new Set());
    numbers.get(number).add(note.thread);
  }
  return grouped.map(note => {
    const peers = [...numbers.get(memoNumber(note))];
    return peers.length === 1 ? note : {...note, occurrence:peers.indexOf(note.thread) + 1};
  });
}

function importedMemos(incoming, existing, currentRow) {
  const recordKey = note => JSON.stringify([note.date, note.text, !!note.row, currentRow(note) || ""]);
  const known = new Map();
  const ids = new Map();
  for (const note of existing) {
    const record = recordKey(note);
    if (!known.has(record)) known.set(record, new Set());
    known.get(record).add(note.thread);
    ids.set(note.thread, note.id);
  }
  const grouped = groupMemos(incoming);
  const matches = new Map();
  // 0.6.0 kept the words and time on import, but assigned its own number.
  for (const note of grouped) {
    if (!note.oldKey) continue;
    const before = known.get(recordKey(note));
    if (!before) continue;
    if (!matches.has(note.thread)) matches.set(note.thread, new Set());
    for (const thread of before) matches.get(note.thread).add(thread);
  }
  let next = Math.max(0, ...ids.values()) + 1;
  const added = [];
  for (const note of grouped) {
    const record = recordKey(note);
    const before = known.get(record);
    const matchesForThread = matches.get(note.thread);
    const thread = matchesForThread?.size === 1 ? [...matchesForThread][0] : note.thread;
    if (before?.has(thread) || (note.oldKey && before?.size)) continue;
    if (!ids.has(thread)) ids.set(thread, next++);
    added.push({...note, id:ids.get(thread), thread});
    if (!known.has(record)) known.set(record, new Set());
    known.get(record).add(thread);
  }
  return added;
}

function numberLabel(note) {
  return String(note.id) + (note.occurrence ?
    "（同じ番号の" + note.occurrence + "件目）" : "");
}
