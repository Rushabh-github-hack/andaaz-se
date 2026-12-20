export default function ErrorMessage({ children, id, tone = 'error' }) {
  if (!children) return null;
  return (
    <p className={`msg msg--${tone}`} id={id} role={tone === 'error' ? 'alert' : 'status'}>
      <span aria-hidden="true">{tone === 'error' ? '⚠' : 'ℹ'}</span>
      <span>{children}</span>
    </p>
  );
}
