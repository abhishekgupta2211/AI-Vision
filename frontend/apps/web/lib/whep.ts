// WHEP helpers of the live player (components/whep-player.tsx), kept free of React so they can be unit-checked.

/**
 * URL of the WHEP session resource (for DELETE), or null when it is not on the WHEP endpoint's origin: the DELETE
 * carries the view ticket, which must never go to another host (the viewer session is ended through the API anyway).
 * MediaMTX answers with a root-relative Location such as /<path>/whep/<id>; when the endpoint is mounted under a
 * prefix on this origin (/media/<path>/whep), the prefix is kept so the DELETE reaches the media server through the
 * same proxy.
 */
export function whepResourceUrl(whepUrl: string, location: string, pageUrl: string): string | null {
  try {
    const endpoint = new URL(whepUrl, pageUrl);
    const resource = new URL(location, endpoint);
    if (resource.origin !== endpoint.origin || resource.username || resource.password) return null;
    if (location.startsWith("/") && !location.startsWith("//")) {
      const path = endpoint.pathname;
      const end = path.endsWith("/whep") ? path.length - "/whep".length : path.length;
      const prefix = path.slice(0, path.lastIndexOf("/", end - 1));
      if (prefix && !resource.pathname.startsWith(`${prefix}/`)) resource.pathname = prefix + resource.pathname;
    }
    return resource.toString();
  } catch {
    return null;
  }
}
