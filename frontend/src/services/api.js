// Isolated API layer. Contract: DESIGN_HACKATHON.md §11 and backend/api.py.
// The demo code goes only to POST /jobs. The job token goes only in the
// Authorization header of the other two routes. Neither is logged or put in a URL.

export class ApiError extends Error {
  constructor({ status = 0, code = 'NETWORK', message = '' }) {
    super(message || code);
    this.name = 'ApiError';
    this.status = status;
    this.code = code;
  }
  /** True when the request did not get a usable answer: the job may be fine. */
  get isTransient() {
    return this.code === 'NETWORK' || this.code === 'TRY_AGAIN' || this.status === 429 || this.status >= 500;
  }
}

export function apiBase() {
  const base = (import.meta.env?.VITE_API_BASE_URL || '').trim();
  return base.replace(/\/+$/, '');
}

async function request(path, { method, headers, body }, fetchImpl = fetch) {
  const base = apiBase();
  if (!base) {
    throw new ApiError({ code: 'NOT_CONFIGURED', message: 'The app is not connected to its server yet.' });
  }
  let res;
  try {
    res = await fetchImpl(`${base}${path}`, { method, headers, body, cache: 'no-store' });
  } catch {
    throw new ApiError({ code: 'NETWORK' });
  }
  let data = null;
  try {
    data = await res.json();
  } catch {
    data = null;
  }
  if (!res.ok) {
    const code = data?.error?.code || (res.status === 429 ? 'RATE_LIMITED' : `HTTP_${res.status}`);
    throw new ApiError({ status: res.status, code, message: data?.error?.message || '' });
  }
  if (data === null || typeof data !== 'object') {
    throw new ApiError({ status: res.status, code: 'BAD_RESPONSE' });
  }
  return data;
}

export async function createJob({ demoCode, language, fileSize }, fetchImpl) {
  const data = await request(
    '/jobs',
    {
      method: 'POST',
      headers: { 'Content-Type': 'application/json', 'X-Demo-Code': demoCode },
      body: JSON.stringify({ language, file_size: fileSize, permission_confirmed: true }),
    },
    fetchImpl,
  );
  if (!data.job_id || !data.job_token || !data.upload?.url || !data.upload?.fields) {
    throw new ApiError({ status: 201, code: 'BAD_RESPONSE' });
  }
  return data;
}

export async function startJob({ jobId, token }, fetchImpl) {
  return request(
    `/jobs/${encodeURIComponent(jobId)}/start`,
    { method: 'POST', headers: { Authorization: `Bearer ${token}` } },
    fetchImpl,
  );
}

export async function getJob({ jobId, token }, fetchImpl) {
  return request(
    `/jobs/${encodeURIComponent(jobId)}`,
    { method: 'GET', headers: { Authorization: `Bearer ${token}` } },
    fetchImpl,
  );
}
