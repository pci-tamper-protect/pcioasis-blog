// Serves the Hugo build at https://www.pcioasis.com/blog/ and 301s the old
// blog.pcioasis.com host there. Static files come from the ASSETS binding
// (Hugo output in dist/blog/), so the Worker only decides which host is allowed.
const CANONICAL_ORIGIN = "https://www.pcioasis.com";
const BLOG_PREFIX = "/blog";

export default {
  async fetch(request, env) {
    const url = new URL(request.url);

    // Legacy host (GitHub Pages era): blog.pcioasis.com/posts/x/ -> www.pcioasis.com/blog/posts/x/
    if (url.hostname === "blog.pcioasis.com") {
      const path = url.pathname.startsWith(BLOG_PREFIX + "/") ? url.pathname : BLOG_PREFIX + url.pathname;
      return Response.redirect(CANONICAL_ORIGIN + path + url.search, 301);
    }

    // workers.dev preview: send the bare root to the blog index.
    if (url.pathname === "/" ) {
      return Response.redirect(new URL(BLOG_PREFIX + "/", url).toString(), 302);
    }

    return env.ASSETS.fetch(request);
  },
};
