import EvidenceBadge from './EvidenceBadge.jsx';

export default function EvidenceLegend() {
  return (
    <section className="legend" aria-label="What the marks mean">
      <h2 className="legend__title">How to read this</h2>
      <ul className="legend__list">
        {['said', 'ai', 'code', 'none', 'check'].map((k) => (
          <li key={k}>
            <EvidenceBadge kind={k} />
          </li>
        ))}
      </ul>
    </section>
  );
}
