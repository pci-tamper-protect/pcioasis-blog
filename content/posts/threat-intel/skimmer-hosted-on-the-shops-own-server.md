---
title: "When the shop's own server takes the cards: a WooCommerce skimmer with no attacker domain"
slug: "skimmer-hosted-on-the-shops-own-server"
date: 2026-12-26
draft: true
description: "On three WooCommerce shops, the card skimmer was delivered by the shop's own server and, on two of them, we saw the stolen card posted back to it. No outside domain appears in the browser. How it works, what to search for, and why cleaning the page isn't enough."
categories: ["threat-intel"]
tags: ["e-skimming", "magecart", "woocommerce", "wordpress", "backdoor", "threat-intel", "indicators"]
author: "PCI Oasis research"
canonicalURL: "https://www.pcioasis.com/blog/posts/threat-intel/skimmer-hosted-on-the-shops-own-server/"
ShowToc: true
TocOpen: true
---

## Summary

Most card skimmers give themselves away by talking to a server that has nothing to do with the shop. We found one that doesn't. On three WooCommerce shops, **the shop's own server delivers the skimmer**, and the skimmer is written to **send the stolen card back to that same server**.

- **The skimmer uses no outside domain in the browser.** A list of allowed domains, a script inventory that looks for third parties, and a Content Security Policy that trusts the shop itself all see normal traffic.
- **The two addresses look like WooCommerce, but aren't.** They sit under `/wp-json/wc-api/v2/`, and they are missing from the site's public list of API routes.
- **Cleaning the page isn't enough.** Something on the server answers those addresses. Until it's gone, the attacker still has a way in.

We checked all three shops on the evening of 24 December (US time) with invented customer details, and didn't place an order. All three servers delivered the skimmer. On two, we typed a published test card, and the server accepted the stolen copy. On the third, the shop's card form didn't load for us, so we didn't see that last step.

We aren't naming the shops.

## How it works

### 1. A short inline script on checkout

The checkout page contains a short inline script. Its `id` is random, changes on every visit, and ends in `-js-after`, which is the ending WordPress gives to code attached to a script. It asks the shop's own server for more code and runs the answer:

```text
GET /wp-json/wc-api/v2/code?token=<64 hex characters>&t=<time>
```

### 2. The skimmer

The answer is JavaScript written for that shop's payment plugin. On one shop it reads the Authorize.net card fields as the customer types. On the other two it's built to put its own card form in place of the real Stripe one.

It takes the card number, expiry date and security code, plus the name, email, phone number and billing address.

### 3. The card goes back to the shop

```text
POST /wp-json/wc-api/v2/write
201 Created   {"success":true}
```

That is what two of the servers answered when the skimmer sent our test card. We can't see what the server does next. It may store the cards for collection or pass them on.

## Why the usual checks miss it

| Check | What it sees |
|---|---|
| Blocklist of attacker domains | Nothing. Every skimmer request goes to the shop |
| Content Security Policy | `'self'` is normally allowed, so both requests pass |
| Inventory of third-party scripts | No third party to list |
| The site's public API list (`/wp-json/`) | Neither address is listed. WordPress lets code register a route and leave it out |
| Searching page source for the script's `id` | A different `id` on every visit |

What does work is comparing **what the payment page runs** with what it's supposed to run, and looking at **what the server answers**.

## Check your shop

**In the browser, two minutes.** Put an item in the cart and open checkout. Press F12, choose the Network tab, type `wc-api` in the filter box and reload. A request to `/wp-json/wc-api/v2/code` is this skimmer.

**On the server:**

1. Save copies of the files, database and access logs first.
2. Search the access logs for `/wp-json/wc-api/v2/`. The `POST` requests to `write` show when cards were taken.
3. Search the theme's `functions.php`, `wp-content/mu-plugins`, the plugins and the database for `wc-api/v2`, `wcq load`, `wcq run`, `__GFC` and `front_inc`. The names may be disguised, so also look for PHP files that you don't recognise or that changed recently.
4. If the site has a code-snippets plugin, check its list for one you didn't add.
5. Change the admin, hosting and database passwords, and remove admin users you don't recognise.
6. Empty the page cache. It can keep serving the old script after the clean-up.
7. Load checkout again and confirm that both addresses now return 404.
8. Tell your payment processor.

## Indicators

| Indicator | Where we saw it |
|---|---|
| `/wp-json/wc-api/v2/code?token=` | All three shops. GET from checkout; returns the skimmer |
| `/wp-json/wc-api/v2/write` | In the code on all three; seen in use on two. POST from checkout; receives the card |
| `wcq load:`, `wcq run:` | All three. Error messages in the inline script on checkout |
| `__GFC` | The two shops with the fake Stripe form. A name the skimmer uses |
| `front_inc-js-after` | Two of the three. `id` of a separate inline script. We have also seen it on other shops with skimmers. Treat it as a reason to look, not as proof |

We searched public reports on 24 December and found none that describe these strings. If you've seen them, we'd like to hear from you.

## What this means for PCI DSS

Two PCI DSS v4 requirements cover this. **6.4.3** asks you to authorise every script on the payment page and assure its integrity, including your own inline scripts. **11.6.1** asks you to detect unauthorised changes to the page as the customer's browser receives it. Because the skimmer comes from the shop's own domain, a check that only looks at third-party scripts would pass this page.

PCI Oasis monitors checkout pages for injected and changed scripts, and helps shops put both requirements in place. If you find any of the strings above, [get in touch](https://www.pcioasis.com/) and we'll share what we know.
