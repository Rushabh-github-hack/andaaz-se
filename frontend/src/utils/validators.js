// Browser checks are a convenience only; the server is the authority (design §7.1).
export const MAX_BYTES = 100 * 1024 * 1024;
export const MAX_SECONDS = 5 * 60;

export function checkFileBasics(file) {
  if (!file) return 'Choose a video file first.';
  if (!file.size) return 'This file is empty.';
  const looksMp4 = file.type === 'video/mp4' || /\.mp4$/i.test(file.name || '');
  if (!looksMp4) return 'Please choose an MP4 video.';
  if (file.size > MAX_BYTES) return 'This video is over 100 MB. Please choose a smaller one.';
  return null;
}

/** Checks the facts the browser learns by opening the video. */
export function checkVideoFacts({ duration, videoWidth }) {
  if (!Number.isFinite(duration) || duration <= 0) {
    return "Your browser can't read this video's length. Try another MP4.";
  }
  if (!videoWidth) return 'This file has no picture, so we cannot use it. Try another MP4.';
  if (duration > MAX_SECONDS) return 'This video is longer than 5 minutes. Please use a shorter one.';
  return null;
}

export function checkForm({ demoCode, file, consent }) {
  const errors = {};
  if (!demoCode.trim()) errors.demoCode = 'Enter the demo code.';
  const fileProblem = checkFileBasics(file);
  if (fileProblem) errors.file = fileProblem;
  if (!consent) errors.consent = 'Please confirm this before uploading.';
  return errors;
}
