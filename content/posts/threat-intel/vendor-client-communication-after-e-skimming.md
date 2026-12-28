---
title: "For vendors: how to communicate with your clients after an e-skimming breach"
slug: "vendor-client-communication-after-e-skimming"
date: 2026-12-28
draft: false
description: "If your platform, widget or shared script carried a card skimmer, your clients have to act too. What to tell them, when, the questions they'll ask, a notice you can copy, and the mistakes that cost trust."
categories: ["threat-intel"]
tags: ["e-skimming", "magecart", "incident-response", "vendors", "supply-chain", "pci-dss", "breach-notification"]
author: "PCI Oasis research"
canonicalURL: "https://www.pcioasis.com/blog/posts/threat-intel/vendor-client-communication-after-e-skimming/"
ShowToc: true
TocOpen: true
---

## Summary

If you run a checkout platform, a booking system, a chat widget or any script that loads on other companies' payment pages, one altered file can put a card skimmer on all of their sites at once. Your clients then have duties of their own: to their bank, to regulators and to their customers. **They can't meet those duties until you tell them what happened.**

- **Tell clients early, even if you don't have every answer.** Say what you know, what you don't, and when you'll write next.
- **Give them facts they can act on:** work out which indicators in the logs show when each site was first infected and when it was cleaned. Clients can then search that time window for affected customers.
- **Tell them every field the skimmer sent to its collector site**, not only the card fields. Names, emails, addresses and phone numbers are personal data, so in some regions privacy laws such as GDPR apply as well.
- **Determine the root cause: how the attacker got access.** You don't have to share all the details, but the main points are important in re-establishing trust with the client. Be prepared to give more details if they ask. In particular, determine whether you have all the logging you need, and enable it where it was missing.
- **Don't say "no evidence that cards were taken" unless you explain what you checked.** Skimmers run in the shopper's browser, so your server logs may show nothing.
- **Send one clear notice to every affected client**, and name one person who will answer questions.

**If you have outside counsel or a legal department, bring them in now.** Call your insurer and your payment processor in the first hour too. This is practical guidance, not legal advice.

## Why e-skimming is different

In a typical data breach, someone copies a database. In e-skimming, **the card is copied from the page as the shopper types it**. That changes what you can tell your clients:

- **"We don't store card numbers" doesn't help.** The skimmer never needed your database.
- **"The payment still went through" doesn't mean it was safe.** Many skimmers copy the card and let the real payment finish.
- **Your logs may be silent.** The stolen data goes from the shopper's browser to the attacker. Some skimmers use [WebRTC](/blog/posts/threat-intel/brandstatic-webrtc-skimmer-campaign/), the technology behind video calls, which ordinary web logs don't record.
- **The skimmer may not run for everyone.** Some only run on phones, on the payment step, or for some visitors. "We looked and it was fine" isn't proof.
- **A changed file has a date, but the attack may be older.** The attacker may have used another route first.

## When to tell clients what

These times are our suggestions. Your contracts and the law may require you to move faster.

| When | What to do |
|---|---|
| **First hours** | Save copies of the altered files, their earlier versions and the access logs. Then remove the skimmer, or switch off online card payments. Call your payment processor, lawyer and insurer |
| **Same day** | Send a first notice to every client that could be affected. Short is fine |
| **Within 72 hours** | Send each client its own details: sites, dates, data and what it needs to do |
| **At least weekly, until closed** | Send an update, even if it only says "nothing new" |
| **At the end** | Say how the attacker got in, what you changed, and who confirmed that it worked |

**Don't wait for the full investigation.** While you wait, shoppers may still be typing cards, and your clients' own reporting deadlines may be running.

## What every client needs to know

Your notice should answer these eight questions. They cover the same ground as the US Federal Trade Commission's [breach response guide](https://www.ftc.gov/business-guidance/resources/data-breach-response-guide-business), adapted for business clients. If you can't answer one yet, say so.

1. **Was my site affected?** Name the exact web addresses. "Some clients" makes everyone guess.
2. **When?** Give the first and last known dates, with the time zone, and say how you know. If the start is uncertain, say "since at least". To find the window, look for:
   - **First infected:** the earliest time the file changed in your version history, deployment or CDN logs; the first time it was served with a different size or hash; or the first request for a file the skimmer added.
   - **Cleaned:** when the clean file went live and cached copies were cleared, not just when you fixed the original.
3. **What data?** List every field the skimmer sent to its collector: card number, expiry date, security code, name, billing address, email, phone, password. Take the list from the skimmer's code or a captured request, not from what your form asks for.
4. **Has it stopped?** Say when you removed it, how you checked, and whether you have closed the way in. These are three different things.
5. **How many of my customers?** Give the number of orders on their site in the affected period. That is the largest likely number for completed orders. Shoppers who typed a card but never finished an order may also be affected.
6. **What do I have to do?** See the next section.
7. **What are you doing?** Investigation, processor, forensic firm, monitoring.
8. **Who do I call?** A name, an email address and a phone number that someone answers, holidays included.

## What your clients have to do

Many clients are small teams that have never handled a breach. Give them a list like this:

- **Tell your payment processor or acquiring bank now.** Many merchant agreements require it, and the card brands' deadlines are only days long. Ask what they need from you.
- **Ask a lawyer who else you must tell.** The rules depend on where your customers live. You may have to notify a regulator, your customers, or both, even though the fault was your vendor's.
- **Keep your records.** Save order lists for the affected dates, emails from the vendor and any security alerts.
- **Agree on who contacts customers.** One message from one side is better than two that disagree.
- **Clear your own caches** and remove any saved copy of the vendor's script.
- **Check your own site too.** Look for scripts you don't recognise, and change passwords you shared with the vendor.
- **Watch for scams.** Criminals copy breach notices. Tell customers you'll never ask for a card number by email or phone.

## Who has to notify whom

This is an outline, so check the details for your case.

- **Visa.** Its [What To Do If Compromised](https://usa.visa.com/dam/VCOM/download/merchants/cisp-what-to-do-if-compromised.pdf) guide applies to service providers and vendors as well as merchants. A suspected or confirmed compromise must be reported to Visa within **three calendar days**, and the acquiring bank told **immediately**.
- **Mastercard.** The acquiring bank reports to Mastercard, and its deadline is short: as we understand the current rules, 24 hours after it becomes aware. That's why clients should call their bank the same day.
- **PCI DSS v4.0.1.** Under requirement 12.9, service providers must acknowledge in writing that they're responsible for the account data they handle or could affect. When clients ask, they must also give their compliance status and say which requirements each side covers. It doesn't set a deadline for breach notices, but expect clients to ask for both.
- **EU GDPR.** Under [Article 33](https://gdpr-info.eu/art-33-gdpr/), a processor must tell the controller **without undue delay** after becoming aware of a personal data breach. The controller then normally has **72 hours** to tell the regulator, unless the breach is unlikely to put people at risk. Information can follow in stages.
- **Canada.** Under PIPEDA, the organization in control of the personal information [reports a breach](https://www.priv.gc.ca/en/privacy-topics/business-privacy/breaches-and-safeguards/privacy-breaches-at-your-business/gd_pb_201810/) that creates a **real risk of significant harm**, and tells the people affected as soon as feasible. Quebec's privacy law has its own rules, including a duty on service providers to tell their client promptly.
- **United States.** State laws differ. In California, a business that holds personal information for someone else must tell the owner of that data [immediately after discovering a breach](https://california.public.law/codes/civil_code_section_1798.82).

Your contracts may set shorter deadlines. Check them on day one.

## A first notice you can copy

Send it from an address your clients already know. Fill in the brackets, and have your lawyer read it if that won't delay it.

> **Subject: Security incident affecting card payments on [client site]: action needed**
>
> Hello [name],
>
> **On [date] we found that code which steals card details had been added to [our checkout / our script] on your site, [address].** We removed it on [date, time, time zone].
>
> **What we know**
> - It was on your site from at least [date] to [date].
> - It was built to send these fields to the attacker: [every field, including personal details such as name, email and address].
> - During that period, [number] card orders were placed through your site. We are treating all of them as possibly affected.
>
> **What we don't know yet**
> - [How the attacker got in / when it started / how many cards were taken.]
>
> **What we've done**
> - [Removed the code, replaced access keys, told our payment processor, hired an investigator.]
>
> **What we ask you to do today**
> 1. Tell your payment processor or bank. You can forward this email.
> 2. Ask your lawyer whether you need to notify customers or a regulator.
> 3. Keep your records for the dates above.
>
> **We'll write again by [date and time], even if nothing has changed.** Until then, call or email [name, phone, email].
>
> We're sorry. We know this affects your customers and your reputation, and we'll stay with you until it's resolved.
>
> [Name, title]

If the skimmer is still active when you write, say so in the first line and tell clients how to stop taking cards online.

## Questions your clients will ask

**Should I stop selling?** If the skimmer is still there, or you can't confirm that it's gone, stop taking cards online. Phone, in-person or hosted payment options may still be safe, but check each one first.

**Do I need to cancel or refund orders?** Usually not. The orders are real; the problem is that the card was copied. Customers should watch their statements and ask their bank about replacing the card.

**Do customers need a new card?** That's for their bank to decide. If the security code was exposed, a replacement is the safer choice.

**Why did I hear this from someone else first?** Security researchers, banks and card brands often spot skimmers before the vendor does, and they may contact your clients directly. If that has happened, say so plainly and confirm what is correct.

**How do I know it won't come back?** "We removed the code" isn't enough. Explain how the attacker got in, what you changed, and who is now checking the live payment page.

**Who pays for this?** That depends on contracts and insurance. Don't promise or refuse anything in the first notice. Say when you'll have an answer.

## Seven mistakes that cost trust

1. **Waiting for certainty.** Clients forgive "we don't know yet" more easily than "we've known for two weeks".
2. **Hiding the news** in a routine maintenance email.
3. **Saying "a small number of customers"** without giving the number.
4. **Blaming the client**, or a supplier, before the facts are in.
5. **Deleting the evidence.** Overwriting the bad file without keeping a copy makes it hard to say what was taken, and when.
6. **Fixing the file but not the way in.** If the attacker still has access, the skimmer can come back.
7. **Going quiet.** If you miss a promised update, clients will assume the worst.

## Prepare before it happens

- Keep an up-to-date list of client security contacts, with a phone number for holidays.
- Turn on version history and access logs for every script you serve.
- Know which clients load which file, so you can answer "was my site affected?" in minutes.
- Agree in your contracts who tells whom, and how fast.
- Give clients an integrity hash for scripts that don't change often, so a browser refuses an altered copy.
- Monitor your clients' payment pages as a shopper sees them. PCI DSS requirements **6.4.3** and **11.6.1** cover the scripts on those pages and how to detect unauthorised changes.

## How we can help

PCI Oasis finds skimmers on live payment pages and tells the companies affected. If you're a vendor in this position, we can share what we saw, check the facts in your notice, and confirm from the outside that the code is gone, all free of charge. We also monitor payment pages for vendors and their clients. [Get in touch](https://www.pcioasis.com/).
