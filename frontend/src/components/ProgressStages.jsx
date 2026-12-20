// Stage names are the backend's labels (design §7.2): Uploading → Listening to the cook →
// Writing the recipe → Ready. No percentage is shown: the backend gives none.
export const STAGES = [
  { status: 'CREATED', label: 'Uploading' },
  { status: 'TRANSCRIBING', label: 'Listening to the cook' },
  { status: 'BUILDING', label: 'Writing the recipe' },
  { status: 'DONE', label: 'Ready' },
];

export default function ProgressStages({ status }) {
  const current = Math.max(0, STAGES.findIndex((s) => s.status === status));
  return (
    <ol className="stages">
      {STAGES.map((s, i) => {
        const state = i < current ? 'done' : i === current ? 'now' : 'next';
        return (
          <li key={s.status} className={`stage stage--${state}`} aria-current={state === 'now' ? 'step' : undefined}>
            <span className="stage__dot" aria-hidden="true">{state === 'done' ? '✓' : i + 1}</span>
            <span className="stage__label">
              {s.label}
              <span className="sr-only">{state === 'done' ? ' (finished)' : state === 'now' ? ' (in progress)' : ' (waiting)'}</span>
            </span>
          </li>
        );
      })}
    </ol>
  );
}
