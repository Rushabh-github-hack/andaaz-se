import { formatClock } from '../utils/formatters.js';
import { seekTime } from '../utils/recipe.js';

/** Seeks the one video player to a sentence. Disabled when the time is not valid. */
export default function PlayButton({ sentence, onPlay, label = 'Play' }) {
  const t = seekTime(sentence);
  const clock = formatClock(t);
  if (t === null) return null;
  return (
    <button
      type="button"
      className="play"
      onClick={() => onPlay(t)}
      aria-label={`${label} from ${clock}`}
    >
      <span aria-hidden="true">▶</span>
      <span>{clock}</span>
    </button>
  );
}
