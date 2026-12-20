// Pure display helpers. Nothing here invents a value: a missing field stays missing.

export function formatBytes(n) {
  if (!Number.isFinite(n)) return '';
  if (n >= 1024 * 1024) return `${(n / (1024 * 1024)).toFixed(1)} MB`;
  return `${Math.max(1, Math.round(n / 1024))} KB`;
}

export function formatClock(seconds) {
  if (!Number.isFinite(seconds) || seconds < 0) return null;
  const s = Math.floor(seconds);
  return `${Math.floor(s / 60)}:${String(s % 60).padStart(2, '0')}`;
}

const UNIT_LABEL = { cup: 'cup', tsp: 'tsp', tbsp: 'tbsp', spoon: 'spoon' };

/**
 * Turns an amount object (design §9.5) into display parts.
 * `phrase` is always the cook's words when there are any. The number text is
 * built only from `value`, `value_max`, `unit` and `size`, as supplied.
 */
export function describeAmount(amount) {
  const a = amount && typeof amount === 'object' ? amount : {};
  const phrase = typeof a.heard === 'string' && a.heard ? a.heard : null;
  const unit = a.unit ? UNIT_LABEL[a.unit] || String(a.unit) : '';
  const size = a.size ? String(a.size) : '';
  const num = a.value ? (a.value_max ? `${a.value}–${a.value_max}` : String(a.value)) : '';
  const quantity = [num, unit].filter(Boolean).join(' ');
  const withSize = [size, quantity].filter(Boolean).join(' ');

  switch (a.status) {
    case 'stated':
      return { kind: 'stated', phrase, text: withSize || null, note: 'said by the cook' };
    case 'approximate':
      return { kind: 'approximate', phrase, text: withSize ? `about ${withSize}` : null, note: 'approximate' };
    case 'vague':
      return { kind: 'vague', phrase, text: null, note: 'vague: no number given' };
    case 'ambiguous':
      return { kind: 'ambiguous', phrase, text: null, note: AMBIGUOUS_REASON[a.reason] || 'unclear: no number shown' };
    case 'not_stated':
    default:
      return { kind: 'not_stated', phrase: null, text: null, note: 'amount not stated' };
  }
}

const AMBIGUOUS_REASON = {
  misheard: 'may be misheard, so no number is shown',
  unclear: 'unclear, so no number is shown',
  no_unit: 'a number with no unit, so none is shown',
  no_number: 'a unit with no number, so none is shown',
  two_amounts: 'two amounts together, so none is shown',
  option: 'an "or" choice, so none is shown',
};

export const CHECK_WORDS = {
  misheard: 'May be misheard (the recognizer was unsure of these words)',
  negation: 'Contains a "don\'t" or "not". Automatic checks can miss what it applies to',
  condition: 'Contains an "if" or "when". The step may depend on a condition',
  option: 'Contains an "or". The cook may be offering a choice',
  shared_amount: 'One amount may cover more than one ingredient',
  amount_unclear: 'The amount here was not clear enough to show as a number',
  maybe_missed: 'The cook may have said more here. Check the words and the video',
};

export function checkWord(code) {
  return CHECK_WORDS[code] || 'Please check this against the video';
}

/** Detail row (time, heat, done_when): never invents text for a missing one. */
export function describeDetail(detail) {
  const d = detail && typeof detail === 'object' ? detail : {};
  if (d.status === 'stated' && d.heard) return { kind: 'stated', text: d.heard, sentence: d.sentence || null };
  if (d.status === 'maybe_missed') {
    return { kind: 'maybe_missed', text: 'May have been said. Check the words', sentence: null };
  }
  return { kind: 'not_stated', text: 'Not stated', sentence: null };
}
