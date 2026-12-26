---
title: "Why Content Security Policy doesn't stop this WebRTC card skimmer"
slug: "csp-does-not-stop-webrtc-skimmers"
date: 2026-12-17
draft: false
description: "A newer variant of the BrandStatic / TURNcoat skimmer drops the two HTTPS requests a Content Security Policy could see. It opens WebRTC straight to the attacker's IP, receives the skimmer and sends card data back over one encrypted channel, and borrows the page's own nonce to run. Step by step, with what does still work."
categories: ["threat-intel"]
tags: ["e-skimming", "magecart", "webrtc", "csp", "content-security-policy", "pci-dss", "threat-intel"]
author: "PCI Oasis research"
canonicalURL: "https://www.pcioasis.com/blog/posts/threat-intel/csp-does-not-stop-webrtc-skimmers/"
ShowToc: true
TocOpen: true
---

## Summary

- **Content Security Policy (CSP) is the control most shops lean on against web skimmers,** and for the classic kind it works. A strict policy stops the skimmer's script from loading (`script-src`) and stops the card data from being posted out (`connect-src`).
- **A newer variant of the [BrandStatic / TURNcoat](/blog/posts/threat-intel/brandstatic-webrtc-skimmer-campaign/) WebRTC skimmer gives CSP almost nothing to check.**
  - Its loader is a 2.7 KB inline script, saved in a shop's own content blocks.
  - It makes **no HTTP request at all.** It opens a WebRTC connection straight to a hard-coded IP address, receives the skimmer over that connection, and sends the stolen card data back the same way.
- **`connect-src` doesn't govern WebRTC,** and the draft CSP directive that would (`webrtc 'block'`) hasn't shipped in any major browser.
- **The loader borrows the page's own nonce** to run what it receives. So even a nonce-based `script-src` lets the skimmer run once the loader is on the page.
- **CSP never reports the WebRTC traffic,** because it doesn't check it. Reports can only come from the script side: if your policy forbids inline scripts or `eval`, the loader's attempts may show up there.
- **What still helps:**
  - a strict `script-src` with no `'unsafe-inline'`, which keeps this inline loader from starting at all;
  - watching what the browser actually receives, including database content, not just your files;
  - flagging any WebRTC connection on a payment page.

We found this variant on several small online shops still serving it on 17 December 2026. They aren't named here. We have notified many of the owners and are still working through the rest.

## What CSP was built to stop

A Content Security Policy is a response header that tells the browser where a page may load code from and where it may send data. Two directives matter for skimming:

- **`script-src`** decides which scripts may run: which origins, and whether inline scripts are allowed. A strict policy allows only scripts carrying a per-response random **nonce** or a known **hash**, and leaves out `'unsafe-inline'` and `'unsafe-eval'`.
- **`connect-src`** decides where scripts may connect: `fetch()`, `XMLHttpRequest`, WebSocket, `EventSource` and `sendBeacon()`.

A classic skimmer needs both doors. It loads from an attacker's domain, then posts the card data to a collector. Both are HTTP requests, so the browser checks the policy before either one leaves. That's why CSP is often presented as the main control for PCI DSS 4.0's payment-page script requirements (6.4.3 and 11.6.1).

{{< figure src="fig1-two-paths.svg" alt="Side-by-side flow: a classic skimmer passes two CSP checks, script-src and connect-src; the WebRTC skimmer's loader runs inline and its connection never reaches a CSP check" caption="Figure 1. A classic skimmer has to pass two CSP checks. The WebRTC skimmer's network traffic never reaches one." >}}

## The earlier variant gave CSP one chance

When we [first wrote about BrandStatic](/blog/posts/threat-intel/brandstatic-webrtc-skimmer-campaign/), its loader made two ordinary HTTPS requests before opening WebRTC. One fetched relay (TURN) credentials (`/_cf/ice`), and one exchanged the connection details (`/_cf/rel`). A `connect-src` allowlist on the payment page blocked those requests, so the WebRTC channel never opened, and we recommended exactly that.

That advice still holds for that variant. The one described here removes those two requests.

## The newer loader, step by step

{{< figure src="fig2-sequence.svg" alt="Sequence diagram: the shop server sends a page with a stored footer block; the browser's loader builds a hard-coded WebRTC answer, connects over UDP directly to the attacker relay, receives the skimmer, runs it with a borrowed nonce, and sends card data back over the same channel; no request reaches the CSP check" caption="Figure 2. One shopper visit. The only CSP checks are on script: whether the inline loader may run, whether `Function()` is allowed, and, if it isn't, whether the borrowed nonce is valid." >}}

1. **It lives in content, not code.** On each shop, the loader sits inside a footer or header block whose HTML the shop's admin panel saves in the database. On PrestaShop these are the "CMS info" and "custom text" blocks. A file-integrity check or code review of the shop's JavaScript finds nothing: the shop's files are unchanged.
2. **It splits its tell-tale names.** The constructor is built as `'RTC'+'Peer'+'Connec'+'tion'`, so a search for `RTCPeerConnection` misses it.
3. **It needs no signalling server.** A WebRTC connection normally needs both sides to swap a description of themselves (an "offer" and an "answer"), usually through a web server. This loader writes the answer itself. The answer contains:
   - the relay's IP address and UDP port;
   - the relay's fixed DTLS certificate fingerprint;
   - a fixed ICE password;
   - a single "host" candidate pointing at that IP.

   It then hands the answer to the browser as if a server had sent it. The relay has the matching settings, so the two ends connect with no web request in between.
4. **It checks for IPv6 first.** A quick STUN request to the relay's IPv6 address decides whether to connect over IPv6 or IPv4.
5. **The channel's name is the page address.** The data channel is labelled with `location.href` (prefixed `gz:` when the browser can decompress). The relay knows which shop and page it's talking to from the first packet.
6. **The skimmer arrives in pieces and runs.** The relay sends the skimmer, gzip-compressed, followed by `__EOF__`. The loader decompresses it and runs it, as described below. If nothing arrives within 10 seconds, it gives up quietly.
7. **The card data leaves the same way.** The skimmer waits for the shopper to press pay, reads the card fields, encrypts them and sends them back over the data channel.

Everything after step 1 happens inside the browser's WebRTC stack: UDP, then DTLS, then SCTP. It's encrypted, it isn't HTTP, and it doesn't show in server logs, web proxies or the browser's own DevTools Network tab.

## Why each part of CSP misses it

{{< figure src="fig3-csp-matrix.svg" alt="Matrix of skimmer steps against CSP controls: strict script-src blocks external and inline loaders; typical script-src with 'unsafe-inline' does not; connect-src only blocks HTTP signalling; the webrtc directive would block but no browser ships it; violation reports fire only when something is blocked" caption="Figure 3. Each CSP control against each step of this kit and its earlier variants." >}}

### `connect-src` doesn't apply to WebRTC

`connect-src` covers the browser's HTTP-style connection APIs. It has never covered `RTCPeerConnection`. The question has been open at the W3C since the first CSP drafts, and the eventual answer was a separate directive: `webrtc 'allow' | 'block'`, in CSP Level 3.

That directive isn't usable yet. Firefox's implementation bug and a WebKit request from April 2023 are both still open, and Chrome logs it as an unrecognised directive. A browser that doesn't recognise the directive skips it and still enforces the rest of the policy, so WebRTC stays allowed.

So a page with the strictest possible `connect-src` still lets this loader reach the attacker's IP.

### `script-src` decides only whether the loader starts

This is the one place CSP can win, and it depends on one setting.

- **With `'unsafe-inline'` allowed** (very common, because many commerce themes and plugins rely on inline scripts), the stored loader runs like any other inline script.
- **With a strict nonce or hash policy and no `'unsafe-inline'`,** the loader can't run. It came from the database, not from the page template, so it doesn't carry the response's nonce and its hash isn't on the list. The attack stops there.

If you can run strict `script-src` on your checkout, do. It's the most effective single CSP setting against this kit.

### Once the loader runs, it mints trusted scripts

The loader runs what it receives in one of two ways:

- it calls `Function(code)`, which needs `'unsafe-eval'`;
- if that's blocked, it creates a new `<script>` element and copies a nonce from a script already on the page.

{{< figure src="fig4-nonce.svg" alt="Code panel showing the loader copying s.nonce from an existing script onto a new script element; the browser's CSP check sees a valid nonce and allows it" caption="Figure 4. A nonce proves a script came with the page, not that it's yours. Any code already running can read it." >}}

Browsers hide the `nonce` attribute from CSS selectors and `getAttribute()`, to stop it leaking through styling tricks. But the `.nonce` property stays readable by any script on the page. That's by design: the page's own code needs it to add trusted scripts.

So the borrowed nonce is valid, and the skimmer runs. The same holds under `'strict-dynamic'`, where trust passes from a nonce-bearing script to whatever it adds.

### A compromised vendor file is already trusted

In other branches of the same campaign, the loader was appended to a file from a vendor the shop allowlists: a marketing pixel, or a structured-data script. An allowlist in `script-src` trusts the vendor's origin, not the file's contents, so the changed file runs.

Subresource Integrity (an `integrity` hash on the `<script>` tag) catches a changed file. A hash in `script-src` doesn't replace it: for an external file, the tag needs a matching `integrity` hash too. Most third-party tags can't use them, because the vendor updates the file.

### What gets reported, and what doesn't

CSP's reporting (`report-to` / `report-uri`) sends a report when something breaks the policy, or would break it in report-only mode. The WebRTC connection and the card data never do, so they're never reported.

The script side can be. A policy without `'unsafe-inline'` reports the inline loader. A policy without `'unsafe-eval'` reports the `Function()` call, even when the borrowed nonce then lets the skimmer run. Treat an unexplained inline or `eval` report on a payment page as a lead. With `'unsafe-inline'` and `'unsafe-eval'` both allowed, there is no report at all.

## What does work

1. **Strict `script-src` on payment pages:** nonces or hashes, no `'unsafe-inline'`, and no `'unsafe-eval'` if you can manage it. That stops this inline loader from starting at all. Where a vendor's file can be pinned, add Subresource Integrity.
2. **Watch what the browser receives, not what's in your repository.** This loader was in the database. PCI DSS 11.6.1 asks you to detect changes to the payment page *as received by the consumer's browser*; content-block HTML counts. Compare rendered pages, including inline scripts, against a known-good baseline.
3. **Treat WebRTC on a payment page as an alarm.** Checkout pages almost never need `RTCPeerConnection`. A small monitoring script, or a synthetic browser that records WebRTC, can flag any connection created on a payment page, especially one whose candidates point at a public IP you don't own. That signal doesn't depend on any domain list, and it's what found these shops.
4. **Audit and lock down content fields.** Search the CMS tables for `<script`, `onerror=` and `RTC`. Limit who can edit footer and header blocks, and check admin and database access logs for when the block changed and who changed it.
5. **Keep the HTTP-side controls.** `connect-src` allowlists still stop the HTTP-signalling variant and loaders that fetch from blockchain nodes ([EtherHiding](/blog/posts/threat-intel/etherhiding-webrtc-skimmer/)). Just don't count on them alone.

## What to look for

In page HTML and inline scripts (strings found in the loader):

- `'RTC'+'Peer'+'Connec'+'tion'`, or other split spellings of `RTCPeerConnection`
- a JavaScript string containing an SDP answer: `a=setup:passive`, `webrtc-datachannel`, `typ host` and an IP address
- `createDataChannel(` with `location.href` as the label, and the marker `__EOF__`
- `DecompressionStream('gzip')` near `createDataChannel`

Network indicators for this family:

```
95.164.123.166          udp/3479   relay (IPv4)
2a12:bec4:1460:50::2    udp/3479   relay (IPv6); STUN probe on udp/3478
```

We share samples and full indicators with response teams and affected merchants on request: security@pcioasis.com.

## Sources

- W3C WebAppSec, [CSP and WebRTC (issue #92)](https://github.com/w3c/webappsec-csp/issues/92)
- Mozilla, [Implement CSP 'webrtc' directive (bug 1783489)](https://bugzilla.mozilla.org/show_bug.cgi?id=1783489)
- WebKit, [CSP "webrtc" directive (bug 255651)](https://bugs.webkit.org/show_bug.cgi?id=255651)
- MDN, [Content-Security-Policy: connect-src](https://developer.mozilla.org/en-US/docs/Web/HTTP/Headers/Content-Security-Policy/connect-src)
- Central CSP, [webrtc directive reference](https://next.centralcsp.com/en/docs/web-security/policies/content-security-policy/directives/webrtc)
- PCI Oasis, [BrandStatic / TURNcoat: one WebRTC skimming kit, many doors in](/blog/posts/threat-intel/brandstatic-webrtc-skimmer-campaign/)
