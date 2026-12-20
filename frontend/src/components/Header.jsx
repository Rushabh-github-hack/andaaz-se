export default function Header({ onHome, showHome }) {
  return (
    <header className="site-header">
      <div className="site-header__inner">
        <div className="brand">
          <span className="brand__mark" aria-hidden="true">
            अ
          </span>
          <span className="brand__name">Andaaz Se</span>
        </div>
        {showHome && (
          <button type="button" className="btn btn--quiet" onClick={onHome}>
            New recipe
          </button>
        )}
      </div>
    </header>
  );
}
