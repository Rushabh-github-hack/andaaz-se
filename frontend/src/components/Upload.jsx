import { useEffect, useRef, useState } from 'react';
import VideoPreview from './VideoPreview.jsx';
import ErrorMessage from './ErrorMessage.jsx';
import { checkFileBasics, checkForm } from '../utils/validators.js';
import { messageFor } from '../utils/errors.js';
import { submitJob } from '../services/flow.js';

const PHASE_TEXT = {
  creating: 'Preparing your upload…',
  uploading: 'Uploading your video…',
  starting: 'Starting the recipe…',
};

export default function Upload({ onStarted, initialNotice }) {
  const [demoCode, setDemoCode] = useState('');
  const [file, setFile] = useState(null);
  const [language, setLanguage] = useState('en');
  const [consent, setConsent] = useState(false);
  const [errors, setErrors] = useState({});
  const [facts, setFacts] = useState({ problem: null });
  const [phase, setPhase] = useState(null);
  const [progress, setProgress] = useState(null);
  const [submitError, setSubmitError] = useState(null);
  const [dragging, setDragging] = useState(false);
  const abortRef = useRef(null);
  const fileInput = useRef(null);
  const busy = phase !== null;

  useEffect(() => () => abortRef.current?.abort(), []);

  function chooseFile(f) {
    setSubmitError(null);
    setFacts({ problem: null });
    const problem = checkFileBasics(f);
    setFile(f || null);
    setErrors((e) => ({ ...e, file: problem || undefined }));
  }

  function onDrop(e) {
    e.preventDefault();
    setDragging(false);
    if (busy) return;
    const f = e.dataTransfer.files?.[0];
    if (f) chooseFile(f);
  }

  async function onSubmit(e) {
    e.preventDefault();
    setSubmitError(null);
    const found = checkForm({ demoCode, file, consent });
    if (!found.file && facts.problem) found.file = facts.problem;
    setErrors(found);
    if (Object.keys(found).length) return;

    const ctl = new AbortController();
    abortRef.current = ctl;
    setPhase('creating');
    setProgress(null);
    try {
      const ctx = await submitJob({
        demoCode,
        language,
        file,
        signal: ctl.signal,
        onPhase: setPhase,
        onProgress: setProgress,
        onCreated: onStarted.remember,
      });
      onStarted.go(ctx);
    } catch (err) {
      if (err?.kind === 'aborted') setSubmitError('Upload cancelled.');
      else setSubmitError(messageFor(err));
      setPhase(null);
      setProgress(null);
    }
  }

  const pct = progress === null ? null : Math.round(progress * 100);

  return (
    <div className="page page--narrow">
      <section className="hero">
        <p className="eyebrow">From a cooking video to a recipe you can trust</p>
        <h1 className="display">Every step, in the cook's own words.</h1>
        <p className="lede">
          Upload a short cooking video. Andaaz Se writes down what the cook said and shows when they said it.
          If something wasn't said, the recipe says <em>not stated</em> instead of guessing.
        </p>
      </section>

      <ErrorMessage tone="info" id="notice">{initialNotice}</ErrorMessage>

      <form className="card form" onSubmit={onSubmit} noValidate aria-busy={busy}>
        <div className="field">
          <label htmlFor="demo-code">Demo code</label>
          <input
            id="demo-code"
            type="password"
            autoComplete="off"
            spellCheck="false"
            value={demoCode}
            disabled={busy}
            onChange={(e) => setDemoCode(e.target.value)}
            aria-invalid={Boolean(errors.demoCode)}
            aria-describedby={errors.demoCode ? 'demo-code-err' : 'demo-code-hint'}
          />
          <p className="hint" id="demo-code-hint">Typed fresh each time. It is never saved.</p>
          <ErrorMessage id="demo-code-err">{errors.demoCode}</ErrorMessage>
        </div>

        <div className="field">
          <span className="label" id="file-label">Cooking video</span>
          <div
            className={`drop${dragging ? ' drop--on' : ''}${file ? ' drop--has' : ''}`}
            onDragOver={(e) => {
              e.preventDefault();
              if (!busy) setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={onDrop}
          >
            <input
              ref={fileInput}
              id="video-file"
              className="drop__input"
              type="file"
              accept="video/mp4,.mp4"
              disabled={busy}
              aria-labelledby="file-label"
              aria-describedby={errors.file ? 'file-err' : 'file-hint'}
              onChange={(e) => chooseFile(e.target.files?.[0])}
            />
            <label htmlFor="video-file" className="drop__label">
              <strong>{file ? 'Choose a different video' : 'Choose a video'}</strong>
              <span>or drop an MP4 here</span>
            </label>
          </div>
          <p className="hint" id="file-hint">MP4 only, up to 100 MB and 5 minutes. The server makes the final check.</p>
          <ErrorMessage id="file-err">{errors.file}</ErrorMessage>
          {file && !checkFileBasics(file) && (
            <VideoPreview
              file={file}
              onFacts={(f, problem) => {
                setFacts({ problem });
                setErrors((e) => ({ ...e, file: problem || undefined }));
              }}
            />
          )}
        </div>

        <fieldset className="field" disabled={busy}>
          <legend className="label">What language does the cook speak?</legend>
          <label className="choice">
            <input type="radio" name="language" value="en" checked={language === 'en'} onChange={() => setLanguage('en')} />
            <span>English</span>
          </label>
          <label className="choice">
            <input
              type="radio"
              name="language"
              value="hi_mixed"
              checked={language === 'hi_mixed'}
              onChange={() => setLanguage('hi_mixed')}
            />
            <span>
              Hindi, or Hindi mixed with English <span className="tag">experimental</span>
            </span>
          </label>
          {language === 'hi_mixed' && (
            <p className="hint">
              Mixed-language speech is hard to recognise. Check every amount against the video.
            </p>
          )}
        </fieldset>

        <div className="field">
          <label className="choice choice--consent">
            <input
              type="checkbox"
              checked={consent}
              disabled={busy}
              onChange={(e) => setConsent(e.target.checked)}
              aria-invalid={Boolean(errors.consent)}
              aria-describedby={errors.consent ? 'consent-err' : undefined}
            />
            <span>This is a synthetic video, or I have permission to use it here.</span>
          </label>
          <p className="hint">Speech is processed by AWS. The text of it is sent to Google.</p>
          <ErrorMessage id="consent-err">{errors.consent}</ErrorMessage>
        </div>

        <ErrorMessage>{submitError}</ErrorMessage>

        {busy && (
          <div className="progress" role="status" aria-live="polite">
            <p>
              {PHASE_TEXT[phase]}
              {phase === 'uploading' && pct !== null ? ` ${pct}%` : ''}
            </p>
            {phase === 'uploading' && (
              <progress max="100" value={pct ?? undefined} aria-label="Upload progress" />
            )}
          </div>
        )}

        <div className="form__actions">
          <button type="submit" className="btn btn--primary" disabled={busy}>
            {busy ? 'Working…' : 'Make the recipe'}
          </button>
          {busy && phase === 'uploading' && (
            <button type="button" className="btn btn--quiet" onClick={() => abortRef.current?.abort()}>
              Cancel upload
            </button>
          )}
        </div>
      </form>
    </div>
  );
}
