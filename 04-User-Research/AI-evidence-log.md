# AI discovery evidence log

**Urban Company repeat-booking graduation project · Evidence reviewed 13 December 2026**

The discovery engine examined public feedback to generate research hypotheses about service experiences and later provider choice. The results do not establish Urban Company's 90-day repeat-booking rate or the effect of any solution. The project owner reports personally reading the 20 reference items and assigning labels using their own judgment. The file marks the entries `verified`; a separate independent review has not been documented.

## 1. Collection and analysis volumes

### Sources collected and retained

| Public source | Collected rows | Rows in cleaned export |
|---|---:|---:|
| Google Play reviews | 500 | 408 |
| Indian Apple App Store reviews | 500 | 462 |
| ConsumerComplaints.in | 170 | 169 |
| YouTube comments | 3,798 | 3,467 |
| Reddit, one manually exported thread | 23 | 23 |
| **Total** | **4,991** | **4,529** |

Counts are rows in the supplied gathering files and `cleaned_feedback.csv`. Comparing source and review ID, 462 collected records are absent from the cleaned export; five source rows have empty review text. The available exports do not establish a mutually exclusive reason for each of the 462 omissions, so they should not all be described as duplicates. The sources are convenience samples, not 4,529 identified customers or 4,529 analyzed records. Store and complaint pages may have changed since collection; App Store links below lead to the app page rather than a unique review.

### The session that produced the exported themes

The following figures come from the retained local session whose saved theme IDs match `theme_summary.csv`. They describe **one session**, not all engine runs. The session recorded the two source files twice: 9,982 uploaded row occurrences, including 10 invalid occurrences, leaving 9,972 valid occurrences. It retained 4,529 records and recorded 5,443 duplicate-exclusion occurrences: 4,529 repeated review IDs, 524 exact duplicates, 378 exact cross-source duplicates and 12 near duplicates. These are upload-row occurrences, not 5,443 distinct people or distinct source posts.

| Analysis stage, same session | Recorded count | Meaning |
|---|---:|---|
| Items examined / attempted | 122 | One attempt failed; 121 had successful cached outcomes. |
| Language screening holds | 69 | 66 classified other/mixed and 3 uncertain; excluded before in-scope extraction. |
| Service-scope holds | 2 | One InstaHelp and one uncertain scope. |
| English, in-scope results | 50 | Reached the run's target; the rest of the cleaned collection was not all analyzed in this run. |
| Eligible customer entries | 24 | Customer entries usable in the theme sample under this session's checks. |
| In-scope entries not eligible for themes | 26 | 12 classified professional, 7 unrelated, and 7 held for manual review. |
| Failed attempts | 1 | No model result was substituted. |

These stages reconcile as 69 + 2 + 50 + 1 = 122, and 24 + 26 = 50. The engine's language, scope and role checks are fallible; their labels are not independently verified facts. The separate source-comparison and unknown-field exports use a **31-entry** relevant-feedback denominator; the theme export uses **24 eligible entries**. These are different filters: the relevant view can include entries for manual review that the stricter theme view excludes. Do not mix their denominators. The 26-row classification and 9-row barrier exports are filtered views, not independent new samples.

## 2. Golden set and evaluation

The local file `golden_set_labeled.csv` has 20 reference entries from five sources. The project owner reports reading the items and assigning the labels based on their own judgment. Each row carries `human_validation_status=verified`; that metadata does not establish an independent second review or a formal annotation rubric. No such review or rubric was documented in the supplied materials. The set was used as a **development set**, not an independent holdout. The 20 records and their supplied reference labels are reproduced in Section 6.

The selected final development evaluation used Ollama `llama3.1:8b`, extraction v3 and analysis policy `research_checks_v3_2`. It compared 18 entries after two were held out: one mixed-language Reddit entry and one ConsumerComplaints entry held for uncertain service scope. The run reused 17 prior predictions after a policy-equivalence check; three entries were screened again. The evaluation compares categorical values by normalized exact match and set-valued category and journey-stage labels as sets. Six free-text fields require human adjudication and are not included in automatic agreement. Exact-match disagreement can reflect both a real extraction failure and a vocabulary mismatch; inspect the original text.

| Automatically compared field | Matches / compared | Match rate | Important qualification |
|---|---:|---:|---|
| Need type | 4 / 18 | 22.2% | 16 reference labels unknown; neither of the two known references matched. |
| Repeat booking status | 12 / 18 | 66.7% | All 12 matches were unknown; 0 / 6 known `returned` references matched. |
| Repeat within 90 days | 18 / 18 | 100% | Every reference was unknown: this cannot measure detection of 90-day returns or non-returns. |
| Sentiment | 14 / 18 | 77.8% | Agreement with supplied labels, not proof of semantic accuracy. |
| Service experience | 12 / 18 | 66.7% | Seven references unknown; 9 / 11 known references matched. |
| Subsequent service need | 11 / 18 | 61.1% | All 11 matches were unknown; 0 / 7 known references matched. |
| UC customer status | 15 / 18 | 83.3% | Five references unknown; 12 / 13 known references matched. |
| Journey stage | 0 / 18 | 0% | Exact-set agreement; stage vocabulary and extraction need review. |
| Service category | 5 / 18 | 27.8% | All five matches were unknown; a wording mismatch can count as an error. |
| **All nine automatic fields** | **91 / 162** | **56.2%** | Field-level aggregate, not percentage of reviews fully correct; dominated in places by unknown labels. |

Alternative provider, repeat barrier, repeat driver, opportunity theme, evidence quote and annotation notes require human review: **18 items × 6 fields = 108 unscored comparisons** in this run. The engine reported 63 exact quotes and 48 AI-supported observations among 70 extracted observations. An exact match only shows that text appears in the record; AI support is another model judgment, not human validation. Observation-level semantic accuracy was not measured.

### Failure cases from the evaluated set

1. **Repeated AC use missed:** App Store item `14815231009` has reference repeat status `returned` based on reported multi-year usage; the model predicted `unknown`. Exact intervals and a qualifying 90-day completion remain unknown. The reference need type is `recurring`; the prediction was `planned`.
2. **Service category mismatch:** Play Store item `2778010d-499d-4c79-b6de-4f1c0811d4e8` has reference category `AC servicing`; the prediction is `aircon chemical wash and servicing`. Exact-set comparison marks this as different although the descriptions may be compatible; semantic adjudication is required.
3. **Qualifying repeat is not inferred from an unresolved issue:** ConsumerComplaints item `3290776` describes repeated TV-repair work on the same fault; its reference is unknown for a qualifying later booking. A warranty/redo visit must not be assumed to count as a new repeat. This illustrates a boundary in the reference, not a claimed model failure.

## 3. Review corrections and rejected interpretations

These are corrections made during the current source-text review. They do not claim that the engine database was edited or that the original operator logged these corrections at the time of analysis.

| AI output | Evidence checked | Review decision and reason |
|---|---|---|
| Theme **Lack of Understanding** describes customers as unclear about the issue. | [App Store item 14889851319](https://apps.apple.com/in/app/id1032480595) says the subject does not understand the issue and keeps giving the same response. | **Reject that interpretation.** The source does not establish that the customer failed to understand their own need; it appears to criticize the response. |
| The classification export lists **Native** as an alternative provider for item `2f4424eb-c076-4e5e-98ab-8300e203b43b`. | [Original Play Store review](https://play.google.com/store/apps/details?id=com.urbanclap.urbanclap&reviewId=2f4424eb-c076-4e5e-98ab-8300e203b43b) discusses a Native water purifier and its repair. | **Reject the alternative-provider label.** Native is the product named in the review; an alternative home-service provider is not established. |
| **Service Selection Issues** is treated as evidence of customers being unable to identify a service for a household problem. | [App Store item 14787997500](https://apps.apple.com/in/app/id1032480595) reports difficulty selecting services in the app and time wasted. | **Narrow the interpretation.** Retain app-selection friction as a single observation; the text does not specify an inability to identify the right service or a 90-day retention effect. |

## 4. Theme review and opportunity selection

The exported theme file contains **38 themes**, all marked `pending`; 32 have only one supporting entry. Parent and child themes overlap. This review makes evidence-use decisions in this document only; it does not change theme status in the engine. The opportunity export contains a header and **zero opportunity rows**, so no engine-ranked winner exists.

| Theme or direction | Evidence reviewed | Decision |
|---|---|---|
| **Positive Experiences / dependability** | A [Play Store cleaning review](https://play.google.com/store/apps/details?id=com.urbanclap.urbanclap&reviewId=164bb6cc-460c-491f-915b-337a0b84f19c) reports good cleaning but different responses from two professionals. B and C report supervision and inconsistent cleaning quality; D uses local professionals for some needs. F uses UC in Bengaluru but would use known technicians in his hometown. | **Select for household follow-up** on dependable service, supervision and alternatives. B and C report qualifying repeats within 90 days; D reports none, and F reports one rebooking with completion unconfirmed. These accounts do not establish that supervision or alternatives caused the reported outcomes, or that a feature would change them. |
| **Service Selection Issues / multi-service coordination** | [App Store item 14787997500](https://apps.apple.com/in/app/id1032480595) reports app-selection difficulty. A reports missed office-maintenance requirements; D says booking multiple electrical and plumbing issues is difficult and chooses local providers. | **Keep for further research.** A and D report friction in different settings; the public review describes general app friction. AI suitability and impact on repeat completion remain unverified. |
| **Range of Services** | [App Store item 14832095820](https://apps.apple.com/in/app/id1032480595) praises the range; A values multiple services for office maintenance. | **Retain as contextual benefit**, not proof of a 90-day driver. The theme has one supporting entry. |
| **Service Cancellation / delivery** | [App Store item 14797288938](https://apps.apple.com/in/app/id1032480595) reports several late cancellations. | **Retain as a separate reliability signal.** It does not by itself confirm the interviewees' supervision concern or prove non-return. |
| **Lack of Understanding / Native alternative** | Original source text checked in Section 3. | **Reject the unsupported interpretations** described above; do not use them as evidence of service-matching confusion or alternative-provider switching. |

The working research segment is household customers who used UC for deep cleaning and later have a genuine household need. Its selection reflects the available interviews, not a measured ranking. A possible customer-side root cause is uncertainty about dependable work and supervision effort when an accessible alternative exists. This remains a hypothesis: the interview follow-ups report individual 90-day outcomes, but exact anchor and repeat dates were not provided, and neither the interviews nor the public comments establish causality. Participant A's multi-service account should not be treated as household validation merely because it resembles the prototype.

### Interview booking-history follow-up

These are reported interview follow-up details, not classifications derived from the public-feedback engine or independently verified booking records. The six-month column refers to a completed UC booking; the 90-day column refers to a reported qualifying later completion.

| Participant | Completed booking in last six months | Total UC bookings | Reported qualifying repeat within 90 days | Scope and remaining checks |
|---|---|---:|---|---|
| A | Yes | More than 20 | Yes | Examples concern office maintenance; household-segment fit is uncertain. Exact dates and categories of the reported pair were not provided. |
| B | Yes | 4 | Yes | Reports recurring household deep cleaning. Exact dates and categories of the reported pair were not provided. |
| C | Yes | 6 | Yes | Reports recurring household deep cleaning. Exact dates and categories of the reported pair were not provided. |
| D | Yes | 2 | No | Uses UC for household deep cleaning. Confirm the anchor date and that the full 90-day window elapsed, considering later bookings in any category. |
| E | No | 9 | No | Does not meet the brief's six-month recency requirement. The anchor date and complete 90-day observation window were not provided. |
| F | Used UC within six months; completion not confirmed | 5 | One rebooking reported | Uses UC in Bengaluru for cleaning, electrical and plumbing needs; would use known local technicians in his hometown. Confirm completion dates, categories and qualifying exclusions. |

The reported follow-ups include both return and non-return, but they do not independently establish the qualifying anchor, dates or exclusions. B, C and D match the household-cleaning segment. F is a potentially relevant household-service user, but whether F previously used UC for deep cleaning and completed a recent booking must be confirmed. A's office-based experience is contextual, and E is ineligible under the six-month requirement. Confirm the outstanding details and recruit additional eligible in-segment respondents as necessary to meet the brief's five-to-six interview requirement.

## 5. Limitations and interpretation

- Public feedback is self-selected and often complaint-heavy; YouTube comments may be from viewers rather than UC customers. Silent non-returners are largely absent. Sampling methods, category and respondent role can differ across sources.
- The 31-entry relevant-feedback export reports **31/31 unknown** for both repeat status and repeat within 90 days, and **30/31 unknown** for subsequent need. Unknown is missing evidence, not a negative outcome. The engine cannot calculate UC's cohort metric from these public posts.
- The English-only and uncertain-scope holds can systematically omit relevant voices. Deduplication, AI role and semantic checks can also make mistakes. The relevant and theme denominators are small and use different filters.
- Interviews provide useful context but are six summarized accounts, not a representative sample. Booking totals and reported repeat behavior are recorded for all six. F reports using UC within six months and rebooking once within 90 days, but completion and exclusions are unconfirmed. Exact anchor and repeat dates, qualifying exclusions and the full observation window for non-returners need clarification. A's multi-service example concerns office maintenance, and E does not satisfy the six-month recency requirement.
- The brief's outcome requires a later **completed** qualifying booking within 90 days. InstaHelp is excluded as an anchor, but a later booking may be in any category; redos, warranty claims and refunded bookings do not count. A recommendation, intended return, booking confirmation or simulated completion is not evidence of a real qualifying event.
- The labels reflect one person's judgment; an independent second review and formal rubric are not documented. Free-text adjudications have not been supplied for the selected run. Review and reevaluate labels where appropriate; do not describe model checks as an independent human review.

## 6. Golden set reference records

The records below reproduce the project's supplied reference labels. Source links are included for traceability; the App Store links lead to the app page, and individual item IDs identify the exported review. `Unknown` means the reference does not establish the fact. **All 20 reference labels for repeat within 90 days are unknown.** These labels are references for the development evaluation, not confirmed ground truth or proof of eligible customers. The two held-out items are explicitly identified.

### 1. playstore · 2778010d-499d-4c79-b6de-4f1c0811d4e8

[Source record](https://play.google.com/store/apps/details?id=com.urbanclap.urbanclap&reviewId=2778010d-499d-4c79-b6de-4f1c0811d4e8)

**Customer status:** customer · **Category:** AC servicing · **Sentiment:** positive · **Experience:** satisfactory · **Journey stage:** service; post-service; repeat need · **Need type:** unknown · **Subsequent need:** yes · **Repeat status:** returned · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** unknown · **Driver:** thorough service; technician professionalism · **Opportunity label:** service quality and trust.

**Reference evidence excerpt:** Repeat service from [professional], and once again, I'm very satisfied with his work!

**Reference annotation note:** Explicit repeat service and satisfaction; provider booking channel and interval not independently verified. Filter cleaning advice is not evidence of another booking.

### 2. playstore · 4fe2268a-d514-48cd-88a3-2743add97365

[Source record](https://play.google.com/store/apps/details?id=com.urbanclap.urbanclap&reviewId=4fe2268a-d514-48cd-88a3-2743add97365)

**Customer status:** customer · **Category:** unknown · **Sentiment:** positive · **Experience:** satisfactory · **Journey stage:** service; post-service · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** unknown · **Driver:** positive experience; intention to reuse professional · **Opportunity label:** professional trust and reuse intention.

**Reference evidence excerpt:** Definitely I will call her again ☺️

**Reference annotation note:** Personal evaluation implies a service interaction; future intention is not a completed repeat booking. Category and channel of future call are unknown.

### 3. playstore · 4b2a88d4-46cf-423b-b464-b3574cd9cf74

[Source record](https://play.google.com/store/apps/details?id=com.urbanclap.urbanclap&reviewId=4b2a88d4-46cf-423b-b464-b3574cd9cf74)

**Customer status:** customer · **Category:** unknown · **Sentiment:** mixed · **Experience:** mixed · **Journey stage:** booking; service; repeat need · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** repeated cancellations; last-minute notification · **Driver:** unknown · **Opportunity label:** booking reliability.

**Reference evidence excerpt:** The first session was successful but second session was unfortunately cancelled

**Reference annotation note:** First session succeeded; second session repeatedly cancelled. Both sessions may have been arranged upfront, so a new post-anchor need is not established. No qualifying repeat completion reported; overall tone negative despite first successful session.

### 4. playstore · 33168c78-63f7-4b65-a6de-70648fbed2fc

[Source record](https://play.google.com/store/apps/details?id=com.urbanclap.urbanclap&reviewId=33168c78-63f7-4b65-a6de-70648fbed2fc)

**Customer status:** customer · **Category:** pest control · **Sentiment:** negative · **Experience:** unsatisfactory · **Journey stage:** post-service · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** recurring infestation; inadequate remediation · **Driver:** unknown · **Opportunity label:** service durability and issue resolution.

**Reference evidence excerpt:** Pest control was done by UC and in a month again cockroaches appeared.

**Reference annotation note:** Complaint and remediation concern the original unresolved issue. Not a new qualifying service need or repeat booking. Barrier is an expressed dissatisfaction, not proof of actual churn.

### 5. appstore · 14815231009

[Source record](https://apps.apple.com/in/app/id1032480595)

**Customer status:** customer · **Category:** AC servicing · **Sentiment:** positive · **Experience:** satisfactory · **Journey stage:** service; repeat need · **Need type:** recurring · **Subsequent need:** yes · **Repeat status:** returned · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** unknown · **Driver:** skilled technicians; superior service quality · **Opportunity label:** service quality and trust.

**Reference evidence excerpt:** I have been using urban company for AC services since last 5 year

**Reference annotation note:** Long-term repeated use implied by year-after-year services; no exact interval. AC company technicians are compared unfavourably, but personal use of that alternative is not established.

### 6. appstore · 14728746706

[Source record](https://apps.apple.com/in/app/id1032480595)

**Customer status:** customer · **Category:** salon; home cleaning; carpentry; plumbing; AC servicing · **Sentiment:** mixed · **Experience:** mixed · **Journey stage:** service; repeat need · **Need type:** unknown · **Subsequent need:** yes · **Repeat status:** returned · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** unknown · **Driver:** convenience; multiple services in one app; reliable professionals · **Opportunity label:** cross-category convenience.

**Reference evidence excerpt:** I’ve been using Urban Company for quite some time now for a variety of services

**Reference annotation note:** Multiple services explicitly used; order and intervals unknown. Negative AC incident did not establish churn; not a claim of specific 90-day return.

### 7. appstore · 14882146859

[Source record](https://apps.apple.com/in/app/id1032480595)

**Customer status:** unknown · **Category:** salon; unspecified household services · **Sentiment:** positive · **Experience:** unknown · **Journey stage:** discovery; provider choice · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** unknown · **Driver:** convenience when local vendors are unknown · **Opportunity label:** provider discovery and availability.

**Reference evidence excerpt:** It’s a go to app if you don’t know local vendors and also for salon services.

**Reference annotation note:** Recommends UC conditionally; no explicit personal completed booking, so customer status, experience and repeat behaviour unknown.

### 8. appstore · 14752637346

[Source record](https://apps.apple.com/in/app/id1032480595)

**Customer status:** customer · **Category:** bathroom cleaning · **Sentiment:** mixed · **Experience:** unknown · **Journey stage:** booking; repeat need · **Need type:** unknown · **Subsequent need:** yes · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** single-bathroom option unavailable; inaccessible human support · **Driver:** preference for UC · **Opportunity label:** service package fit and support.

**Reference evidence excerpt:** You’ll have removed Single Bathroom cleaning option from the app which is leaving me helpless and unable to get this service that I always raved about.

**Reference annotation note:** Prior use implied by loyal-customer account and praise of this service; new need expressed but no subsequent completed booking reported. Complaint is about availability, not quality of completed work.

### 9. consumercomplaints · 3290776

[Source record](https://www.consumercomplaints.in/urban-company-tv-repair-and-after-sales-service-c3290776)

**Customer status:** customer · **Category:** TV repair · **Sentiment:** negative · **Experience:** unsatisfactory · **Journey stage:** post-service · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** recurrent fault; warranty expiry; delayed support · **Driver:** unknown · **Opportunity label:** repair durability and warranty resolution.

**Reference evidence excerpt:** On 11th june 2022, he replaced the speakers again.

**Reference annotation note:** Second replacement concerns the original fault, so exclude as redo/warranty-related work. No distinct later booking or full 90-day history.

### 10. consumercomplaints · 3154208 — held out: uncertain service scope

[Source record](https://www.consumercomplaints.in/urban-company-urban-company-my-account-blocked-c3154208)

**Customer status:** customer · **Category:** salon; unspecified services · **Sentiment:** negative · **Experience:** mixed · **Journey stage:** booking; service; post-service; repeat need · **Need type:** unknown · **Subsequent need:** yes · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** account blocked; difficulty choosing professional; support inaccessible · **Driver:** unknown · **Opportunity label:** account access and booking friction.

**Reference evidence excerpt:** I was told that my account has been blocked since 6th feb.

**Reference annotation note:** Prior services were reportedly good; later salon incident negative. Attempts after 6 February blocked as of 26 March (under 90 days). Historical completed repeat bookings are not clearly dated or individually described; do not assert no qualifying return over 90 days.

### 11. consumercomplaints · 2622418

[Source record](https://www.consumercomplaints.in/urban-company-charging-high-price-from-customers-c2622418)

**Customer status:** customer · **Category:** AC servicing; AC repair · **Sentiment:** negative · **Experience:** unsatisfactory · **Journey stage:** service; post-service; provider choice · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** perceived high price; low perceived warranty value · **Driver:** unknown · **Opportunity label:** price-value perception.

**Reference evidence excerpt:** it’s way too expensive from any other service provider

**Reference annotation note:** Neighbour used Hitachi; reviewer recommends brands but does not report personally switching. Price comparisons are customer claims, not verified prices. Pricing changes are outside solution scope.

### 12. consumercomplaints · 3522735

[Source record](https://www.consumercomplaints.in/urban-company-money-deducted-from-account-but-no-booking-done-c3522735)

**Customer status:** unknown · **Category:** cleaning · **Sentiment:** negative · **Experience:** unknown · **Journey stage:** booking · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** payment deducted without booking; unresolved support · **Driver:** unknown · **Opportunity label:** payment and booking recovery.

**Reference evidence excerpt:** I had paid on 17th December 2024 for cleaning services, but there was no booking done on urban clap.

**Reference annotation note:** Explicit attempted purchase but no completed service reported, so customer status under completed-booking definition unknown. No anchor booking established.

### 13. youtube · UgzBhcwxS9Ve40u3Yul4AaABAg

[Source record](https://www.youtube.com/watch?v=ILvQ00jZizA&lc=UgzBhcwxS9Ve40u3Yul4AaABAg)

**Customer status:** customer · **Category:** bathroom cleaning · **Sentiment:** negative · **Experience:** unsatisfactory · **Journey stage:** service; post-service; repeat need · **Need type:** unknown · **Subsequent need:** yes · **Repeat status:** returned · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** damage to taps; repeated poor service · **Driver:** unknown · **Opportunity label:** service quality and loss of trust.

**Reference evidence excerpt:** I had called them 2 times they turned my new bathroom into old all my taps had become black.

**Reference annotation note:** Two service visits explicitly described; customer says they subsequently stopped calling UC. Whether visits were distinct paid bookings or redos and whether within 90 days are unknown; returned denotes reported repeated service, not a qualifying metric event.

### 14. youtube · UgycPbRQvAmDCVyRVvh4AaABAg

[Source record](https://www.youtube.com/watch?v=sbn7gpidVkM&lc=UgycPbRQvAmDCVyRVvh4AaABAg)

**Customer status:** unknown · **Category:** home cleaning · **Sentiment:** neutral · **Experience:** unknown · **Journey stage:** provider choice · **Need type:** recurring · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** DIY cleaning · **Barrier:** unknown · **Driver:** unknown · **Opportunity label:** self-service substitution.

**Reference evidence excerpt:** Some areas my home always clean as i do it myself

**Reference annotation note:** Personal DIY behaviour is explicit; UC customer history and any decision to replace UC are not stated. Ongoing cleaning is indicated, not a later UC-related need.

### 15. youtube · UgzlevNAbAO2bcfNMKp4AaABAg

[Source record](https://www.youtube.com/watch?v=JKaMjgIEKo0&lc=UgzlevNAbAO2bcfNMKp4AaABAg)

**Customer status:** customer · **Category:** unknown · **Sentiment:** positive · **Experience:** satisfactory · **Journey stage:** service; repeat need · **Need type:** unknown · **Subsequent need:** yes · **Repeat status:** returned · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** unknown · **Driver:** excellent service · **Opportunity label:** service quality and trust.

**Reference evidence excerpt:** I always use urban company. In Kolkata, their service is excellent.

**Reference annotation note:** Habitual use explicitly stated; category cannot be inferred from video topic. No dates or exact completed bookings.

### 16. youtube · UgyTuzrgIJhMs1t3qr14AaABAg

[Source record](https://www.youtube.com/watch?v=CUby6eAdXGE&lc=UgyTuzrgIJhMs1t3qr14AaABAg)

**Customer status:** non-customer · **Category:** unknown · **Sentiment:** neutral · **Experience:** unknown · **Journey stage:** not applicable · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** unknown · **Driver:** unknown · **Opportunity label:** not applicable.

**Reference evidence excerpt:** already uc pertner members from 2019

**Reference annotation note:** Speaker identifies as UC partner, not speaking as customer; non-customer is a role label for this comment, not a claim that they never booked UC. Exclude from consumer insight counts.

### 17. reddit · itzkabk — held out: mixed language

[Source record](https://www.reddit.com/r/india/comments/yekdqy/_/itzkabk/)

**Customer status:** unknown · **Category:** bathroom cleaning; sofa cleaning; fan cleaning; salon; massage; washing machine repair; TV repair; carpentry; plumbing · **Sentiment:** mixed · **Experience:** mixed · **Journey stage:** service; provider choice · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** perceived high plumbing price · **Driver:** unknown · **Opportunity label:** category-dependent service quality.

**Reference evidence excerpt:** Plumbing - Good but expensive

**Reference annotation note:** Lists ratings of several services but does not explicitly state personal bookings or repeat history. Experience label describes reported evaluations, not verified firsthand use.

### 18. reddit · itzxj6m

[Source record](https://www.reddit.com/r/india/comments/yekdqy/_/itzxj6m/)

**Customer status:** unknown · **Category:** refrigerator repair; AC repair; washing machine repair · **Sentiment:** positive · **Experience:** unknown · **Journey stage:** discovery; provider choice · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** local repair technician · **Barrier:** unknown · **Driver:** unknown · **Opportunity label:** local provider preference and affordability.

**Reference evidence excerpt:** I always call the local fridge/ac/washing machine repair man. He gives the lowest quote.

**Reference annotation note:** Positive toward local provider, not necessarily UC. Advertising prompted interest in trying UC; no UC booking completion stated. Low quote is an explicit reason for local preference, not proven UC repeat barrier.

### 19. reddit · itym4h4

[Source record](https://www.reddit.com/r/india/comments/yekdqy/_/itym4h4/)

**Customer status:** unknown · **Category:** unknown · **Sentiment:** negative · **Experience:** unknown · **Journey stage:** provider choice · **Need type:** unknown · **Subsequent need:** unknown · **Repeat status:** unknown · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** unknown · **Driver:** unknown · **Opportunity label:** local referrals and perceived value.

**Reference evidence excerpt:** Or just ask a few neighbors whom they call, to get their stuff in order. Word of mouth >>> apps in India

**Reference annotation note:** Advice favouring local professionals and referrals over apps; actual personal provider usage or UC booking not stated. Negative stance toward apps, not an explicit service experience.

### 20. reddit · o9ub1ka

[Source record](https://www.reddit.com/r/india/comments/yekdqy/_/o9ub1ka/)

**Customer status:** customer · **Category:** appliance repair · **Sentiment:** negative · **Experience:** unsatisfactory · **Journey stage:** service; post-service; repeat need · **Need type:** unknown · **Subsequent need:** yes · **Repeat status:** returned · **90-day repeat:** unknown.

**Alternative:** unknown · **Barrier:** concern over spare-part authenticity; lack of invoices · **Driver:** unknown · **Opportunity label:** repair transparency and trust.

**Reference evidence excerpt:** I have been using urban company (UC) service from nearly 4 years

**Reference annotation note:** Long-term repeated use is implied. Recommends authorized service centres but does not explicitly say they switched. Part authenticity allegations are customer-reported; no 90-day interval.
