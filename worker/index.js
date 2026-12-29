// Serves the Hugo build (dist/blog/) at /blog/ on two hosts:
//   www.pcioasis.com/blog/   canonical
//   labs.pcioasis.com/blog/  mirror; every page's <link rel=canonical> (from Hugo's
//                            baseURL) plus a Link header name the www URL, so search
//                            engines credit www.
// The old GitHub Pages host blog.pcioasis.com 301s to www.
import { serveTotals, TOTALS_PATH } from "./totals.js";

const CANONICAL_ORIGIN = "https://www.pcioasis.com";
const BLOG_PREFIX = "/blog";
const MIRROR_HOSTS = new Set(["labs.pcioasis.com"]);

// Post URLs from before the Hugo move (labs-hosted blog) -> Hugo paths.
const LEGACY_PATHS = {
  "/blog/understanding-magecart": "/blog/posts/threat-intel/understanding-magecart/",
};

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    if (url.hostname === "blog.pcioasis.com") {
      const path = url.pathname.startsWith(BLOG_PREFIX + "/") ? url.pathname : BLOG_PREFIX + url.pathname;
      return Response.redirect(CANONICAL_ORIGIN + path + url.search, 301);
    }

    // workers.dev preview: send the bare root to the blog index.
    if (url.pathname === "/" && url.hostname.endsWith(".workers.dev")) {
      return Response.redirect(new URL(BLOG_PREFIX + "/" + url.search, url).toString(), 302);
    }

    // Routes are `<host>/blog*`, which also matches e.g. /blogroll or /blog-x: those aren't ours,
    // so hand them to the origin (Cloud Run) untouched.
    if (url.pathname !== BLOG_PREFIX && !url.pathname.startsWith(BLOG_PREFIX + "/")) {
      return fetch(request);
    }

    // /blog and /blog?utm_source=... -> /blog/ (keep the query for campaign attribution).
    if (url.pathname === BLOG_PREFIX) {
      return Response.redirect(new URL(BLOG_PREFIX + "/" + url.search, url).toString(), 301);
    }

    const legacy = LEGACY_PATHS[url.pathname.replace(/\/$/, "")];
    if (legacy) {
      return Response.redirect(new URL(legacy + url.search, url).toString(), 301);
    }

    if (url.pathname === TOTALS_PATH) {
      return serveTotals(request, env);
    }

    const response = await env.ASSETS.fetch(request);

    if (MIRROR_HOSTS.has(url.hostname) && response.status === 200) {
      const mirrored = new Response(response.body, response);
      mirrored.headers.append("Link", `<${CANONICAL_ORIGIN}${url.pathname}>; rel="canonical"`);
      return mirrored;
    }
    return response;
  },
};
