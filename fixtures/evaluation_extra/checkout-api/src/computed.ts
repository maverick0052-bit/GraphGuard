// A computed URL cannot be linked to a route from static text alone.
export async function fetchConfigured(baseUrl: string, path: string) {
  return fetch(baseUrl + path, { method: "GET" });
}
