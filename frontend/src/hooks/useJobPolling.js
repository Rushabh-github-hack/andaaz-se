import { useCallback, useEffect, useRef, useState } from 'react';
import { createPoller } from '../services/poller.js';

/**
 * Polls one job. `state.phase`: 'running' | 'done' | 'failed' | 'gaveup' | 'lost'.
 * The poller is stopped when the component unmounts or the job changes.
 */
export function useJobPolling(ctx) {
  const [state, setState] = useState({ phase: 'running', job: null, noAnswer: false, error: null });
  const poller = useRef(null);

  useEffect(() => {
    if (!ctx) return undefined;
    setState({ phase: 'running', job: null, noAnswer: false, error: null });
    const p = createPoller({
      jobId: ctx.jobId,
      token: ctx.token,
      onJob: (job) =>
        setState({
          phase: job.status === 'DONE' ? 'done' : job.status === 'FAILED' ? 'failed' : 'running',
          job,
          noAnswer: false,
          error: job.error || null,
        }),
      onNoAnswer: () => setState((s) => ({ ...s, noAnswer: true })),
      onGiveUp: () => setState((s) => ({ ...s, phase: 'gaveup' })),
      onFatal: (err) => setState((s) => ({ ...s, phase: 'lost', error: { code: err.code } })),
    });
    poller.current = p;
    p.start();
    return () => p.stop();
  }, [ctx]);

  const checkAgain = useCallback(() => {
    setState((s) => ({ ...s, phase: 'running', noAnswer: false }));
    poller.current?.extend();
  }, []);

  return { ...state, checkAgain };
}
