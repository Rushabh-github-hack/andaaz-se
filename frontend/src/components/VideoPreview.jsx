import { useEffect, useRef, useState } from 'react';
import { formatBytes, formatClock } from '../utils/formatters.js';
import { checkVideoFacts } from '../utils/validators.js';

/** Opens the chosen file in a <video> so the browser can read its length and picture. */
export default function VideoPreview({ file, onFacts }) {
  const [url, setUrl] = useState(null);
  const [facts, setFacts] = useState(null);
  const cb = useRef(onFacts);
  cb.current = onFacts;

  useEffect(() => {
    const u = URL.createObjectURL(file);
    setUrl(u);
    setFacts(null);
    return () => URL.revokeObjectURL(u);
  }, [file]);

  function readFacts(e) {
    const v = e.currentTarget;
    const f = { duration: v.duration, videoWidth: v.videoWidth, videoHeight: v.videoHeight };
    setFacts(f);
    cb.current?.(f, checkVideoFacts(f));
  }

  function unreadable() {
    const f = { duration: NaN, videoWidth: 0, videoHeight: 0 };
    setFacts(f);
    cb.current?.(f, checkVideoFacts(f));
  }

  return (
    <figure className="preview">
      {url && (
        <video
          className="preview__video"
          src={url}
          controls
          playsInline
          preload="metadata"
          onLoadedMetadata={readFacts}
          onError={unreadable}
        />
      )}
      <figcaption className="preview__meta">
        <strong className="preview__name">{file.name}</strong>
        <span>
          {formatBytes(file.size)}
          {facts && Number.isFinite(facts.duration) ? ` · ${formatClock(facts.duration)}` : ''}
          {facts && facts.videoWidth ? ` · ${facts.videoWidth}×${facts.videoHeight}` : ''}
        </span>
      </figcaption>
    </figure>
  );
}
