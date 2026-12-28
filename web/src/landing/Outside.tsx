import { GITHUB, LINKEDIN } from "./sections";

/* The two links that leave the site. Each opens in a new tab. */
export function Outside() {
  return (
    <>
      <a href={GITHUB} target="_blank" rel="noopener noreferrer">GitHub</a>
      <a href={LINKEDIN} target="_blank" rel="noopener noreferrer">LinkedIn</a>
    </>
  );
}
