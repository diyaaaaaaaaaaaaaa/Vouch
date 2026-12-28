/* In-page links cannot change the address: "#/..." is how pages are chosen. */
export function goTo(id: string) {
  const target = document.getElementById(id);
  target?.scrollIntoView?.();
  target?.focus({ preventScroll: true });
}
