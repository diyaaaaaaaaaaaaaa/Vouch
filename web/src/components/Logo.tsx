/* The symbol and the name. The symbol is decoration: the link is still named "vouch". */
export function Logo() {
  return (
    <span className="logo">
      <svg className="logo-mark" viewBox="0 0 64 64" aria-hidden="true">
        <path className="logo-left" d="M4 8h20l16 48H22z" />
        <path className="logo-right" d="M60 8H40L24 56h18z" />
        <path d="M32 32 24 56h16z" fill="#ffbe4a" />
      </svg>
      vouch
    </span>
  );
}
