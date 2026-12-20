// Every symbol comes with a word (design §7.4 rule 5): colour is never the only signal.
export const EVIDENCE = {
  said: { symbol: '🗣', label: 'Said by the cook' },
  ai: { symbol: '✎', label: 'Chosen or translated by AI' },
  code: { symbol: '⚙', label: 'Worked out by code' },
  none: { symbol: '?', label: 'Not stated' },
  check: { symbol: '⚠', label: 'Check this' },
};

export default function EvidenceBadge({ kind, children }) {
  const e = EVIDENCE[kind] || EVIDENCE.none;
  return (
    <span className={`badge badge--${kind}`}>
      <span aria-hidden="true">{e.symbol}</span>
      <span>{children || e.label}</span>
    </span>
  );
}
