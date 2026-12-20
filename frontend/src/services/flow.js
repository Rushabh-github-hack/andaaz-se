// Upload flow: create job -> upload to S3 -> start. Starts only when the user asks.
import { createJob, startJob, ApiError } from './api.js';
import { uploadToS3 } from './upload.js';

const START_TRIES = 4;
const START_WAIT_MS = 2000;
const sleep = (ms) => new Promise((r) => setTimeout(r, ms));

/** The start call can answer 503 TRY_AGAIN or drop; nothing has changed then, so ask again. */
async function startWithRetry(ctx, { startImpl = startJob, wait = sleep } = {}) {
  let last;
  for (let i = 0; i < START_TRIES; i += 1) {
    try {
      return await startImpl(ctx);
    } catch (err) {
      last = err;
      if (!(err instanceof ApiError) || !(err.isTransient || err.code === 'UPLOAD_MISSING')) throw err;
      await wait(START_WAIT_MS);
    }
  }
  throw last;
}

/**
 * onPhase: 'creating' | 'uploading' | 'starting'. onProgress: 0..1 from real byte counts.
 * Returns { jobId, token } once the job has been started.
 */
export async function submitJob(
  { demoCode, language, file, onPhase, onProgress, onCreated, signal },
  deps = {},
) {
  const create = deps.createImpl || createJob;
  const upload = deps.uploadImpl || uploadToS3;
  onPhase?.('creating');
  const job = await create({ demoCode, language, fileSize: file.size });
  const ctx = { jobId: job.job_id, token: job.job_token };
  onCreated?.(ctx);
  onPhase?.('uploading');
  await upload({ url: job.upload.url, fields: job.upload.fields, file, onProgress, signal });
  onPhase?.('starting');
  await startWithRetry(ctx, deps);
  return ctx;
}

export { startWithRetry };
