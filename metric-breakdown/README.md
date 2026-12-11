# Part 2: Breaking down the 90-day repeat metric

**Metric:** the share of customers who complete another booking within 90 days of a completed booking.

All counts below come from [`evidence.md`](evidence.md). `evidence.py` generates that file from the discovery engine's tagged reviews, which it opens read-only. `discovery-engine/` is not modified. Regenerate it with:

```bash
cd discovery-engine && .venv/bin/python -B ../metric-breakdown/evidence.py
```

> **What the evidence can and cannot show.** The corpus is 1,700 in-scope public reviews, and public reviews skew towards complaints. The evidence can tell us which reasons customers give and how those reasons differ by category. It cannot estimate the metric itself or the probability of any branch. Every share below is a comparison among reviewers, shown with its n.

---

## 0. Definition choices (fixed before decomposing)

| Choice | Decision | Why |
|---|---|---|
| Unit | **One anchor per customer**: their first completed booking in the period. Success means any further completed booking within 90 days of it | "Share of customers" reads as customer-level. Anchoring on every booking would over-weight frequent bookers, who repeat anyway |
| Cross-category | Counts as a repeat | A salon customer who books a plumber is the platform working |
| Warranty revisits / rework | **Excluded** from the numerator | Otherwise failed jobs raise the metric. Painting and pest-control warranty disputes are common in the corpus |
| Cancelled or never-delivered bookings | Neither anchor nor repeat | But they matter: a failed second attempt is one of the ways the metric is lost (branch C) |
| InstaHelp, Native products | Excluded, as in Part 1 | The Q2 FY27 letter calls InstaHelp the "highest-frequency and most habit-forming offering". Including it would hide what drives the core services |

---

## 1. The decomposition

```
Repeat within 90d  =  Σ over next needs k:
                      P(need k arises within 90d)          ← A. NEED        (mostly outside the product's control)
                    × P(customer brings need k to UC)      ← B. CHOICE      (the product's main lever)
                    × P(that UC booking completes)         ← C. COMPLETION  (operations plus product)
```

When a customer does not repeat, there are three different stories behind it: *no need arose*, *the need went elsewhere*, or *they tried and it failed*. Each needs a different fix, so the tree keeps them apart.

| Node | What it means | Product can influence? | Evidence from the discovery engine | How to measure from the customer side or public data |
|---|---|---|---|---|
| **A1 Same-category cycle** | How soon the same service is needed again (salon about monthly, cleaning around festivals and seasons, AC about twice a year, painting every few years) | **No.** Reminders can shift timing at the margin | Only 3 of 240 returners state a cadence, so the cycle lengths are **hypotheses**. Management: "Consumer habits such as booking frequency and time to return evolve gradually" (Q2 FY27 letter) | Survey: "When did you last need X, and the time before?" Google Trends seasonality per category |
| **A2 Cross-category needs** | A different home need arising (plumber after cleaner) | **Partly**, through awareness of the range | Returners value one app for many jobs: "The convenience of booking different services through one app…" (`appstore:14728746706`) | Survey: list of home-service needs in the last 90 days, and who handled each |
| **A3 Trigger events** | Breakdown, festival, move, guests | **No** for the event itself. **Partly** for being top of mind when it happens | `need_trigger` n=271: breakdown 58 (mostly AC), move/renovation 22, festival/event 19, routine upkeep 10, 163 unmatched by keyword | Same survey. Seasonality from Trends |
| **B1 Last job done well** | First-time-right, on time, skilled, polite | **Yes**, through training, matching, audits | Churners (n=773): job done properly 27%, on time 26%, skilled 22%. Returners (n=240) most often name skill (58), job done properly (33), on time (30) | Post-job survey or mystery shop: "Was it fixed or finished? Did they arrive in the slot?" |
| **B2 Recovery when it went wrong** | Reaching a human, refunds, honoured warranty | **Yes** | The **top churner theme**: "help when things go wrong" 38% (AC 51%). Refunds/cancellation 27%. Rarely named by returners (20/240), which is expected because customers without a problem have no reason to mention it | Survey of customers who had a problem: "Was it resolved? How many contacts?" Consumer-forum complaint volume (public) |
| **B3 Price felt fair** | No stacked fees, visit fee or parts surprises, quote matches booking | **Yes** | Churners: fair, upfront prices 34% (AC 49%, handyman 47%). Honesty 20% (AC 39%) | Mystery-shop the final bill against the listed price. Public price list compared with local quotes |
| **B4 Recall and ease of rebooking** | UC is the first thought, rebooking takes one tap, the same pro is available | **Yes** | "What's the point of the rebook feature when you make all the previous professionals unavailable." (`playstore:cebb11f0-9c35-4bd1-a1b7-6916b231c5ec`). Keyword same-pro / off-app signal: n=5 | Survey: "Next time you need X, what will you do first?" (unaided) |
| **B5 Leakage to alternatives** | Local technician, the pro off-app, OEM service centre, competitor app, maid or DIY | **Partly**: price, guarantee and same-pro rebooking compete with these | `alternatives_outside_app` n=120: local 42, competitor app 12, OEM 11, maid/DIY 5, 52 unmatched. Off-app hiring: n=1 in this field and n=5 by keyword search. Part 1's report gave n=12, but that was the report model's own count | Survey: share of need: "Of your last N home jobs, how many went through UC?" |
| **C1 Slot and serviceability** | A slot exists, the city or pincode is served | **Partly** (supply density) | Tier 2 complaints about unavailability (small n) | Public: check slot availability by pincode in the app without booking |
| **C2 Pro doesn't cancel or reschedule** | The booked job happens as booked | **Yes** | Salon churners (n=40): on time 40%, refunds/cancellation 40%. Golden set: 6 of 17 hand-picked in-scope items were bookings **never delivered** (mixed categories, chosen for coverage, not a sample) | Mystery shop and survey: "Was your last booking cancelled or moved by UC or the pro?" |
| **C3 Package fits** | No 2-bathroom minimum for a 1BHK, minimum order values for small jobs | **Yes** | Part 1 Q8 rank 6 (n=39) | Public: read the package rules in the app |

### The split that matters most for the product

Customers who leave fall into two groups:

- **Dissatisfied churn** (B1–B3). The last job or its recovery failed. This group dominates the corpus with 773 won't-rebook or switched.
- **Satisfied leakage** (B4–B5). The job was fine, but the next one went to the same pro off-app or to a cheaper local provider. Public reviews barely capture this: the keyword signal is n=5. Happy leavers rarely post, and some of those who do are advising others, for example YouTube commenters telling viewers to take the therapist's number and book privately (`youtube:UgxWEzJX_7gwfAqLn9Z4AaABAg`). **This branch can only be sized by the customer survey.**

---

## 2. How the metric behaves across segments

### Service category (the only segment with enough evidence)

| Category | Reviewers stating intent | Positive share among them (relative only) | Hypothesised cycle vs 90 days | Where the loss sits (share of that category's churners) |
|---|---:|---:|---|---|
| Salon (women) | 57 | 30% | **Within 90 days.** The metric matters most here | **C2 completion and B4 same pro**: on-time 40%, refunds/cancellation 40% (n=40) |
| Spa / massage | 16 | 44% (small n) | Within 90 days | Package fit (minimum order) and off-app therapists. Too few reviews for shares |
| Cleaning | 183 | 31% | Festival or quarterly, so near the edge | **B1 quality**: job done properly 48% is the top theme, then support 28% (n=127) |
| AC / appliance | 126 | **10%** | Seasonal or breakdown-driven, often beyond 90 days | **B2 + B3 trust**: support 51%, price 49%, honesty 39% (n=114) |
| Plumbing / electrical / handyman | 89 | 16% | Event-driven | **B3 + B2**: price 47%, support 43% (n=75) |
| Painting, pest control | 16, 7 | 0% (small n) | Years / about 6 months | Warranty. Mostly outside the 90-day window, and revisits are excluded by definition |

Category does two things to the metric. First, it **sets the ceiling**: a painting customer rarely needs painting within 90 days. Second, it **moves the loss to a different node**. In high-frequency categories the loss is in completion and same-pro rebooking. In repair categories it is in trust. Comparing raw 90-day repeat across categories would therefore mislead. Compare each category with its own cycle, or measure share-of-need.

### City, household, acquisition channel: insufficient evidence

- **City: insufficient evidence (n=75 of 1,700).** Hypothesis: Tier 2 losses sit in **C1/C2** (slots, pros travelling from distant hubs), while metro losses sit in **B3** (fee sensitivity). Tier 2 matters because its NTV grew about 37% YoY (Q2 FY27). Measure with a survey stratified by city tier and pincode slot checks.
- **Household: insufficient evidence (n=17).** Hypotheses: 1BHK and single households face **C3** package misfit. Homes with a regular maid have lower **A1** cleaning need. Large homes see understaffed crews (**B1**). Measure with survey screeners on home size and existing help.
- **Acquisition channel:** stated in 134 reviews. Customers from ads or social (n=71) report a gap between the ad and the real service, which raises **B1** expectations. One example: "he told me no machine cleaning, that is only to show  on video" (`youtube:UgxkUfaQP6hA1Lz9_7B4AaABAg`). Long-tenured returning customers (n=53) describe recent fee and support changes that wear down **B2/B3**.

---

## 3. Where the highest-potential opportunities are

Ranked on three criteria: **(a)** the product can influence it, **(b)** it acts inside the 90-day window, which favours high-frequency categories, and **(c)** how much evidence supports it. I did not combine these into a single score. The weights would be invented.

1. **Make the next booking actually happen in high-frequency categories (C2 + B4: salon, spa, recurring cleaning).** This ranks first because these are the categories where the need recurs within 90 days. That cycle is a hypothesis to confirm with the survey. If it holds, every failed or never-delivered booking is a direct loss to the metric. The evidence is thinner than for 2 and 3:
   - On-time and cancellation each appear in 40% of salon churners (16 of 40).
   - One salon customer cannot rebook their preferred professionals.
   - 6 of 17 hand-picked golden-set items were never delivered.

   Possible fixes: guaranteed slots with a penalty paid to the customer when the pro cancels, a standing booking with *the same* pro, and showing that pro's next free slot at the moment of rating. This also competes with taking the pro's number. *Customer-side check:* "Was your last booking cancelled or moved? Could you book the same professional?"
2. **Service recovery that works (B2, all categories, sharpest in AC and handyman).** This is the most-named churner theme: 38% overall and 51% in AC. Part 1 found the sharpest tension here, between management reporting that AI chat resolves 90% of customer queries end-to-end and customers writing "AI chatbots make the experience a frustrating loop" (`playstore:7f1e6a8c-f893-44c2-bd66-0fd28cdce9e7`). Possible fixes: one-tap escalation to a human after a failed fix, and warranty revisits booked without a fresh fee. *Check:* "Was your problem resolved, and in how many contacts?"
3. **Price trust at the doorstep (B3 + B5: AC, appliance, handyman).** Price is named by 49% of AC churners and 47% of handyman churners, and the local technician is the most-named alternative (42 of 120). Possible fixes: a binding quote before the visit, the visit fee credited against the repair, and a public parts price list. *Check:* mystery-shop the final bill against the listed price, and ask in the survey "Did you pay more than shown?"
4. **First-time-right cleaning (B1, cleaning).** This is the top theme for cleaning churners (48%, n=127), but it depends on training and supply, and cleaning sits near the edge of the 90-day window. It is high potential but slower to move. Image audits already exist (33M audited, Q2 FY27). Possible fix: give customers the before/after checklist. *Check:* "Was anything left undone?"
5. **Being present at trigger moments (A2/A3: cross-category).** Possible fixes: summer AC servicing, Diwali cleaning, prompts at move-in. The need itself is outside the product's control, but being the first thought is not. Only 108 of 271 stated triggers fall into a clear group, so the evidence is thin. I would treat this as a test, not a bet.

**Deliberately not prioritised:** painting and pest control (cycle beyond 90 days, small n, warranty work excluded from the metric), and city or household-specific plays (insufficient evidence until the survey exists).

---

## 4. Limits

- The corpus measures **what reviewers say**, not booking behaviour. The ranking above is a hypothesis to test with the customer survey and mystery shops in section 1, not a sizing.
- Themes reuse the engine's keyword grouping (`THEMES` in `engine.py`). `evidence.py` narrows three of them so that category nouns ("cleaning", "repair"), visitation fees and "rating" don't count as quality, punctuality or price complaints. A review can match several themes, so shares don't sum to 100%.
- `evidence.py` asserts that its rebooking counts match the engine's 2026-12-02 report (762 / 11 / 148 / 92). If the database is re-tagged, the assert fails on purpose: rerun the script and update the numbers in this file.
