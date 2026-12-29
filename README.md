# PCI Oasis Blog

Engineering content for teams building and operating PCI-compliant systems.

Published at: https://www.pcioasis.com/blog/

## Hosting

Hugo builds with `baseURL = "https://www.pcioasis.com/blog/"` into `dist/blog/`, and
[`.github/workflows/deploy.yml`](./.github/workflows/deploy.yml) deploys it as the
`pcioasis-blog` Cloudflare Worker ([`wrangler.toml`](./wrangler.toml), [`worker/index.js`](./worker/index.js))
on the routes `www.pcioasis.com/blog*` and `labs.pcioasis.com/blog*`. Everything else on those hosts still goes to Cloud Run.

The same Worker:
- mirrors the blog at `labs.pcioasis.com/blog/`. Every page's `<link rel=canonical>` (from `baseURL`) and a `Link: rel="canonical"` response header name the www URL, so search engines credit www;
- 301-redirects the old host `blog.pcioasis.com/*` to `www.pcioasis.com/blog/*`;
- 301s legacy labs post paths (e.g. `/blog/understanding-magecart`) to their Hugo URLs.

Local preview:

```bash
hugo --minify --destination dist/blog && wrangler dev   # http://localhost:8787/blog/
```

Links inside posts must be relative or start with `/blog/`; CI fails on root-relative links like `/posts/...`.

## Structure

```
posts/
├── secure-devops/          # CI/CD, pipeline security, credential-free deployments
├── identity-and-access/    # IAM, WIF, OAuth, RBAC, zero-trust identity
├── compliance-engineering/ # PCI DSS translated into engineering practice
├── cloud-security/         # GCP/Firebase/multi-cloud configurations
├── threat-intel/           # E-skimming patterns, adversary TTPs
└── detection-and-response/ # Monitoring, alerting, incident response
```

See [CATEGORIES.md](./CATEGORIES.md) for full category descriptions and PCI requirement mappings.

## Cross-posting to planetkesten.com

Posts are automatically synced to [www.planetkesten.com/blog](https://www.planetkesten.com/blog) whenever changes to `content/posts/**` are merged to `main`.

### How it works

1. Merging a post triggers [`.github/workflows/sync-to-planetkesten.yml`](./.github/workflows/sync-to-planetkesten.yml)
2. The workflow runs [`agents/sync_blog_posts.py`](https://github.com/pci-tamper-protect/pcioasis-ops/blob/main/agents/sync_blog_posts.py) from [pcioasis-ops](https://github.com/pci-tamper-protect/pcioasis-ops)
3. The script converts each Hugo post to plain markdown (strips frontmatter, converts `{{< figure >}}` shortcodes, prefixes image paths)
4. Converted content and images are written into [planet-kesten-site](https://github.com/kbroughton/planet-kesten-site) and a PR is opened for review

The Cloudflare Worker serving planetkesten.com injects `<link rel="canonical" href="https://www.pcioasis.com/blog/posts/...">` into the raw HTML at the edge, so www.pcioasis.com/blog remains the authoritative SEO source.

### Adding a new post

No extra steps needed — write and merge as normal. The sync PR will appear on [planet-kesten-site](https://github.com/kbroughton/planet-kesten-site/pulls) automatically.

### Manual trigger

```bash
gh workflow run sync-to-planetkesten.yml \
  --repo pci-tamper-protect/pcioasis-blog \
  --ref main
```

## This repo is public: check before you commit

Commits, branch names, draft PRs, and PR text with its edit history can be read by anyone. Only company names already cleared for publication, IoCs and TTPs belong here.

Install the hooks once per clone. They cover every worktree:

```bash
python3 scripts/public_check.py install
```

They check staged changes, file names, the branch name and the commit message against private term lists. Those lists are never stored in this repo. They're in a private bucket (ask the repo owner for its name and for access):

```bash
git config publiccheck.bucket BUCKET
git config publiccheck.config ~/.config/public-check/config.json
python3 scripts/public_check_config.py pull        # refresh your local copy
python3 scripts/public_check_config.py add block "some name"
```

Without the lists, the hook only warns.

The hooks run for `git commit`, `git merge` and `git am`. Git runs none for cherry-picks and most rebases, so those commits aren't checked again.

Git hooks don't see PR text, so check it before posting:

```bash
python3 scripts/public_check.py text pr-body.md
```

A list only catches the names that are on it, so read the diff yourself as well.

## Post Format

Each post is a Markdown file with YAML frontmatter. Compatible with Medium import and static site generators (Hugo, Jekyll, Ghost).

Frontmatter fields:
- `title` — display title
- `slug` — URL slug
- `date` — publication date (YYYY-MM-DD)
- `category` — one of the categories above
- `tags` — array of relevant tags
- `author`
- `canonical_url` — the www.pcioasis.com/blog/ URL (set this before cross-posting to Medium)
