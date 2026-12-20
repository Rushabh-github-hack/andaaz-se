// Defensive reader for the h1 recipe (design §12.2). Missing or malformed optional
// fields become empty lists, never invented values.

const arr = (v) => (Array.isArray(v) ? v : []);

export function normalizeRecipe(raw) {
  const r = raw && typeof raw === 'object' ? raw : {};
  const sentences = arr(r.sentences).filter((s) => s && typeof s.id === 'string' && typeof s.text === 'string');
  const byId = new Map(sentences.map((s) => [s.id, s]));
  const pick = (ids) => arr(ids).map((id) => byId.get(id)).filter(Boolean);

  const checksBySentence = new Map();
  arr(r.please_check).forEach((p) => {
    if (!p || typeof p.sentence !== 'string') return;
    const list = checksBySentence.get(p.sentence) || [];
    list.push(p.reason);
    checksBySentence.set(p.sentence, list);
  });

  const steps = arr(r.steps).map((st, i) => ({
    n: Number.isFinite(st?.n) ? st.n : i + 1,
    sentences: pick(st?.sentences),
    start: Number.isFinite(st?.start) ? st.start : null,
    end: Number.isFinite(st?.end) ? st.end : null,
    time: st?.time,
    heat: st?.heat,
    done_when: st?.done_when,
  }));

  return {
    version: r.version,
    organizedBy: r.organized_by === 'ai' ? 'ai' : 'code',
    language: r.language,
    sentences,
    byId,
    ingredients: arr(r.ingredients).filter((x) => x && typeof x === 'object'),
    steps,
    tips: pick(r.tips),
    other: pick(r.other),
    pleaseCheck: arr(r.please_check).filter((p) => p && byId.has(p.sentence)),
    checksBySentence,
  };
}

/** A start time the player may seek to; anything else disables the button. */
export function seekTime(sentence) {
  return sentence && Number.isFinite(sentence.start) && sentence.start >= 0 ? sentence.start : null;
}
