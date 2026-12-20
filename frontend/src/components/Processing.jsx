import { useEffect, useRef, useState } from 'react';
import ProgressStages from './ProgressStages.jsx';
import ErrorMessage from './ErrorMessage.jsx';
import { useJobPolling } from '../hooks/useJobPolling.js';
import { messageFor } from '../utils/errors.js';
import { startJob } from '../services/api.js';

export default function Processing({ ctx, onDone, onRestart }) {
  const { phase, job, noAnswer, error, checkAgain } = useJobPolling(ctx);

  // After a reload the job may still be CREATED if the start call never went out.
  // Calling start again is safe (design §11.2): it starts nothing twice.
  const restarted = useRef(false);
  const [startError, setStartError] = useState(null);
  useEffect(() => {
    if (job?.status === 'CREATED' && !restarted.current) {
      restarted.current = true;
      startJob(ctx).catch((e) => {
        if (e?.code === 'UPLOAD_MISSING') setStartError(e);
      });
    }
  }, [job, ctx]);

  useEffect(() => {
    if (phase === 'done' && job?.recipe) onDone(job);
  }, [phase, job, onDone]);

  const status = job?.status || 'TRANSCRIBING';
  const label = job?.label || 'Listening to the cook';

  if (phase === 'failed' || phase === 'lost' || startError) {
    return (
      <div className="page page--narrow">
        <section className="card state-card">
          <h1 className="h2">We couldn't finish this one</h1>
          <ErrorMessage>{messageFor(startError || error)}</ErrorMessage>
          <button type="button" className="btn btn--primary" onClick={onRestart}>
            Start again
          </button>
        </section>
      </div>
    );
  }

  if (phase === 'gaveup') {
    return (
      <div className="page page--narrow">
        <section className="card state-card">
          <h1 className="h2">We've stopped checking</h1>
          <p>
            This is taking longer than expected. Your recipe may still be on its way. Checking again asks for up to
            five more minutes. It never starts a second job.
          </p>
          <div className="form__actions">
            <button type="button" className="btn btn--primary" onClick={checkAgain}>
              Check again
            </button>
            <button type="button" className="btn btn--quiet" onClick={onRestart}>
              Start again
            </button>
          </div>
        </section>
      </div>
    );
  }

  return (
    <div className="page page--narrow">
      <section className="card state-card">
        <p className="eyebrow">Working on it</p>
        <h1 className="h2" role="status" aria-live="polite">
          {phase === 'done' ? 'Ready' : label}
        </h1>
        <ProgressStages status={status} />
        <div className="pot" aria-hidden="true">
          <span /><span /><span />
        </div>
        <p>Keep this page open. This usually takes a few minutes.</p>
        {noAnswer && (
          <ErrorMessage tone="info">
            We haven't had an answer for a minute. We're still trying; nothing has been lost.
          </ErrorMessage>
        )}
        <p className="hint">A reload keeps the job going. Closing this tab ends it.</p>
      </section>
    </div>
  );
}
