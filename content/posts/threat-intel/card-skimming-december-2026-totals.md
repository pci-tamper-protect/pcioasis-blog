---
title: "1,749 sites: where the December card-skimming wave stands"
slug: "card-skimming-december-2026-totals"
date: 2026-12-26
draft: true
description: "Our new totals for the December 2026 card-skimming wave, what each number means, and what we're seeing on PrestaShop, on older Windows servers, in shared vendor scripts and on the blockchain."
categories: ["threat-intel"]
tags: ["e-skimming", "magecart", "prestashop", "woocommerce", "webrtc", "supply-chain", "pci-dss", "threat-intel"]
author: "PCI Oasis research"
canonicalURL: "https://www.pcioasis.com/blog/posts/threat-intel/card-skimming-december-2026-totals/"
ShowToc: true
TocOpen: true
---

We now have evidence of card-skimming code on **1,749 websites**. That covers several campaigns, not one, and the evidence is stronger for some sites than for others. This post breaks the number down, then shares what we've noticed about how four of the campaigns work.

No affected business is named here.

## The numbers

| How we know | Sites | Latest status |
|---|---|---|
| Our own scans saw a skimmer loader on the site | **415** | 226 still had it at our latest check, up to 26 December |
| A loader was added to the site's own JavaScript files (a separate campaign) | **492** | 336 still had it on 23 December |
| The site contacted a known attacker address in HTTP Archive's December crawl | **1,134** | Mostly leads: we haven't confirmed each one in a browser |
| **Distinct sites across all three** | **1,749** | |

Some sites are on more than one list, so the rows add up to more than the total.

- **From 53 of the 415, we captured the card-stealing code itself,** not just the script that loads it.
- **28 of the 415 were clean at our latest check.** The other 161 need a browser visit or another check before we can say.
- **The 415 isn't a straight update of the 302 we [published on 16 December](/blog/posts/threat-intel/brandstatic-webrtc-skimmer-campaign/).** That figure included 59 sites seen only in other people's browser recordings, and left out a loader that reads from the Base blockchain. This one does the opposite.

A loader on a page doesn't prove that cards were stolen there. It means that someone else could run code on the page.

## PrestaShop: the skimmer is in a text box

PrestaShop is the most common platform we could identify, with 130 of the 415 sites. On 101 of them, the loader was still there at our latest check.

In the largest group, the shop's files are untouched. The loader sits in the database, inside an ordinary content block such as "Custom text" or "CMS info". We looked at 130 sites in that group on 19 December, and 121 had it in a content block or a consent message.

The shops also have something in common. Of the 123 PrestaShop shops we compared, **89% run at least one of three blog modules** with published SQL injection advisories. In a comparison set of 173 other PrestaShop shops, 9% did.

| Module | Advisory |
|---|---|
| `ph_simpleblog` | [CVE-2021-36748](https://security.friendsofpresta.org/module/2021/08/20/ph_simpleblog.html) |
| `xipblog` | [CVE-2023-27847](https://security.friendsofpresta.org/modules/2023/03/23/xipblog.html) |
| `smartblog` | [CVE-2021-37538](https://security.friendsofpresta.org/module/2021/08/24/smartblog.html) |

SQL injection would let an attacker write straight into those content blocks, so this is our leading theory. It isn't proven: we can't see from outside which version a shop runs, and we haven't seen the server logs that would settle it.

This group's server has also gone quiet. The loader still tries to connect, but we haven't received card-stealing code from it. Remove it anyway, because whoever controls that server could start sending code again.

**Check:** open the content blocks in your back office and look for `<script`. Then update or remove those modules.

## Older Windows servers: one line at the end of a library

The 492-site campaign looks unrelated to the others. It mostly hits sites running Microsoft IIS and ASP.NET, including schools and government portals as well as shops. The attacker adds a line to the end of a standard JavaScript library, such as jQuery, that the site hosts itself.

- **It spreads by server.** When one site on a shared server was infected, its neighbours often were too. Checking the neighbours and other clients of the same web vendors added 228 sites.
- **Old lines stay, new ones are added.** When the first attacker addresses stopped working, new lines pointing to new addresses appeared below the old ones. On 23 December, 50 of the 336 sites had a line whose address still worked.
- **It doesn't need a checkout page.** The code watches every form field, and sends data only once it has a valid card number, an expiry date and a security code. A school fee form is as useful to it as a shop.

**Check:** compare your copies of common libraries with the official release of the same version. Look at the very last line.

## Shared vendor scripts: one file, many sites

Some attackers skip the shop and change a file that many sites load. In one case this month, a single line added to one vendor's script reached at least 36 of its customers' websites. The attacker's address used the same folder layout as the vendor's own, so it looked at home in a list of requests.

The vendor's file was restored on 24 December. We never received a second stage from the attacker's address, so we can't say what it would have done. We think this belongs to the campaign we call [BrandStatic](/blog/posts/threat-intel/brandstatic-webrtc-skimmer-campaign/), but haven't proved it.

**Check:** list the vendor scripts that load on your payment page. Ask each vendor how they would know if a file changed, and how fast they would tell you.

## Blockchain delivery: a fake form made for each shop

We've [written before](/blog/posts/threat-intel/etherhiding-webrtc-skimmer/) about loaders that read their next step from a blockchain, where nobody can take it down. We've now seen this on 92 of the 415 sites, across two blockchains.

What's new is how closely the last step is tailored. On five shops on PrestaShop, WooCommerce and other platforms, we captured a skimmer built for that one shop. Each carries a fake card form that copies the payment provider the shop really uses, including local providers in Europe and South America. A shopper would have little reason to doubt it.

**Check:** your checkout has no reason to contact a blockchain service. A Content Security Policy with a strict `connect-src` list stops that step.

## What to do this week

1. **Look at the page your customers get,** not only at your code. At least two of these four campaigns leave your source code unchanged.
2. **Check the payment step on both a phone and a computer.** Some skimmers appear on only one of them.
3. **If you find something, save a copy first.** Keep the access logs too. Then remove it, close the way in, change passwords and tell your payment processor.

PCI DSS already asks for much of this: **6.4.3** covers knowing and approving every script on the payment page, and **11.6.1** covers detecting unauthorised changes to it.

If you think your site is affected, write to security@pcioasis.com. We'll tell you what we have on it.
