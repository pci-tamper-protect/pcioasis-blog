---
title: "When the shop's own server takes the cards: a WooCommerce skimmer with no attacker domain"
slug: "skimmer-hosted-on-the-shops-own-server"
date: 2026-12-27
draft: false
description: "We found a card skimmer on eleven WooCommerce shops that is loaded from the shop's own server. On five of them, we saw the stolen card posted back to it. No outside domain appears in the browser. How it works, what to search for, and why cleaning the page isn't enough."
categories: ["threat-intel"]
tags: ["e-skimming", "magecart", "woocommerce", "wordpress", "backdoor", "threat-intel", "indicators"]
author: "PCI Oasis research"
canonicalURL: "https://www.pcioasis.com/blog/posts/threat-intel/skimmer-hosted-on-the-shops-own-server/"
ShowToc: true
TocOpen: true
---

## Summary

Most card skimmers give themselves away by talking to a server that has nothing to do with the shop. We found one that doesn't. On eleven WooCommerce shops, the page loads the skimmer **from the shop's own server**, and the skimmer is written to **send the stolen card back to that same server**.

- **The skimmer uses no outside domain in the browser.** A list of allowed domains, a script inventory that looks for third parties, and a Content Security Policy that trusts the shop itself and allows inline scripts all see normal traffic.
- **The two addresses look like WooCommerce, but aren't.** They sit under `/wp-json/wc-api/v2/`, and on the three shops where we checked, they were missing from the site's public list of API routes.
- **Cleaning the page isn't enough.** Something on the server answers those addresses. Until it's gone, the attacker still has a way in.

We found the first three shops in our own checkout scans, and the other eight by searching December's public HTTP Archive crawl for the same addresses. We visited the shops on the night of 24 December (US time) with invented customer details, and didn't place an order:

| What we saw | Shops |
|---|---|
| The script that loads the skimmer is on the shop's pages | 11 of 11 |
| The shop's server sent us the skimmer | 8 |
| The shop's server accepted the stolen copy of our published test card | 5 |

The gaps are limits of our test, not signs that a shop is safe. On three of the eight, no card form appeared for us, so there was nowhere to type the card. The last three shops' sites returned errors to our test browser, so we saw only the script in their pages.

There are probably more. A public crawl covers only some shops and some pages, and at least one of the eleven loads the script only at checkout.

We have contacted all eleven shops. We aren't naming them.

## How it works

### 1. A short inline script in the page

The page contains a short inline script. On most of the shops it's on the home page as well as at checkout. Its `id` is random, changes on every visit, and ends in `-js-after`, which is the ending WordPress gives to code attached to a script. It asks the shop's own server for more code and runs the answer:

```text
GET /wp-json/wc-api/v2/code?token=<64 hex characters>&t=<time>
```

### 2. The skimmer

The answer is JavaScript that differs from shop to shop, to suit the payment form. On the five shops that accepted our test card, we saw two kinds. Two read the shop's own Authorize.net card fields as the customer types. The other three show a fake card form, styled like Stripe's, in place of the real one.

It takes the card number, expiry date and security code, plus the name, email, phone number and billing address.

### 3. The card goes back to the shop

```text
POST /wp-json/wc-api/v2/write
201 Created   {"success":true}
```

Five servers answered `201 Created` when the skimmer sent our test card. We can't see what the server does next. It may store the cards for collection or pass them on.

## Why the usual checks miss it

| Check | What it sees |
|---|---|
| Blocklist of attacker domains | Nothing. Every skimmer request goes to the shop |
| Content Security Policy | Both requests go to the shop, so `connect-src 'self'` lets them pass. A strict `script-src`, with nonces or hashes and no `'unsafe-inline'`, can stop the inline script unless the server adds a valid nonce to it. Many shops allow inline scripts |
| Inventory of third-party scripts | No third party to list |
| The site's public API list (`/wp-json/`) | Neither address was listed on the three shops we checked. WordPress lets code register a route and leave it out |
| Searching page source for the script's `id` | A different `id` on every visit |

What does work is comparing **what the payment page runs** with what it's supposed to run, and looking at **what the server answers**.

## Check your shop

**In the browser, two minutes.** Put an item in the cart and open checkout. Press F12, choose the Network tab, type `wc-api` in the filter box and reload. A request to `/wp-json/wc-api/v2/code` is this skimmer. You can also view the page source and search for `wcq load`. Check the checkout page as well as the home page, because the script isn't always on both.

**On the server:**

1. Save copies of the files, database and access logs first.
2. Search the access logs for `/wp-json/wc-api/v2/`. `POST` requests to `write` show when the skimmer tried to send card details. They don't prove that a real card was taken: access logs rarely include what was sent, and some entries may be tests like ours or failed requests. Compare them with the response codes and with orders placed at the same time.
3. Search the theme's `functions.php`, `wp-content/mu-plugins`, the plugins and the database for `wc-api/v2`, `wcq load`, `wcq run`, `__GFC` and `front_inc`. The names may be disguised, so also look for PHP files that you don't recognise or that changed recently.
4. If the site has a code-snippets plugin, check its list for one you didn't add.
5. Change the admin, hosting and database passwords, and remove admin users you don't recognise.
6. Empty the page cache. It can keep serving the old script after the clean-up.
7. Confirm that the code answering both addresses is gone from the server. Don't rely on opening them in a browser: `write` answers `POST`, so a 404 there proves little. If you test, use the same method the skimmer used (`GET` for `code`, `POST` for `write`) with made-up data only, then load checkout again and check that neither request appears.
8. Tell your payment processor.

## Indicators

| Indicator | Where we saw it |
|---|---|
| `/wp-json/wc-api/v2/code?token=` | All eleven shops, in the inline script. GET; returned the skimmer on the eight that answered us |
| `/wp-json/wc-api/v2/write` | Seen in use on five. POST from checkout; receives the card |
| `wcq load`, `wcq run` | Error messages in the inline script that loads the skimmer |
| `__GFC` | Three of the shops with a fake card form. A name the skimmer uses |
| `front_inc-js-after` | At least four of the eleven. `id` of a separate inline script. We have also seen it on other shops with skimmers. Treat it as a reason to look, not as proof |

We searched public reports on 24 December and found none that describe these strings. If you've seen them, we'd like to hear from you.

## What this means for PCI DSS

Two PCI DSS v4 requirements cover this. **6.4.3** asks you to authorise every script on the payment page and assure its integrity, including your own inline scripts. **11.6.1** asks you to detect unauthorised changes to the page as the customer's browser receives it. Because the skimmer comes from the shop's own domain, a check that only looks at third-party scripts would pass this page.

PCI Oasis monitors checkout pages for injected and changed scripts, and helps shops put both requirements in place. If you find any of the strings above, [get in touch](https://www.pcioasis.com/) and we'll share what we know.
