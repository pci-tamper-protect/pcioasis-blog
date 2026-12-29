---
title: "Skimmers in your content, not your code"
slug: "skimmers-in-stored-content"
date: 2026-12-28
draft: false
description: "Card skimmers are increasingly written into the content a shop stores and renders (form labels and their translations, CMS blocks, ordering-platform settings), not into its code. Code reviews and file-integrity checks miss them. How it works, why it works, and how to find and prevent it."
categories: ["threat-intel"]
tags: ["e-skimming", "magecart", "cms", "pci-dss", "6.4.3", "11.6.1", "threat-intel"]
author: "PCI Oasis research"
canonicalURL: "https://www.pcioasis.com/blog/posts/threat-intel/skimmers-in-stored-content/"
ShowToc: true
TocOpen: true
---

## Summary

- **Where the code was.** In the BrandStatic / TURNcoat campaign we keep finding the skimmer's loader **in data the shop stores and renders as HTML**, not in its JavaScript files. That data includes:
  - a checkout form's field label, or its translation;
  - a footer or header content block saved through the shop's admin panel;
  - a page-content setting in a hosted online-ordering platform.
- **How widespread.** We've seen this on **more than a dozen sites**, on several unrelated platforms, in at least three countries.
- **Why it's missed.** Code reviews, file-integrity monitoring and repository scans all look at code. The shop's code never changes, so they find nothing.
- **The fix** is to watch what the browser actually receives, keep HTML out of fields that don't need it, and control who and what can write to those fields.

We don't name any affected business here. The examples are composites, with details changed.

## What it looks like

Three shapes we've seen, simplified:

**1. A form label or its translation.** Many shops keep their checkout's field labels ("Card number", "CVV") in a translation table or resource file, one entry per language. The label is rendered into the page as HTML. The attacker appends a hidden image whose error handler runs code:

```html
Card number<img src=x style="display:none" onerror="/* loads the skimmer */">
```

The label looks the same to a shopper. If the attacker edits more than one language, each of those versions of the checkout carries it.

**2. A content block.** Shop platforms let administrators put HTML into the header, footer or a sidebar ("custom text", "CMS info", "promo banner"). The attacker adds an inline `<script>` there. It runs on every page that shows the block, checkout included.

**3. A platform setting.** Hosted ordering and checkout platforms let each brand customise page content, banners or tag-manager IDs from a dashboard. The attacker changes one setting, either to inject markup or to swap the brand's tag-manager container for one they control. Nothing on the brand's own servers changes.

In each case the stored snippet is small: a few hundred bytes to about 3 KB. Its job is to load or receive the real skimmer. In this campaign that often means a WebRTC connection that ordinary security tools don't see ([why Content Security Policy doesn't stop it](/blog/posts/threat-intel/csp-does-not-stop-webrtc-skimmers/)).

## Why it works

- **The code never changes.** Reviews, pull requests, Subresource Integrity and file-integrity monitoring all watch files. A database row isn't a file.
- **Content fields often allow HTML.** Labels and translations are routinely rendered without escaping, so a translator can add emphasis or a link. Content blocks are designed to hold HTML.
- **Many ways to write the field.** Admin and editor accounts, translation-management tools, import jobs, platform APIs and integrations, and anyone with database access can all change content. Each is an attack path, and few are logged as carefully as a code deploy.
- **Inline code is usually allowed.** Many shops run a Content Security Policy that permits `'unsafe-inline'`, because themes and plugins depend on it. That lets an injected inline handler or script run.

## How to find it

1. **Check the page the browser receives.** Fetch your checkout and payment pages, as a phone and a desktop and in each language, and compare them with a known-good copy. PCI DSS v4.0 requirement 11.6.1 asks for exactly this: detect unauthorised changes to the payment page *as received by the consumer's browser*.
2. **Search your stored content.** Search the database tables behind labels, translations, CMS blocks and settings for:
   - `<script`, `onerror=`, `onload=` and `javascript:`;
   - `eval(`, `atob(` and `localStorage`;
   - `RTCPeerConnection`, including split spellings like `'RTC'+'Peer'`;
   - long base64 strings.

   Do the same in translation files and exports.
3. **Read the change history.** For any field you find, check who last changed it, when, and from where: admin audit logs, database binlogs, translation-tool history, platform audit trails.
4. **Inventory inline scripts too.** PCI DSS 6.4.3's script inventory has to include inline scripts and handlers, not only `<script src>` files. A new one on a payment page is an alert.

## How to prevent it

- **Escape labels and translations.** If a field only needs text, render it as text. Where formatting is needed, use a maintained HTML sanitizer with a short list of allowed tags, attributes and URL schemes. Stripping event handlers alone isn't enough: a link can still carry `javascript:`.
- **Tighten who can write content.** Use separate roles for translators and content editors, MFA on every admin and platform account, short-lived API keys, and no shared logins. Review integrations and import tools that write to content tables.
- **Log content changes like deploys.** Record who changed which field, with before-and-after values, and alert on changes to anything rendered on checkout pages.
- **Use a strict script policy on payment pages.** A Content Security Policy with nonces or hashes and no `'unsafe-inline'` stops an ordinary injected inline script or handler from running. It's the most effective CSP setting against this pattern, but not a complete one: code that already runs on the page can reuse a valid nonce. Generate a new, unpredictable nonce for every response, and review the scripts you trust.
- **Watch for WebRTC on payment pages.** Checkouts almost never need `RTCPeerConnection`. A connection created there is a strong signal, whatever loaded it.

## If you find one

- **Save evidence before you change anything.** Save the field's value, its change history and a copy of the rendered page.
- **Then remove the injected content.**
- **Rotate credentials:** passwords and keys for every account and integration that can write to that content.
- **Tell your payment provider or acquirer** that card data entered during the exposure window may have been compromised.
- **Ask for help if you need it.** We're glad to help analyse what was injected: security@pcioasis.com.
