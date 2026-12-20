import EvidenceBadge from './EvidenceBadge.jsx';
import PlayButton from './PlayButton.jsx';
import { describeDetail, checkWord, formatClock } from '../utils/formatters.js';

const DETAILS = [
  ['time', 'Time'],
  ['heat', 'Heat'],
  ['done_when', 'Done when'],
];

function Detail({ label, detail, byId, onPlay }) {
  const d = describeDetail(detail);
  return (
    <div className={`detail detail--${d.kind}`}>
      <dt>{label}</dt>
      <dd>
        {d.kind === 'stated' && (
          <>
            <EvidenceBadge kind="said">Cook said</EvidenceBadge> <q lang="">{d.text}</q>
            <PlayButton sentence={byId.get(d.sentence)} onPlay={onPlay} label={`Play where the ${label.toLowerCase()} is said`} />
          </>
        )}
        {d.kind === 'maybe_missed' && <EvidenceBadge kind="check">{d.text}</EvidenceBadge>}
        {d.kind === 'not_stated' && <EvidenceBadge kind="none">Not stated</EvidenceBadge>}
      </dd>
    </div>
  );
}

export default function StepCard({ step, ingredients, byId, checksBySentence, onPlay }) {
  const range =
    step.start !== null && step.end !== null ? `${formatClock(step.start)}–${formatClock(step.end)}` : null;
  return (
    <li className="step card">
      <header className="step__head">
        <span className="step__n" aria-hidden="true">{step.n}</span>
        <h3 className="step__title">Step {step.n}</h3>
        {range && <span className="step__range">{range}</span>}
      </header>

      <ol className="step__sentences">
        {step.sentences.map((s) => {
          const checks = checksBySentence.get(s.id);
          return (
            <li key={s.id} className={checks ? 'sentence sentence--flag' : 'sentence'}>
              <p className="sentence__text" lang="">{s.text}</p>
              <PlayButton sentence={s} onPlay={onPlay} label="Play this sentence" />
              {checks && (
                <ul className="checks">
                  {[...new Set(checks)].map((c) => (
                    <li key={c}>
                      <EvidenceBadge kind="check">Check this</EvidenceBadge> {checkWord(c)}
                    </li>
                  ))}
                </ul>
              )}
            </li>
          );
        })}
      </ol>

      <dl className="details">
        {DETAILS.map(([key, label]) => (
          <Detail key={key} label={label} detail={step[key]} byId={byId} onPlay={onPlay} />
        ))}
      </dl>

      {ingredients.length > 0 && (
        <p className="step__ings">
          <span className="step__ings-label">Ingredients in this step:</span>{' '}
          {ingredients.map((i) => i.heard).join(' · ')}
        </p>
      )}
    </li>
  );
}
