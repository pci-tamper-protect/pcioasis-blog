---
title: "3rd Party Scripts: Improve Your Security Posture"
slug: "third-party-scripts-improve-your-security-posture"
date: 2026-12-28
draft: false
description: "Which widgets to take off your checkout page, which ones have to stay, what our data says about first-party and third-party infections, and why you should ask script vendors for proof of hourly testing."
categories: ["threat-intel"]
tags: ["e-skimming", "magecart", "third-party-scripts", "supply-chain", "pci-dss", "vendor-management", "checkout"]
author: "PCI Oasis research"
canonicalURL: "https://www.pcioasis.com/blog/posts/threat-intel/third-party-scripts-improve-your-security-posture/"
ShowToc: true
TocOpen: true
---

## Summary

Every script on your checkout page is someone you trust with your customers' cards. A chat widget or an ad pixel can usually read whatever a shopper types there, including card numbers, unless the card fields sit inside your payment provider's own frame.

- **Take off everything a customer can pay without.** Chat, ad pixels, session recording, pop-ups and reviews don't belong on a payment page.
- **About two thirds of the infected sites we've found were reached through a vendor.** Five vendors account for nearly all of them. Among sites infected now, it's close to an even split with the shop's own code.
- **Ask your script vendors for proof that they test hourly.** UserWay's accessibility widget was altered for about 11 hours on 17 December. A weekly check would probably have missed it.

## What our data shows

We track card skimmers, most of which hide their traffic in [WebRTC](/blog/posts/threat-intel/brandstatic-webrtc-skimmer-campaign/) or [blockchain lookups](/blog/posts/threat-intel/etherhiding-webrtc-skimmer/). This is where the malicious code sat on the sites where we could tell, as of 28 December 2026:

| Where the code sat | Infected now (363 sites) | All cases so far (610 sites) |
|---|---|---|
| **First party:** the shop's own pages or files | 180 (50%) | 198 (32%) |
| **Third party:** a vendor's script, widget or platform | 171 (47%) | 395 (65%) |
| **Tag manager:** a container the attacker controlled | 11 (3%) | 16 (3%) |
| **Other outside storage** | 1 (under 1%) | 1 (under 1%) |

**A few vendors account for almost all the third-party cases.** Five of them make up 388 of the 395:

| Vendor | Sites we found | State when we last checked |
|---|---|---|
| RenCommerce, a furniture shop platform | 142 | **Still infected** |
| A ticketing platform | 127 | Code gone from all 112 sites that answered. The rest didn't answer |
| UserWay, an accessibility widget | 48 | Fixed the same day |
| A second ticketing platform | 43 | Shared file is clean |
| A restaurant ordering platform | 28 | **Still infected** (27 sites) |

**When a vendor is infected, all its clients depend on how fast it acts.** UserWay restored its file in about 11 hours, and every client was protected by that one fix. RenCommerce's file was altered on 25 November and was still infected when we downloaded it on 29 December (UTC), more than a month later. A shop can't fix a vendor's file. It can only stop loading it.

**How to read these numbers**

- They describe what we have found, not all e-skimming. Finding one infected vendor adds all its clients at once, so the split can change quickly.
- They count website addresses, not companies. Some companies have several.
- "Infected now" means the code was still being loaded at our last check. That includes sites where the attacker's server no longer answers. We rechecked the vendors in the second table on 29 December (UTC).
- We confirmed with test cards that both ticketing platforms' code was stealing card details. We haven't confirmed that at the restaurant platform. For RenCommerce we rely on [Sansec's analysis](https://sansec.io/research/rencommerce-webrtc-skimmer).
- We couldn't tell where the code sat on another 32 sites infected now, and 143 across all cases. They aren't in the table.
- **Third party is probably still undercounted.** Report URI found [285 RenCommerce stores](https://blog.report-uri.com/one-jquery-file-285-stores-the-rencommerce-card-skimmer/), about twice as many as we did. We also left out 36 cinema sites whose platform was altered and has since been cleaned.
- "First party" is where the code sat, not how the attacker got in. A stolen password and a hacked web agency look the same from outside.
- Our [live dashboard](/blog/dashboard/) shows lower totals, because it doesn't count most of these vendors' sites yet.

*Corrected on 28 December 2026: the first version of this post left out most sites reached through an infected vendor. It wrongly said that third-party cases were 28% of the total and 1% of current infections.*

## It has already happened to these vendors

These incidents are all public. The vendors were victims too, and UserWay restored its file the same day.

| Type of script | Vendor | What was reported |
|---|---|---|
| **Accessibility widget** | UserWay | [Code added to its main widget file](https://blog.report-uri.com/magecart-supply-chain-attack-userway-accessibility-widget-compromised/) on 17 December, which loaded a skimmer for a list of target shops |
| **Accessibility widget** | accessiBe | [One client's settings file changed](https://sourcedefense.com/resources/sd-research/one-attacker-toolkit-four-third-party-providers-inside-a-webrtc-magecart-campaign/) |
| **Ad pixel** | Quorum | [Altered pixel](https://www.infohawk.com/news/2026-11-27-black-friday-webrtc-skimmer) in the week before Black Friday. [We confirmed 11 sites](/blog/posts/threat-intel/brandstatic-webrtc-skimmer-campaign/) |
| **Cookie banner** | Seers | [Edited banner setting](https://www.infohawk.com/news/2026-11-27-black-friday-webrtc-skimmer) on two shops |
| **Referral marketing** | NextBee | [A script it hosted for a client](https://sansec.io/research/quickfetch-supply-chain-attacks) |
| **A/B testing** | ABlyft | [Used as the way in](https://sansec.io/research/quickfetch-supply-chain-attacks) to two fashion shops |
| **Analytics** | SkyGlue | [An altered script](https://sansec.io/research/quickfetch-supply-chain-attacks) |
| **Privacy software** | Clarip | [Two hosted scripts changed](https://sansec.io/research/quickfetch-supply-chain-attacks) |
| **Ordering platform** | Opentender | [Code placed in a client's page content](https://sourcedefense.com/resources/sd-research/one-attacker-toolkit-four-third-party-providers-inside-a-webrtc-magecart-campaign/) |
| **Shop platform** | RenCommerce | [One altered jQuery file, 285 stores](https://blog.report-uri.com/one-jquery-file-285-stores-the-rencommerce-card-skimmer/) |

Look at the first eight. **A shopper doesn't need any of them to pay.**

## What to take off your checkout page

The test is simple: **if a customer can still pay safely and legally with it switched off, remove it.**

The products below are well-known examples of each type. Being listed here doesn't mean a product was compromised. The ones we know were are in the table above.

| Type | Examples | Do this instead |
|---|---|---|
| **Live chat and chatbots** | Intercom, Zendesk, Tidio | Link to a help page or show a phone number |
| **Ad and retargeting pixels** | Meta, TikTok, Quorum | Fire them on the confirmation page, or send the event from your server |
| **Session recording and heatmaps** | Hotjar, FullStory, Microsoft Clarity | Use them on product pages only |
| **A/B testing and personalisation** | Optimizely, VWO, ABlyft | Test earlier pages, or test from the server |
| **Reviews, loyalty and referrals** | Yotpo, Trustpilot, NextBee | Use them on product and confirmation pages |
| **Pop-ups and email capture** | Klaviyo forms, Privy | Use earlier pages, or a plain checkbox |
| **Accessibility overlays** | UserWay, accessiBe, AudioEye | Build accessibility into the page itself |
| **Social and video embeds** | Instagram feeds, YouTube | Remove them |

## What has to stay

| Type | Examples | How to limit the risk |
|---|---|---|
| **Payment fields** | Stripe Elements, Braintree, Adyen, Global Payments | Use the provider's framed fields, loaded from the provider |
| **Wallet buttons** | Apple Pay, Google Pay, PayPal | Load only the ones you offer |
| **3-D Secure bank check** | Your payment provider's version | Load it from the provider |
| **Fraud and bot checks** | Stripe Radar, Signifyd, reCAPTCHA, Turnstile | Keep one of each at most |
| **Your own checkout code** | Cart, tax, shipping | Host it yourself and watch it for changes |

**"Has to stay" doesn't mean "safe".** On the checkout platform above, one of the infected files was the platform's own copy of a payment script. If you host a copy of a provider's file, you have to check it too.

## What depends on your shop

- **Tag managers** (such as Google Tag Manager). Best removed: anyone with access to the container can add code to your checkout without touching your site. If you must keep one, use a separate container for checkout, with very few editors and approval for every change.
- **Cookie consent banners** (such as OneTrust, Cookiebot, Seers). Ask for consent earlier. If checkout has no optional trackers, you may not need the banner there. Check your local law.
- **Address lookup** (such as Google Places, Loqate). Useful, but you can call it from your server.
- **Analytics** (such as Google Analytics). Send the purchase from your server or the confirmation page.
- **Error monitoring** (such as Sentry). Host the script yourself, and turn off recording of form fields.

## Ask your vendors for proof of hourly testing

PCI DSS requirement **11.6.1** asks shops to check their payment pages for unauthorised changes at least once every seven days, or as often as their own risk analysis says. **Weekly may be enough for one shop. It's far too slow for a vendor whose script runs on hundreds of them.**

Here is why. UserWay's widget file was altered at 03:37 UTC and [restored at 14:34 UTC the same day](https://blog.report-uri.com/magecart-supply-chain-attack-userway-accessibility-widget-compromised/), about 11 hours later.

| How often the vendor checks | Chance that a check falls inside those 11 hours |
|---|---|
| Weekly | About 1 in 15 (11 of 168 hours) |
| Daily | A little under half (11 of 24 hours) |
| Hourly | Certain, and within an hour of the change |

The slower cases make the point too. The altered RenCommerce file is dated 25 November and was still being served when we checked on 29 December (UTC). An hourly check would have flagged it on the first day.

This assumes the check would recognise the change, which is why *what* they test matters as much as how often. Ask vendors to show you that they do both of these:

1. **Test the files they serve, every hour.** Fetch each script from its public address, as a browser would, and compare it with the approved release. Follow what the script loads next as well. In UserWay's case, the added code was short. The skimmer itself came from an outside storage address, and what that address served changed several times during the day.
2. **Test a few live client sites, every hour.** Open them in a real browser, on desktop and on a phone, and go as far as the payment page. Some skimmers only run on certain sites, devices or pages, so a check of the file alone can miss what shoppers get.

**What counts as proof**

- A recent test log or dashboard, with times and results, not just a policy document.
- The date of the last alert, and how long it took someone to respond.
- A written promise to tell you within a set time, such as 24 hours, if a script they serve is altered.
- A list of every outside address their script loads from.
- Who can publish a new version, and whether that needs multi-factor login and a second person's approval.

### An email you can send

> **Subject: How do you test the script we load from you?**
>
> Hello,
>
> We load your script on our website, and we're reviewing every third-party script for security. Please tell us:
>
> 1. Do you check the files you serve for unauthorised changes **every hour**? Can you share a recent log or report?
> 2. Do you also test live client sites in a real browser, including the payment page?
> 3. Which outside addresses does your script load from?
> 4. How quickly would you tell us if your script was altered, and who would contact us?
> 5. Does your script need to run on our payment page at all?
>
> Please reply by [date]. We'll remove scripts from our payment page where we can't confirm this.
>
> Thank you,
> [Name]

One shop asking may not change much. If a vendor hears it from many clients, hourly testing becomes part of what it takes to win business.

## Secure what stays

- **Keep a list** of every script on your payment page, with a reason and an approval for each. PCI DSS requirement **6.4.3** asks for this, and for a way to make sure scripts haven't been altered.
- **Set a strict Content Security Policy.** It limits where scripts can load from and where the page can send data. It won't stop everything: [some skimmers send card data over WebRTC](/blog/posts/threat-intel/brandstatic-webrtc-skimmer-campaign/), which these rules may not cover.
- **Use integrity hashes** for files that rarely change, so the browser refuses an altered copy.
- **Check the page as a shopper sees it,** on a phone as well as a desktop. Looking at your source code isn't enough.
- **Remove what you've stopped using.** Old tags from cancelled services still run.

## Start this week

1. Open your checkout, press F12, choose the Network tab, filter by JS and reload. Write down every outside domain.
2. Remove everything listed under [What to take off your checkout page](#what-to-take-off-your-checkout-page).
3. Send the email above to the vendors that are left.
4. Look for code you don't recognise in your own pages, theme and plugins. That's where the code sat on half of the sites infected now.

PCI Oasis monitors payment pages for added and changed scripts, so we have an interest in this advice. The first three steps need no product at all. If you find a script you can't explain, [get in touch](https://www.pcioasis.com/).
