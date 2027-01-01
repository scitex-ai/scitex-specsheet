"use strict";

const newMemoThread = () => crypto.getRandomValues(new Uint32Array(4)).join("-");
const memoNumber = note => JSON.stringify([!!note.row, note.id]);
const memoKey = note => note.thread || memoNumber(note);
const legacyPlace = note => JSON.stringify([note.row || "", note.file, note.chapter, note.time]);
const legacyThread = note =>
  "legacy:" + JSON.stringify([memoNumber(note), legacyPlace(note), note.date, note.party, note.text]);

function groupMemos(notes, placed) {
  const legacy = new Map();
  const ordered = [...notes].sort((a, b) =>
    a.date.localeCompare(b.date) || (a.text < b.text ? -1 : Number(a.text > b.text)));
  const roots = new Map();
  for (const note of ordered) {
    if (note.thread || note.rev !== 1) continue;
    const number = memoNumber(note);
    roots.set(number, roots.has(number) ? null : note);
  }
  const grouped = ordered.map(note => {
    if (note.thread) return note;
    const number = memoNumber(note);
    const root = roots.get(number);
    if (root) return {...note, thread:legacyThread(root)};
    if (!legacy.has(number)) legacy.set(number, new Map());
    const branches = legacy.get(number);
    const preceding = note.rev > 1 ? [...branches.values()].filter(previous =>
      previous.rev + 1 === note.rev &&
      legacyPlace(placed(previous)) === legacyPlace(placed(note))) : [];
    // Old records did not name their predecessor. If the edit could belong
    // to multiple memos, keep it visible on its own.
    const thread = preceding.length === 1 ? preceding[0].thread : legacyThread(note);
    const groupedNote = {...note, thread};
    branches.set(thread, groupedNote);
    return groupedNote;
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

function numberLabel(note, japanese) {
  return String(note.id) + (note.occurrence ?
    (japanese ? "（同じ番号の" + note.occurrence + "件目）" : " (entry " + note.occurrence + ")") : "");
}
