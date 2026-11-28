/** What the visitor sees while the API wakes up: the whole screen, so the
 * half-loaded page behind it never shows. */
export default function WakePanel({ leaving = false }: { leaving?: boolean }) {
  return (
    <div className={"wake-panel" + (leaving ? " is-leaving" : "")} role="status" aria-live="polite">
      <div className="wake-panel-inner">
        <p className="wake-panel-brand">LearnIO</p>
        <p className="wake-panel-title">{leaving ? "Ready" : "Getting things ready"}</p>
        <p className="wake-panel-note">
          The server sleeps when nobody&apos;s around, and the first visit wakes it. That takes up to a minute; the
          page opens by itself.
        </p>
        <div className="waking-bar" aria-hidden="true">
          <span />
        </div>
      </div>
    </div>
  );
}
