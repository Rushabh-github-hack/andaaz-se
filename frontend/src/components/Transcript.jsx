import { useState } from 'react';
import SentenceList from './SentenceList.jsx';

/** The full transcript, rendered only once opened so a long one costs nothing until needed. */
export default function Transcript({ sentences, onPlay }) {
  const [open, setOpen] = useState(false);
  return (
    <details className="card transcript" onToggle={(e) => setOpen(e.currentTarget.open)}>
      <summary>Full transcript ({sentences.length} sentences)</summary>
      {open && <SentenceList sentences={sentences} onPlay={onPlay} empty="The transcript is empty." />}
    </details>
  );
}
