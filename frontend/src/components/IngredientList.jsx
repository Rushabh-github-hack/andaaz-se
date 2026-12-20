import EvidenceBadge from './EvidenceBadge.jsx';
import PlayButton from './PlayButton.jsx';
import { describeAmount, checkWord } from '../utils/formatters.js';

function Amount({ amount }) {
  const a = describeAmount(amount);
  return (
    <div className={`amount amount--${a.kind}`}>
      {a.kind === 'not_stated' ? (
        <EvidenceBadge kind="none">Amount not stated</EvidenceBadge>
      ) : (
        <>
          {a.text && <span className="amount__value">{a.text}</span>}
          {a.phrase && (
            <span className="amount__phrase">
              <EvidenceBadge kind="said">Cook said</EvidenceBadge> <q lang="">{a.phrase}</q>
            </span>
          )}
          <span className="amount__note">{a.note}</span>
        </>
      )}
    </div>
  );
}

export default function IngredientList({ ingredients, byId, onPlay }) {
  return (
    <ul className="ingredients">
      {ingredients.map((ing, i) => {
        const sentence = byId.get(ing.sentence);
        const checks = Array.isArray(ing.check) ? ing.check : [];
        const hasName = typeof ing.name_en === 'string' && ing.name_en.trim() !== '';
        return (
          <li key={`${ing.sentence}-${i}`} className="ingredient">
            <div className="ingredient__head">
              <span className="ingredient__heard">
                <EvidenceBadge kind="said">Cook said</EvidenceBadge> <q lang="">{ing.heard}</q>
              </span>
              {hasName && ing.name_en.trim().toLowerCase() !== String(ing.heard).trim().toLowerCase() && (
                <span className="ingredient__name">
                  <EvidenceBadge kind="ai">English name</EvidenceBadge> <strong>{ing.name_en}</strong>
                  <span className="ingredient__caveat">AI's name, not checked</span>
                </span>
              )}
              {hasName && ing.name_en.trim().toLowerCase() === String(ing.heard).trim().toLowerCase() && (
                <span className="ingredient__name">
                  <strong>{ing.name_en}</strong>
                </span>
              )}
            </div>
            <Amount amount={ing.amount} />
            {checks.length > 0 && (
              <ul className="checks">
                {[...new Set(checks)].map((c) => (
                  <li key={c}>
                    <EvidenceBadge kind="check">Check this</EvidenceBadge> {checkWord(c)}
                  </li>
                ))}
              </ul>
            )}
            <PlayButton sentence={sentence} onPlay={onPlay} label={`Play where "${ing.heard}" is said`} />
          </li>
        );
      })}
    </ul>
  );
}
