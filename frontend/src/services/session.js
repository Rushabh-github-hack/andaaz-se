// The job token lives in sessionStorage only (design §14.1): a reload continues
// the job, closing the tab ends it. The demo code is never stored anywhere.

const KEY = 'andaaz.job';

export function saveJob(jobId, token, store = sessionStorage) {
  try {
    store.setItem(KEY, JSON.stringify({ jobId, token }));
  } catch {
    /* storage unavailable: the job still runs, but a reload cannot resume it */
  }
}

export function loadJob(store = sessionStorage) {
  try {
    const raw = store.getItem(KEY);
    if (!raw) return null;
    const { jobId, token } = JSON.parse(raw);
    return typeof jobId === 'string' && typeof token === 'string' ? { jobId, token } : null;
  } catch {
    return null;
  }
}

export function clearJob(store = sessionStorage) {
  try {
    store.removeItem(KEY);
  } catch {
    /* ignore */
  }
}
