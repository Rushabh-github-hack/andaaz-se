import { describe, expect, it, vi } from 'vitest';
import { checkFileBasics, checkVideoFacts, checkForm } from '../src/utils/validators.js';
import { describeAmount, describeDetail } from '../src/utils/formatters.js';
import { messageFor } from '../src/utils/errors.js';
import { normalizeRecipe } from '../src/utils/recipe.js';
import { createJob, startJob, getJob, ApiError } from '../src/services/api.js';
import { uploadToS3, buildForm } from '../src/services/upload.js';
import { submitJob, startWithRetry } from '../src/services/flow.js';
import { createPoller, POLL_MS, RETRY_MS, GIVE_UP_MS } from '../src/services/poller.js';
import { saveJob, loadJob, clearJob } from '../src/services/session.js';

const file = (over = {}) => ({ name: 'a.mp4', type: 'video/mp4', size: 1000, ...over });

describe('validators', () => {
  it('accepts a normal mp4', () => expect(checkFileBasics(file())).toBeNull());
  it('refuses non-mp4, empty and over 100 MB', () => {
    expect(checkFileBasics(file({ name: 'a.mov', type: 'video/quicktime' }))).toMatch(/MP4/);
    expect(checkFileBasics(file({ size: 0 }))).toMatch(/empty/);
    expect(checkFileBasics(file({ size: 100 * 1024 * 1024 + 1 }))).toMatch(/100 MB/);
  });
  it('checks what the browser learns from the video', () => {
    expect(checkVideoFacts({ duration: NaN, videoWidth: 640 })).toMatch(/length/);
    expect(checkVideoFacts({ duration: 60, videoWidth: 0 })).toMatch(/no picture/);
    expect(checkVideoFacts({ duration: 301, videoWidth: 640 })).toMatch(/5 minutes/);
    expect(checkVideoFacts({ duration: 300, videoWidth: 640 })).toBeNull();
  });
  it('requires code, file and consent', () => {
    expect(Object.keys(checkForm({ demoCode: ' ', file: null, consent: false })).sort()).toEqual(['consent', 'demoCode', 'file']);
    expect(checkForm({ demoCode: 'x', file: file(), consent: true })).toEqual({});
  });
});

describe('amounts', () => {
  const base = { reason: null, value: null, value_max: null, unit: null, size: null };
  it('shows value with the cook phrase', () => {
    const a = describeAmount({ ...base, status: 'stated', heard: 'आधा कप', value: '1/2', unit: 'cup' });
    expect(a.text).toBe('1/2 cup');
    expect(a.phrase).toBe('आधा कप');
  });
  it('keeps ranges and size as supplied', () => {
    expect(describeAmount({ ...base, status: 'approximate', heard: '10-12', value: '10', value_max: '12' }).text).toBe('about 10–12');
    expect(describeAmount({ ...base, status: 'stated', heard: 'do medium', value: '2', size: 'medium' }).text).toBe('medium 2');
  });
  it('never invents a number for vague or ambiguous', () => {
    expect(describeAmount({ ...base, status: 'vague', heard: 'थोड़ा सा' }).text).toBeNull();
    const amb = describeAmount({ ...base, status: 'ambiguous', reason: 'misheard', heard: 'एक चम्मच' });
    expect(amb.text).toBeNull();
    expect(amb.phrase).toBe('एक चम्मच');
  });
  it('survives missing and malformed input', () => {
    expect(describeAmount(undefined).kind).toBe('not_stated');
    expect(describeAmount('junk').kind).toBe('not_stated');
    expect(describeDetail(null).kind).toBe('not_stated');
    expect(describeDetail({ status: 'maybe_missed' }).kind).toBe('maybe_missed');
  });
});

describe('recipe normalizer', () => {
  it('copes with an empty object', () => {
    const r = normalizeRecipe({});
    expect(r.steps).toEqual([]);
    expect(r.organizedBy).toBe('code');
  });
  it('drops references to unknown sentences instead of inventing text', () => {
    const r = normalizeRecipe({ sentences: [{ id: 'u1', text: 'x', start: 1 }], steps: [{ n: 1, sentences: ['u1', 'u9'] }], please_check: [{ sentence: 'u9', reason: 'negation' }] });
    expect(r.steps[0].sentences.map((s) => s.id)).toEqual(['u1']);
    expect(r.pleaseCheck).toEqual([]);
  });
});

describe('error messages', () => {
  it('maps backend codes to plain English', () => {
    for (const c of ['BAD_DEMO_CODE', 'FILE_TOO_LARGE', 'DAILY_LIMIT', 'JOBS_DISABLED', 'RATE_LIMITED', 'NETWORK', 'BUILD_FAILED']) {
      expect(messageFor({ code: c })).not.toMatch(/AWS|Lambda|Traceback|Exception/);
    }
    expect(messageFor({ code: 'SOMETHING_NEW' })).toMatch(/went wrong/);
    expect(messageFor({ kind: 'network' })).toMatch(/interrupted/);
  });
});

function mockFetch(status, body) {
  return vi.fn().mockResolvedValue({ ok: status < 400, status, json: async () => body });
}

describe('api client', () => {
  it('sends the demo code only to POST /jobs, with the exact body', async () => {
    vi.stubEnv('VITE_API_BASE_URL', 'https://api.test/');
    const f = mockFetch(201, { job_id: 'j', job_token: 't', upload: { url: 'https://s3.test', fields: { key: 'k' } } });
    await createJob({ demoCode: 'secret-code', language: 'hi_mixed', fileSize: 42 }, f);
    const [url, init] = f.mock.calls[0];
    expect(url).toBe('https://api.test/jobs');
    expect(init.method).toBe('POST');
    expect(init.headers['X-Demo-Code']).toBe('secret-code');
    expect(JSON.parse(init.body)).toEqual({ language: 'hi_mixed', file_size: 42, permission_confirmed: true });
    expect(url).not.toMatch(/secret-code/);
  });
  it('sends the token only as a header, never in the URL', async () => {
    vi.stubEnv('VITE_API_BASE_URL', 'https://api.test');
    const f = mockFetch(202, { status: 'TRANSCRIBING' });
    await startJob({ jobId: 'abc', token: 'tok123' }, f);
    await getJob({ jobId: 'abc', token: 'tok123' }, f);
    for (const [url, init] of f.mock.calls) {
      expect(url).not.toMatch(/tok123/);
      expect(init.headers.Authorization).toBe('Bearer tok123');
      expect(init.headers['X-Demo-Code']).toBeUndefined();
    }
    expect(f.mock.calls[0][0]).toBe('https://api.test/jobs/abc/start');
    expect(f.mock.calls[0][1].method).toBe('POST');
  });
  it.each([
    [401, 'BAD_DEMO_CODE'], [413, 'FILE_TOO_LARGE'], [429, 'DAILY_LIMIT'], [503, 'JOBS_DISABLED'],
  ])('parses %i %s', async (status, code) => {
    vi.stubEnv('VITE_API_BASE_URL', 'https://api.test');
    const f = mockFetch(status, { error: { code, message: 'server text' } });
    await expect(createJob({ demoCode: 'x', language: 'en', fileSize: 1 }, f)).rejects.toMatchObject({ code, status });
  });
  it('treats a body-less 429 as rate limiting and a dropped network as transient', async () => {
    vi.stubEnv('VITE_API_BASE_URL', 'https://api.test');
    const f = vi.fn().mockResolvedValue({ ok: false, status: 429, json: async () => { throw new Error('no body'); } });
    const err = await getJob({ jobId: 'a', token: 't' }, f).catch((e) => e);
    expect(err.code).toBe('RATE_LIMITED');
    expect(err.isTransient).toBe(true);
    const down = await getJob({ jobId: 'a', token: 't' }, vi.fn().mockRejectedValue(new TypeError('x'))).catch((e) => e);
    expect(down.code).toBe('NETWORK');
  });
  it('rejects a 201 that lacks upload details', async () => {
    vi.stubEnv('VITE_API_BASE_URL', 'https://api.test');
    await expect(createJob({ demoCode: 'x', language: 'en', fileSize: 1 }, mockFetch(201, { job_id: 'j' }))).rejects.toMatchObject({ code: 'BAD_RESPONSE' });
  });
});

describe('S3 presigned upload', () => {
  it('appends every field first and the file last', () => {
    const form = buildForm({ key: 'uploads/x.mp4', 'Content-Type': 'video/mp4', policy: 'p' }, new Blob(['v']));
    expect([...form.keys()]).toEqual(['key', 'Content-Type', 'policy', 'file']);
  });
  it('posts to the presigned URL and reports real progress', async () => {
    const sent = [];
    class FakeXhr {
      constructor() { this.upload = {}; }
      open(m, u) { this.m = m; this.u = u; }
      send(body) {
        sent.push({ m: this.m, u: this.u, body });
        this.upload.onprogress({ lengthComputable: true, loaded: 50, total: 200 });
        this.status = 204;
        this.onload();
      }
    }
    const onProgress = vi.fn();
    await uploadToS3({ url: 'https://s3.test/b', fields: { key: 'k' }, file: new Blob(['v']), onProgress }, FakeXhr);
    expect(sent[0].m).toBe('POST');
    expect(sent[0].u).toBe('https://s3.test/b');
    expect(onProgress).toHaveBeenCalledWith(0.25);
  });
  it('reports a refusal and a network drop differently', async () => {
    const make = (kind) => class { constructor() { this.upload = {}; } open() {} send() { if (kind === 'status') { this.status = 403; this.onload(); } else this.onerror(); } };
    await expect(uploadToS3({ url: 'u', fields: {}, file: new Blob(['v']) }, make('status'))).rejects.toMatchObject({ kind: 'rejected', status: 403 });
    await expect(uploadToS3({ url: 'u', fields: {}, file: new Blob(['v']) }, make('net'))).rejects.toMatchObject({ kind: 'network' });
  });
});

describe('submit flow', () => {
  const created = { job_id: 'j1', job_token: 'tok', upload: { url: 'https://s3', fields: { key: 'k' } } };
  it('creates, uploads, then starts, in order', async () => {
    const order = [];
    const deps = {
      createImpl: async () => { order.push('create'); return created; },
      uploadImpl: async () => { order.push('upload'); },
      startImpl: async () => { order.push('start'); return {}; },
      wait: async () => {},
    };
    const phases = [];
    const ctx = await submitJob({ demoCode: 'c', language: 'en', file: { size: 5 }, onPhase: (p) => phases.push(p) }, deps);
    expect(order).toEqual(['create', 'upload', 'start']);
    expect(phases).toEqual(['creating', 'uploading', 'starting']);
    expect(ctx).toEqual({ jobId: 'j1', token: 'tok' });
  });
  it('never starts when the upload fails', async () => {
    const start = vi.fn();
    await expect(
      submitJob({ demoCode: 'c', language: 'en', file: { size: 5 } }, {
        createImpl: async () => created, uploadImpl: async () => { throw new Error('x'); }, startImpl: start,
      }),
    ).rejects.toThrow();
    expect(start).not.toHaveBeenCalled();
  });
  it('retries start on TRY_AGAIN but not on a refusal', async () => {
    const wait = async () => {};
    const flaky = vi.fn().mockRejectedValueOnce(new ApiError({ status: 503, code: 'TRY_AGAIN' })).mockResolvedValue({});
    await startWithRetry({ jobId: 'j', token: 't' }, { startImpl: flaky, wait });
    expect(flaky).toHaveBeenCalledTimes(2);
    const refused = vi.fn().mockRejectedValue(new ApiError({ status: 422, code: 'FILE_REFUSED' }));
    await expect(startWithRetry({ jobId: 'j', token: 't' }, { startImpl: refused, wait })).rejects.toMatchObject({ code: 'FILE_REFUSED' });
    expect(refused).toHaveBeenCalledTimes(1);
  });
});

describe('poller', () => {
  function harness(responses) {
    let t = 0;
    const timers = [];
    const calls = [];
    const events = { jobs: [], noAnswer: 0, giveUp: 0, fatal: [] };
    const call = vi.fn(async () => {
      calls.push(t);
      const r = responses.shift();
      if (r instanceof Error) throw r;
      return r;
    });
    const poller = createPoller({
      jobId: 'j', token: 't', call,
      now: () => t,
      setTimer: (fn, ms) => { const h = { fn, at: t + ms }; timers.push(h); return h; },
      clearTimer: (h) => { if (h) h.cancelled = true; },
      onJob: (j) => events.jobs.push(j.status),
      onNoAnswer: () => { events.noAnswer += 1; },
      onGiveUp: () => { events.giveUp += 1; },
      onFatal: (e) => events.fatal.push(e.code),
    });
    async function advance(ms) {
      t += ms;
      for (let guard = 0; guard < 50; guard += 1) {
        const due = timers.find((h) => !h.cancelled && !h.done && h.at <= t);
        if (!due) break;
        due.done = true;
        await due.fn();
      }
    }
    return { poller, events, advance, calls, call, now: () => t, setT: (v) => { t = v; } };
  }

  it('asks again 5 s after an answer and stops on DONE', async () => {
    const h = harness([{ status: 'TRANSCRIBING' }, { status: 'BUILDING' }, { status: 'DONE', recipe: {} }, { status: 'DONE' }]);
    h.poller.start();
    await h.advance(0);
    await h.advance(POLL_MS);
    await h.advance(POLL_MS);
    await h.advance(POLL_MS * 5);
    expect(h.events.jobs).toEqual(['TRANSCRIBING', 'BUILDING', 'DONE']);
    expect(h.call).toHaveBeenCalledTimes(3);
  });
  it('waits 15 s after a failed request and does not mark the job failed', async () => {
    const h = harness([new ApiError({ code: 'NETWORK' }), { status: 'TRANSCRIBING' }]);
    h.poller.start();
    await h.advance(0);
    await h.advance(POLL_MS);
    expect(h.call).toHaveBeenCalledTimes(1);
    await h.advance(RETRY_MS - POLL_MS);
    expect(h.call).toHaveBeenCalledTimes(2);
    expect(h.events.jobs).toEqual(['TRANSCRIBING']);
    expect(h.events.fatal).toEqual([]);
  });
  it('says so after one minute without an answer, once, and keeps trying', async () => {
    const down = () => new ApiError({ code: 'NETWORK' });
    const h = harness(Array.from({ length: 10 }, down));
    h.poller.start();
    for (let i = 0; i < 6; i += 1) await h.advance(RETRY_MS);
    expect(h.events.noAnswer).toBe(1);
    expect(h.call.mock.calls.length).toBeGreaterThan(4);
  });
  it('gives up at 22 minutes, and Check again polls on', async () => {
    const h = harness(Array.from({ length: 400 }, () => ({ status: 'TRANSCRIBING' })));
    h.poller.start();
    await h.advance(0);
    for (let i = 0; i < 270; i += 1) await h.advance(POLL_MS);
    expect(h.events.giveUp).toBe(1);
    expect(h.now()).toBeGreaterThanOrEqual(GIVE_UP_MS);
    const before = h.call.mock.calls.length;
    h.poller.extend();
    await h.advance(0);
    expect(h.call.mock.calls.length).toBe(before + 1);
  });
  it('a 404 ends polling as fatal', async () => {
    const h = harness([new ApiError({ status: 404, code: 'NOT_FOUND' })]);
    h.poller.start();
    await h.advance(0);
    expect(h.events.fatal).toEqual(['NOT_FOUND']);
  });
  it('never has two requests in flight', async () => {
    let inflight = 0, max = 0;
    const slow = async () => { inflight += 1; max = Math.max(max, inflight); await Promise.resolve(); inflight -= 1; return { status: 'BUILDING' }; };
    const timers = [];
    const p = createPoller({ jobId: 'j', token: 't', call: slow, onJob() {}, setTimer: (fn) => { timers.push(fn); return timers.length; }, clearTimer() {} });
    p.start();
    await timers[0]();
    await timers[0]();
    expect(max).toBe(1);
  });
});

describe('session storage', () => {
  it('round-trips and clears the job; ignores garbage', () => {
    const mem = new Map();
    const store = { setItem: (k, v) => mem.set(k, v), getItem: (k) => mem.get(k) ?? null, removeItem: (k) => mem.delete(k) };
    saveJob('j', 't', store);
    expect(loadJob(store)).toEqual({ jobId: 'j', token: 't' });
    clearJob(store);
    expect(loadJob(store)).toBeNull();
    store.setItem('andaaz.job', '{bad');
    expect(loadJob(store)).toBeNull();
  });
});
