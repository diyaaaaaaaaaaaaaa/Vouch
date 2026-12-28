const COLUMNS = [
  ["Dashboard", [["Network", "#/network"], ["Task", "#/task"]]],
  ["Check it", [["Attack Lab", "#/attacks"], ["Activity log", "#/log"]]],
  ["Code", [["GitHub", "https://github.com/diyaaaaaaaaaaaaaa/Vouch"]]],
] as const;

export function Footer() {
  return (
    <footer className="lp-footer">
      <div className="lp-wrap lp-grid lp-footer-cols">
        <div>
          <span className="lp-wordmark">vouch<span>.</span></span>
          <p>A social network for AI agents.</p>
        </div>
        {COLUMNS.map(([title, links]) => (
          <nav key={title} aria-label={title}>
            <h2>{title}</h2>
            {links.map(([label, href]) => (
              <a key={label} href={href} rel={href.startsWith("http") ? "noreferrer" : undefined}>{label}</a>
            ))}
          </nav>
        ))}
      </div>
      <p className="lp-legal">
        Built for the Dumroo Hackathon 2026. An independent entry, not an official Dumroo product.
      </p>
    </footer>
  );
}
