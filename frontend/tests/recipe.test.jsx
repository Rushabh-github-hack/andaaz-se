import { describe, expect, it, vi, afterEach } from 'vitest';
import { render, screen, within, fireEvent, cleanup, waitFor, act } from '@testing-library/react';
import { useState } from 'react';
import App from '../src/App.jsx';
import Recipe from '../src/components/Recipe.jsx';
import ProgressStages from '../src/components/ProgressStages.jsx';
import { saveJob, clearJob } from '../src/services/session.js';
import { recipeAI, recipeFallback } from './fixtures.js';

afterEach(cleanup);

describe('Recipe rendering', () => {
  it('shows the AI banner, legend words and the required note', () => {
    render(<Recipe recipe={recipeAI} video={{ url: 'https://v.test/x.mp4' }} onRestart={() => {}} />);
    expect(screen.getByText(/Organized by AI from the cook's words/)).toBeTruthy();
    expect(screen.getAllByText('Said by the cook').length).toBeGreaterThan(0);
    expect(screen.getByText('Chosen or translated by AI')).toBeTruthy();
    expect(screen.getByText('Worked out by code')).toBeTruthy();
    expect(screen.getByText(/Automatic checks can miss a/)).toBeTruthy();
  });

  it('renders Devanagari exactly as given', () => {
    render(<Recipe recipe={recipeAI} video={null} onRestart={() => {}} />);
    expect(screen.getAllByText('अब इसमें थोड़ा सा घी डालिए').length).toBeGreaterThan(0);
    expect(screen.getByText('घी')).toBeTruthy();
  });

  it('never shows a number without the cook phrase, and invents none for vague or ambiguous', () => {
    render(<Recipe recipe={recipeAI} video={null} onRestart={() => {}} />);
    const items = screen.getAllByRole('listitem').filter((li) => li.className === 'ingredient');
    expect(items).toHaveLength(5);
    const [ghee, peas, salt, onion, cashew] = items;
    expect(within(ghee).getByText('थोड़ा सा')).toBeTruthy();
    expect(ghee.querySelector('.amount').textContent).not.toMatch(/\d/);
    expect(within(peas).getByText('1/2 cup')).toBeTruthy();
    expect(within(peas).getByText('आधा कप')).toBeTruthy();
    expect(within(salt).getByText('एक चम्मच')).toBeTruthy();
    expect(salt.querySelector('.amount').textContent).not.toMatch(/\d/);
    expect(within(salt).getByText(/May be misheard/)).toBeTruthy();
    expect(within(onion).getByText('Amount not stated')).toBeTruthy();
    expect(within(cashew).getByText('about 10–12')).toBeTruthy();
  });

  it('labels the AI name, and leaves a missing name alone', () => {
    render(<Recipe recipe={recipeAI} video={null} onRestart={() => {}} />);
    expect(screen.getAllByText("AI's name, not checked").length).toBe(4);
    const items = screen.getAllByRole('listitem').filter((li) => li.className === 'ingredient');
    expect(within(items[2]).queryByText("AI's name, not checked")).toBeNull();
  });

  it('always shows Time, Heat and Done when with their statuses', () => {
    render(<Recipe recipe={recipeAI} video={null} onRestart={() => {}} />);
    expect(screen.getByText('Time')).toBeTruthy();
    expect(screen.getByText('Heat')).toBeTruthy();
    expect(screen.getByText('Done when')).toBeTruthy();
    expect(document.querySelector('.detail--not_stated').textContent).toMatch(/Not stated/);
    expect(screen.getByText('धीमी आंच पर')).toBeTruthy();
    expect(screen.getByText(/May have been said/)).toBeTruthy();
  });

  it('lists please-check items with a plain reason, and every other sentence', () => {
    render(<Recipe recipe={recipeAI} video={null} onRestart={() => {}} />);
    expect(screen.getAllByText(/Contains a "don't" or "not"/).length).toBeGreaterThan(0);
    expect(screen.getByText('नमस्ते, आज हम आलू मटर बनाएँगे')).toBeTruthy();
    expect(screen.getByText('गरम गरम परोसिए')).toBeTruthy();
  });

  it('play buttons seek the one player', () => {
    render(<Recipe recipe={recipeAI} video={{ url: 'https://v.test/x.mp4' }} onRestart={() => {}} />);
    const video = document.querySelector('video.player');
    video.play = vi.fn().mockResolvedValue();
    fireEvent.click(screen.getAllByRole('button', { name: /Play where "घी" is said from 0:03/ })[0]);
    expect(video.currentTime).toBeCloseTo(3.4, 1);
    expect(video.play).toHaveBeenCalled();
  });

  it('shows the fallback banner and an honest empty ingredient list', () => {
    render(<Recipe recipe={recipeFallback} video={null} onRestart={() => {}} />);
    expect(screen.getByText("The AI wasn't available. These are the cook's words in order.")).toBeTruthy();
    expect(screen.getByText(/labelled transcript, not a full recipe/)).toBeTruthy();
    expect(screen.getByText('Add the salt.')).toBeTruthy();
  });

  it('survives an almost empty recipe', () => {
    render(<Recipe recipe={{ version: 'h1' }} video={null} onRestart={() => {}} />);
    expect(screen.getByText('No steps were found.')).toBeTruthy();
    expect(screen.getByText(/isn't available any more/)).toBeTruthy();
  });

  it('does not render HTML in cook text', () => {
    const r = { ...recipeFallback, sentences: [{ id: 'u1', start: 1, end: 2, text: '<img src=x onerror=alert(1)>', confidence: 1 }] };
    render(<Recipe recipe={r} video={null} onRestart={() => {}} />);
    expect(document.querySelector('img')).toBeNull();
    expect(screen.getByText('<img src=x onerror=alert(1)>')).toBeTruthy();
  });
});

describe('ProgressStages', () => {
  it('uses the backend labels and marks the current stage', () => {
    render(<ProgressStages status="BUILDING" />);
    ['Uploading', 'Listening to the cook', 'Writing the recipe', 'Ready'].forEach((l) => expect(screen.getByText(l, { exact: false })).toBeTruthy());
    expect(document.querySelector('[aria-current="step"]').textContent).toMatch(/Writing the recipe/);
  });
});

describe('Video playback recovery', () => {
  afterEach(() => {
    clearJob();
    vi.unstubAllGlobals();
  });

  it('displays recovery message and reload button on video error, but not when video is null', () => {
    const { rerender } = render(
      <Recipe recipe={recipeAI} video={null} onRestart={() => {}} onRefreshVideo={() => {}} />,
    );
    expect(screen.queryByText('The video could not be loaded. Please try reloading it.')).toBeNull();
    expect(screen.queryByRole('button', { name: 'Reload video' })).toBeNull();

    rerender(
      <Recipe
        recipe={recipeAI}
        video={{ url: 'https://v.test/expired.mp4' }}
        onRestart={() => {}}
        onRefreshVideo={() => {}}
      />,
    );
    fireEvent.error(document.querySelector('video.player'));
    expect(screen.getByText('The video could not be loaded. Please try reloading it.')).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Reload video' })).toBeTruthy();
  });

  it('invokes refresh callback once, disables button while pending, and ignores concurrent clicks', async () => {
    let resolveRefresh;
    const onRefresh = vi.fn(
      () =>
        new Promise((resolve) => {
          resolveRefresh = resolve;
        }),
    );

    render(
      <Recipe
        recipe={recipeAI}
        video={{ url: 'https://v.test/expired.mp4' }}
        onRestart={() => {}}
        onRefreshVideo={onRefresh}
      />,
    );

    fireEvent.error(document.querySelector('video.player'));
    const btn = screen.getByRole('button', { name: 'Reload video' });
    fireEvent.click(btn);
    fireEvent.click(btn);

    expect(onRefresh).toHaveBeenCalledTimes(1);
    const pendingBtn = screen.getByRole('button', { name: 'Reloading video…' });
    expect(pendingBtn.disabled).toBe(true);

    await act(async () => {
      resolveRefresh({ url: 'https://v.test/fresh.mp4' });
    });
    expect(screen.getByRole('button', { name: 'Reload video' }).disabled).toBe(false);
  });

  it('clears playback error only after replacement video fires loadedmetadata and preserves recipe & seeking', async () => {
    function Wrapper() {
      const [video, setVideo] = useState({ url: 'https://v.test/expired.mp4' });
      const refresh = vi.fn(async () => {
        setVideo({ url: 'https://v.test/fresh.mp4' });
      });
      return <Recipe recipe={recipeAI} video={video} onRestart={() => {}} onRefreshVideo={refresh} />;
    }

    render(<Wrapper />);
    const player = document.querySelector('video.player');
    fireEvent.error(player);

    fireEvent.click(screen.getByRole('button', { name: 'Reload video' }));
    await waitFor(() => expect(document.querySelector('video.player').getAttribute('src')).toBe('https://v.test/fresh.mp4'));

    // Error must remain visible until loadedmetadata fires on the replacement video
    expect(screen.getByText('The video could not be loaded. Please try reloading it.')).toBeTruthy();
    // Existing recipe content stays visible throughout recovery
    expect(screen.getByText('Organized by AI from the cook\'s words. English names are the AI\'s and aren\'t checked.')).toBeTruthy();
    expect(screen.getByText('घी')).toBeTruthy();

    fireEvent.loadedMetadata(document.querySelector('video.player'));
    expect(screen.queryByText('The video could not be loaded. Please try reloading it.')).toBeNull();

    // Timestamp seeking still works after recovery
    const updatedPlayer = document.querySelector('video.player');
    updatedPlayer.play = vi.fn().mockResolvedValue();
    fireEvent.click(screen.getAllByRole('button', { name: /Play where "घी" is said from 0:03/ })[0]);
    expect(updatedPlayer.currentTime).toBeCloseTo(3.4, 1);
    expect(updatedPlayer.play).toHaveBeenCalled();
  });

  it('displays useful error and re-enables reload button when refresh fails', async () => {
    const onRefresh = vi.fn().mockRejectedValue({ code: 'NOT_FOUND' });
    render(
      <Recipe
        recipe={recipeAI}
        video={{ url: 'https://v.test/expired.mp4' }}
        onRestart={() => {}}
        onRefreshVideo={onRefresh}
      />,
    );

    fireEvent.error(document.querySelector('video.player'));
    fireEvent.click(screen.getByRole('button', { name: 'Reload video' }));

    await waitFor(() =>
      expect(screen.getByText('This job could not be found. It may have expired. Please start again.')).toBeTruthy(),
    );
    expect(screen.getByRole('button', { name: 'Reload video' }).disabled).toBe(false);
    expect(screen.getByText('घी')).toBeTruthy();
  });

  it('does not auto-retry on repeated video errors', () => {
    const onRefresh = vi.fn();
    render(
      <Recipe
        recipe={recipeAI}
        video={{ url: 'https://v.test/expired.mp4' }}
        onRestart={() => {}}
        onRefreshVideo={onRefresh}
      />,
    );
    const player = document.querySelector('video.player');
    fireEvent.error(player);
    fireEvent.error(player);
    fireEvent.error(player);
    expect(onRefresh).not.toHaveBeenCalled();
  });

  it('App refreshVideo updates only video URL via getJob and rejects missing URLs safely', async () => {
    saveJob('job-123', 'tok-abc');
    const fetchMock = vi
      .fn()
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            job_id: 'job-123',
            status: 'DONE',
            label: 'Ready',
            recipe: recipeAI,
            video: { url: 'https://v.test/initial.mp4', expires_in: 3600 },
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            job_id: 'job-123',
            status: 'DONE',
            label: 'Ready',
            recipe: { ...recipeFallback, sentences: [] },
            video: { url: 'https://v.test/refreshed.mp4', expires_in: 3600 },
          }),
          { status: 200 },
        ),
      )
      .mockResolvedValueOnce(
        new Response(
          JSON.stringify({
            job_id: 'job-123',
            status: 'DONE',
            label: 'Ready',
            recipe: recipeAI,
            video: { url: '   ' },
          }),
          { status: 200 },
        ),
      );
    vi.stubGlobal('fetch', fetchMock);

    render(<App />);
    await waitFor(() => expect(document.querySelector('video.player')?.getAttribute('src')).toBe('https://v.test/initial.mp4'));

    fireEvent.error(document.querySelector('video.player'));
    fireEvent.click(screen.getByRole('button', { name: 'Reload video' }));

    await waitFor(() =>
      expect(document.querySelector('video.player')?.getAttribute('src')).toBe('https://v.test/refreshed.mp4'),
    );
    // Original recipeAI content was preserved (not overwritten by second response's recipe)
    expect(screen.getByText('घी')).toBeTruthy();

    // Missing/blank refreshed video URL shows error cleanly and does not clear video element
    fireEvent.click(screen.getByRole('button', { name: 'Reload video' }));
    await waitFor(() =>
      expect(screen.getByText('The refreshed video link was missing or invalid.')).toBeTruthy(),
    );
    expect(document.querySelector('video.player')?.getAttribute('src')).toBe('https://v.test/refreshed.mp4');
  });
});
