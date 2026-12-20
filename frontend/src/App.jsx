import { useCallback, useState } from 'react';
import Header from './components/Header.jsx';
import Upload from './components/Upload.jsx';
import Processing from './components/Processing.jsx';
import Recipe from './components/Recipe.jsx';
import { getJob } from './services/api.js';
import { clearJob, loadJob, saveJob } from './services/session.js';

// Three views (design §7): upload, processing, recipe. A reload resumes a job
// from sessionStorage; closing the tab ends it.
export default function App() {
  const [ctx, setCtx] = useState(() => loadJob());
  const [result, setResult] = useState(null);
  const [notice, setNotice] = useState(null);

  const restart = useCallback(() => {
    clearJob();
    setCtx(null);
    setResult(null);
    setNotice(null);
  }, []);

  const onDone = useCallback((job) => setResult(job), []);

  const refreshVideo = useCallback(async () => {
    if (!ctx?.jobId || !ctx?.token) {
      throw new Error('This job session is no longer available. Please start again.');
    }
    const fresh = await getJob(ctx);
    const nextUrl = fresh?.video?.url;
    if (typeof nextUrl !== 'string' || !nextUrl.trim()) {
      throw new Error('The refreshed video link was missing or invalid.');
    }
    setResult((prev) => (prev ? { ...prev, video: fresh.video } : prev));
    return fresh.video;
  }, [ctx]);

  const onStarted = {
    // Saved as soon as the job exists, so a reload during upload cannot lose the token.
    remember: ({ jobId, token }) => saveJob(jobId, token),
    go: (c) => {
      saveJob(c.jobId, c.token);
      setNotice(null);
      setCtx(c);
    },
  };

  let view;
  if (result?.recipe) {
    view = (
      <Recipe
        recipe={result.recipe}
        video={result.video}
        onRestart={restart}
        onRefreshVideo={ctx ? refreshVideo : null}
      />
    );
  }
  else if (ctx) view = <Processing key={ctx.jobId} ctx={ctx} onDone={onDone} onRestart={restart} />;
  else view = <Upload onStarted={onStarted} initialNotice={notice} />;

  return (
    <>
      <a className="skip" href="#main">Skip to content</a>
      <Header showHome={Boolean(ctx || result)} onHome={restart} />
      <main id="main" tabIndex="-1">{view}</main>
    </>
  );
}
