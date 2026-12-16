// Dynamic destinations must remain unresolved; this source is never executed by GraphGuard.
export async function fetchFromUserUrl(url: string) {
  return fetch(url, { method: "POST" });
}
