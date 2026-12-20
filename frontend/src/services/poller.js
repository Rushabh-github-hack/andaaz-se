// Polling rules from design §7.2 and §8.7, kept free of React so they can be tested.
//  - ask again 5 s after each answer; 15 s after a failed request, a 429 or a 503
//  - after 1 minute without an answer, say so and keep trying
//  - after 22 minutes, stop ("We've stopped checking"); "Check again" polls up to 5 more minutes
//  - never two requests at once; a transient failure never marks the job failed

import { getJob } from './api.js';

export const POLL_MS = 5000;
export const RETRY_MS = 15000;
export const NO_ANSWER_MS = 60 * 1000;
export const GIVE_UP_MS = 22 * 60 * 1000;
export const EXTRA_MS = 5 * 60 * 1000;

const FINAL = new Set(['DONE', 'FAILED']);

export function createPoller({
  jobId,
  token,
  onJob,
  onNoAnswer,
  onGiveUp,
  onFatal,
  call = getJob,
  now = () => Date.now(),
  setTimer = setTimeout,
  clearTimer = clearTimeout,
}) {
  let timer = null;
  let busy = false;
  let stopped = false;
  let deadline = now() + GIVE_UP_MS;
  let lastAnswerAt = now();
  let noAnswerShown = false;

  function schedule(ms) {
    if (stopped) return;
    clearTimer(timer);
    timer = setTimer(tick, ms);
  }

  async function tick() {
    if (stopped || busy) return;
    if (now() >= deadline) {
      stopped = true;
      onGiveUp?.();
      return;
    }
    busy = true;
    let delay = POLL_MS;
    try {
      const job = await call({ jobId, token });
      if (stopped) return;
      lastAnswerAt = now();
      noAnswerShown = false;
      onJob(job);
      if (FINAL.has(job.status)) {
        stopped = true;
        return;
      }
    } catch (err) {
      if (stopped) return;
      if (err?.code === 'NOT_FOUND' || err?.status === 404) {
        stopped = true;
        onFatal?.(err);
        return;
      }
      if (!(err?.isTransient ?? true)) {
        // An answer we cannot work with (for example 401): stop, do not guess.
        stopped = true;
        onFatal?.(err);
        return;
      }
      delay = RETRY_MS;
      if (!noAnswerShown && now() - lastAnswerAt >= NO_ANSWER_MS) {
        noAnswerShown = true;
        onNoAnswer?.();
      }
    } finally {
      busy = false;
    }
    schedule(delay);
  }

  return {
    start() {
      stopped = false;
      schedule(0);
    },
    /** "Check again": up to 5 more minutes of ordinary polling. */
    extend() {
      deadline = now() + EXTRA_MS;
      noAnswerShown = false;
      lastAnswerAt = now();
      stopped = false;
      schedule(0);
    },
    stop() {
      stopped = true;
      clearTimer(timer);
    },
  };
}
