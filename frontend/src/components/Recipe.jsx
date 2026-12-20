import { useMemo, useRef, useState } from 'react';
import EvidenceLegend from './EvidenceLegend.jsx';
import EvidenceBadge from './EvidenceBadge.jsx';
import ErrorMessage from './ErrorMessage.jsx';
import IngredientList from './IngredientList.jsx';
import StepCard from './StepCard.jsx';
import SentenceList from './SentenceList.jsx';
import Transcript from './Transcript.jsx';
import PlayButton from './PlayButton.jsx';
import { normalizeRecipe } from '../utils/recipe.js';
import { checkWord } from '../utils/formatters.js';
import { messageFor } from '../utils/errors.js';

const LANGUAGE = { en: 'English', hi_mixed: 'Hindi or Hindi mixed with English' };

export default function Recipe({ recipe: raw, video, onRestart, onRefreshVideo }) {
  const recipe = useMemo(() => normalizeRecipe(raw), [raw]);
  const player = useRef(null);
  const ai = recipe.organizedBy === 'ai';
  const [videoError, setVideoError] = useState(false);
  const [refreshing, setRefreshing] = useState(false);
  const [refreshError, setRefreshError] = useState(null);
  const refreshingRef = useRef(false);

  async function handleReloadVideo() {
    if (!onRefreshVideo || refreshingRef.current) return;
    refreshingRef.current = true;
    setRefreshing(true);
    setRefreshError(null);
    try {
      await onRefreshVideo();
    } catch (err) {
      const msg = err?.code
        ? messageFor(err)
        : err?.message || 'Could not reload the video. Please try again.';
      setRefreshError(msg);
    } finally {
      refreshingRef.current = false;
      setRefreshing(false);
    }
  }

  function play(t) {
    const v = player.current;
    if (!v) return;
    v.currentTime = t;
    v.play?.().catch(() => {
      /* the browser may block autoplay; the controls still work */
    });
  }

  return (
    <div className="page page--wide recipe">
      <header className="recipe__head">
        <p className="eyebrow">Your recipe</p>
        <h1 className="display">What the cook said, step by step</h1>
        <p className="meta">
          {LANGUAGE[recipe.language] ? `Language: ${LANGUAGE[recipe.language]}` : null}
          {recipe.language === 'hi_mixed' ? ' · experimental' : ''}
        </p>
        <p className={`banner ${ai ? 'banner--ai' : 'banner--code'}`} role="note">
          {ai
            ? "Organized by AI from the cook's words. English names are the AI's and aren't checked."
            : "The AI wasn't available. These are the cook's words in order."}
        </p>
        <EvidenceLegend />
      </header>

      <div className="recipe__grid">
        {video?.url ? (
          <aside className="recipe__video">
            <video
              ref={player}
              className="player"
              src={video.url}
              controls
              playsInline
              preload="metadata"
              onLoadedMetadata={() => {
                setVideoError(false);
                setRefreshError(null);
              }}
              onError={() => setVideoError(true)}
            />
            {videoError && (
              <div className="video-recovery" role="region" aria-label="Video recovery">
                <ErrorMessage>The video could not be loaded. Please try reloading it.</ErrorMessage>
                {refreshError && <ErrorMessage>{refreshError}</ErrorMessage>}
                {onRefreshVideo && (
                  <button
                    type="button"
                    className="btn btn--quiet"
                    disabled={refreshing}
                    onClick={handleReloadVideo}
                  >
                    {refreshing ? 'Reloading video…' : 'Reload video'}
                  </button>
                )}
              </div>
            )}
          </aside>
        ) : (
          <p className="empty recipe__novideo">The video isn't available any more, so play buttons are off.</p>
        )}

        <div className="recipe__body">
          <section aria-labelledby="h-ing">
            <h2 id="h-ing" className="h2">Ingredients</h2>
            {recipe.ingredients.length ? (
              <IngredientList ingredients={recipe.ingredients} byId={recipe.byId} onPlay={play} />
            ) : (
              <p className="empty">
                {ai
                  ? 'No ingredients were found in the cook\'s words.'
                  : 'No ingredient list: without the AI this is a labelled transcript, not a full recipe.'}
              </p>
            )}
          </section>

          <section aria-labelledby="h-steps">
            <h2 id="h-steps" className="h2">Steps</h2>
            {recipe.steps.length ? (
              <ol className="steps">
                {recipe.steps.map((st) => (
                  <StepCard
                    key={st.n}
                    step={st}
                    ingredients={recipe.ingredients.filter((i) => i.step === st.n)}
                    byId={recipe.byId}
                    checksBySentence={recipe.checksBySentence}
                    onPlay={play}
                  />
                ))}
              </ol>
            ) : (
              <p className="empty">No steps were found.</p>
            )}
          </section>

          <section aria-labelledby="h-tips">
            <h2 id="h-tips" className="h2">Tips</h2>
            <SentenceList sentences={recipe.tips} onPlay={play} empty="No tips were marked." />
          </section>

          <section aria-labelledby="h-check" className="card check-card">
            <h2 id="h-check" className="h2">Please check</h2>
            <p className="note">Automatic checks can miss a <em>don't</em> or an <em>if</em>. Follow the cook's words.</p>
            {recipe.pleaseCheck.length ? (
              <ul className="plain-list">
                {recipe.pleaseCheck.map((p, i) => {
                  const s = recipe.byId.get(p.sentence);
                  return (
                    <li key={`${p.sentence}-${p.reason}-${i}`} className="sentence sentence--flag">
                      <p className="sentence__text" lang="">{s.text}</p>
                      <p>
                        <EvidenceBadge kind="check">Check this</EvidenceBadge> {checkWord(p.reason)}
                      </p>
                      <PlayButton sentence={s} onPlay={play} label="Play this sentence" />
                    </li>
                  );
                })}
              </ul>
            ) : (
              <p className="empty">Nothing was flagged. That does not prove nothing is wrong.</p>
            )}
          </section>

          <section aria-labelledby="h-other">
            <h2 id="h-other" className="h2">Everything else the cook said</h2>
            <SentenceList sentences={recipe.other} onPlay={play} empty="Every sentence is in a step or a tip." />
          </section>

          <Transcript sentences={recipe.sentences} onPlay={play} />

          <div className="form__actions">
            <button type="button" className="btn btn--primary" onClick={onRestart}>
              Start again with another video
            </button>
          </div>
        </div>
      </div>
    </div>
  );
}
