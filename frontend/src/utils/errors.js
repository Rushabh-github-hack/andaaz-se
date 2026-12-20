// Plain-English messages. Codes are the backend's (design §13, backend/api.py).
// Raw server text is never shown, because it may name AWS internals.
const MESSAGES = {
  BAD_DEMO_CODE: 'That demo code was not accepted. Check it and try again.',
  FILE_TOO_LARGE: 'This video is over 100 MB. Please choose a smaller one.',
  FILE_REFUSED: "The server couldn't accept this file. It must be an MP4 under 100 MB. Please start again.",
  DAILY_LIMIT: 'The daily limit for demo recipes has been reached. Please try again tomorrow.',
  JOBS_DISABLED: 'New recipes are switched off for now.',
  INVALID_REQUEST: "The server couldn't read that request. Please start again.",
  UPLOAD_MISSING: "The video didn't arrive. Please try the upload again.",
  TRY_AGAIN: 'The service is busy for a moment. Please try again.',
  RATE_LIMITED: 'Too many requests at once. Please wait a few seconds and try again.',
  NOT_FOUND: 'This job could not be found. It may have expired. Please start again.',
  NOT_CONFIGURED: 'The app is not connected to its server yet.',
  NETWORK: "We couldn't reach the server. Check your connection and try again.",
  BAD_RESPONSE: 'The server sent an answer we could not use. Please try again.',
  TRANSCRIBE_FAILED: "We couldn't process this video's sound.",
  TRANSCRIPT_UNAVAILABLE: "We couldn't get the transcript. Please start again.",
  NO_SPEECH: "We couldn't hear any speech.",
  TOO_LONG: 'This video is too long for the demo.',
  TIMED_OUT: 'This took too long, so we stopped waiting. Please start again.',
  BUILD_FAILED: "We couldn't finish the recipe. Please start again.",
};

export function messageFor(err) {
  const code = err?.code;
  if (code && MESSAGES[code]) return MESSAGES[code];
  if (err?.kind === 'network') return "The upload was interrupted. Check your connection and try again.";
  if (err?.kind === 'rejected') return 'The storage service refused the upload. Please start again.';
  return 'Something went wrong. Please try again.';
}
