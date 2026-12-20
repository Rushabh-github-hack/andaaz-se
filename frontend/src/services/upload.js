// Direct browser -> S3 upload with the presigned POST from POST /jobs.
// Order matters for S3: every returned field first, the file last.

export class UploadError extends Error {
  constructor(kind, status = 0) {
    super(kind);
    this.name = 'UploadError';
    this.kind = kind; // 'network' | 'rejected' | 'aborted'
    this.status = status;
  }
}

export function buildForm(fields, file) {
  const form = new FormData();
  Object.entries(fields).forEach(([k, v]) => form.append(k, v));
  form.append('file', file);
  return form;
}

/**
 * Uploads with real progress from the browser's own byte counts.
 * Resolves on a 2xx answer. `signal` aborts the request.
 */
export function uploadToS3({ url, fields, file, onProgress, signal }, XhrImpl = XMLHttpRequest) {
  return new Promise((resolve, reject) => {
    const xhr = new XhrImpl();
    xhr.open('POST', url);
    xhr.upload.onprogress = (e) => {
      if (e.lengthComputable && onProgress) onProgress(e.loaded / e.total);
    };
    xhr.onload = () => {
      if (xhr.status >= 200 && xhr.status < 300) resolve();
      else reject(new UploadError('rejected', xhr.status));
    };
    xhr.onerror = () => reject(new UploadError('network'));
    xhr.onabort = () => reject(new UploadError('aborted'));
    if (signal) {
      if (signal.aborted) return reject(new UploadError('aborted'));
      signal.addEventListener('abort', () => xhr.abort(), { once: true });
    }
    xhr.send(buildForm(fields, file));
  });
}
