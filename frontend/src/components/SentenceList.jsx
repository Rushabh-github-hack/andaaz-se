import PlayButton from './PlayButton.jsx';

/** A plain list of the cook's sentences with play buttons. */
export default function SentenceList({ sentences, onPlay, empty }) {
  if (!sentences.length) return <p className="empty">{empty}</p>;
  return (
    <ul className="plain-list">
      {sentences.map((s) => (
        <li key={s.id} className="sentence">
          <p className="sentence__text" lang="">{s.text}</p>
          <PlayButton sentence={s} onPlay={onPlay} label="Play this sentence" />
        </li>
      ))}
    </ul>
  );
}
