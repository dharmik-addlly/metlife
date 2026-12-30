// One instance per isolated demo. The caller owns authorization, normalization,
// business state and visible effects. Never compare against mutable display rows.
window.previewIntake = ({fields, key, subject, withdrawn}) => {
  const names = [...new Set(fields)];
  if (!key || !names.includes(key) || (subject && !names.includes(subject))) {
    throw new Error("Include the identity fields in the intake contract.");
  }
  const originals = new Map();
  const conflicts = [];
  const withdrawals = new Set();
  const identified = value => value != null && String(value).trim() !== "";
  const withdraw = value => {
    if (identified(value)) withdrawals.add(value);
  };
  const accept = input => {
    const row = Object.freeze(Object.fromEntries(names.map(name => {
      const value = input[name];
      if (value !== null && !["string", "number", "boolean", "undefined"].includes(typeof value)) {
        throw new Error("Intake fields must be normalized scalar values.");
      }
      return [name, value];
    })));
    const id = row[key];
    if (!identified(id)) throw new Error("An intake record needs an identity.");
    const original = originals.get(id);
    const person = subject ? (original || row)[subject] : id;
    // A conflicting submission cannot grant authority over a different subject.
    // The original subject remains protected even if this repeat changes identity.
    const revoked = Boolean(withdrawn?.(row));
    if (revoked) withdraw(person);
    const blocked = revoked || withdrawals.has(person);
    if (!original) {
      originals.set(id, row);
      return {kind: "new", original: row, person, blocked};
    }
    if (names.every(name => Object.is(original[name], row[name]))) {
      return {kind: "repeat", original, person, blocked};
    }
    const conflict = Object.freeze({original, submitted: row});
    conflicts.push(conflict);
    return {kind: "conflict", ...conflict, person, blocked};
  };
  return {accept, withdraw, conflicts: () => conflicts.slice()};
};
