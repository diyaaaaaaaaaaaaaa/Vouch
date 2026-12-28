/* The seven sections, in order. The hero lists them and each one labels itself. */
export const SECTIONS = [
  ["identity", "Identity and proof"], ["how", "How it works"], ["hub", "The hub"],
  ["task", "One problem, solved"], ["attacks", "Attacks"], ["check", "Check it yourself"], ["test", "Test it"],
];
export const GITHUB = "https://github.com/diyaaaaaaaaaaaaaa";
export const LINKEDIN = "https://www.linkedin.com/in/prachicccy/";
export const README = `${GITHUB}/Vouch#readme`;

export const labelOf = (id: string) => {
  const at = SECTIONS.findIndex(([name]) => name === id);
  return `0${at + 1} ${SECTIONS[at][1]}`;
};
