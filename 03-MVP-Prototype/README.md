# My Home — Urban Company repeat-booking MVP (unofficial concept)

A mobile-first web prototype built for a NextLeap Product Management graduation project.
**It is not built, endorsed or operated by Urban Company.** Every customer, professional, price, rating and slot is simulated demo data.

> **Book someone you already trust for familiar needs. Describe your problem to discover services for unfamiliar needs.**

---

## 1. Product overview

My Home adds two capabilities to a familiar home-services app:

| Capability | What it does |
|---|---|
| **Smart Rebooking — Trusted Professionals** | Builds on existing rebooking. It surfaces professionals the customer has booked or saved, with their real next slot and their previous service notes prefilled. When the preferred professional is unavailable, the app says so honestly and never swaps them silently. |
| **AI Home Assistant — problem-based discovery** | The customer describes one or several household problems in plain words. The assistant maps them to catalogue services, asks a clarifying question when a problem is vague, flags requests it can't serve, and shows safety guidance for hazards. Nothing is booked automatically. |

## 2. Business objective

**Metric:** the share of eligible customers who complete another *qualifying* booking within **90 days** of their anchor booking.

- **Anchor:** a completed standard booking. InstaHelp bookings never count as anchors.
- **Qualifying repeat:** a new standard booking whose service is completed. Cancelled, redo, warranty and refunded bookings never qualify.
- **Confirmation is not completion.** A booking counts only after the service is completed. In the demo, use the labelled *Simulate service completion* action.

## 3. Target segment

Customers who had a satisfactory previous service and later have another genuine household service need.

## 4. Problem hypotheses (not validated)

- **H1:** Customers may prefer familiar professionals and find it hard to rebook them.
- **H2:** Customers may not know which service category or package matches their problem.
- **H3:** Customers may not associate the platform with all their household needs.
- **H4:** Customers re-explain the same expectations every visit and feel they must supervise the professional, because what a package covers is unclear.
- **H5:** Booking several jobs takes many separate flows, and missing requirements are only discovered when the professional arrives.

Earlier phases of this repository (`01-Gathering`, `02-Discovery-engine`) reviewed public customer reviews to form these hypotheses. Those are indicative signals, not validated findings. No interviews, surveys or retention results are claimed.

## 5. MVP features and screens

**Home** has these parts:
- A header with the wordmark, address, notifications and profile.
- The assistant input.
- A horizontal rail of trusted professionals.
- A Book again list.
- A grid of eight categories.
- Bottom navigation.

| # | Screen | Route |
|---|---|---|
| 1 | Homepage | `#/` |
| 2 | Trusted Professionals (filter by category and by previously booked or saved) | `#/professionals` |
| 3 | Professional Profile (stats, services, history, 7-day availability, book again) | `#/professionals/:id` |
| 4 | Service Details (and category list) | `#/services/:id`, `#/category/:id` |
| 5 | AI Home Assistant input (new, edit description, add requirement) | `#/assistant` |
| 6 | AI Clarification | `#/assistant/clarify` |
| 7 | AI Service Planner results (requirements list, quantities, included/not included, change, remove/restore, add from catalogue, unsupported, safety) | `#/assistant/results` |
| 8 | Professional Selection (previous vs another available professional) | `#/book/:item/professional` |
| 9 | Date & Time Selection (unavailable handling, notify me, prefilled notes) | `#/book/:item/slot` |
| 10 | Multi-Service Booking Summary (simulated checkout, quantities, checklist per service, requirements not booked) | `#/checkout` |
| 10a | Service Checklist (included/not included, mark important tasks, preferences, instructions, out-of-scope suggestions) | `#/book/:item/checklist` |
| 11 | Booking Confirmation | `#/confirmation` |
| 12 | Booking History (Upcoming, Completed, Cancelled) | `#/bookings` |
| 13 | Booking Details (reschedule, cancel, simulate completion, book again, save) | `#/bookings/:id` |
| 14 | Saved Professionals | `#/saved` |
| 15 | Customer Profile (address, notifications, about, reset) | `#/profile` |
| + | About the product, Product metrics, Notifications | `#/about`, `#/metrics`, `#/notifications` |

**Demo customer:** Ananya Sharma, Whitefield, Bengaluru. Her completed history is AC service, bathroom deep cleaning, salon at home and kitchen cleaning. Seed dates are computed relative to today, so the demo never goes stale.

**Unavailable flow:** Ramesh Kumar, the AC professional, is seeded "on leave" for nine days. Use him to see this flow:
- His next available date is shown.
- You can book that date, choose another professional, or ask to be notified.
- Unavailable dates are struck through and can't be selected.

### Personalized service checklist

- Every service lists what it **includes** and what it **does not include** (service page, planner cards, checklist, booking details). Each exclusion names the catalogue service that does cover it.
- From the booking summary, **Add tasks, preferences & instructions** opens the checklist. The customer stars the included tasks that matter most, picks category preferences (for cleaning: mild products, pet-safe, floors left dry…), and writes instructions.
- Instructions are run through the catalogue matcher. A request outside the service (e.g. "also fix the leaking tap" on a bathroom clean) shows *"isn't part of Bathroom Deep Cleaning — it needs Tap & Leak Repair"* with **Add** or **Keep as a note**. Nothing is added silently; the summary keeps warning until it is resolved.
- On confirm, the checklist is stored on the booking and saved as the default for that service (opt-out per booking). The next booking of that service, from any entry point including **Book again**, is prefilled and marked *From last time*, with **Start fresh**.
- The confirmed checklist is shown on the confirmation screen and in booking details.

### AI service planner

- One text box for several jobs, with quantities: *"Service 2 ACs before summer, deep clean both bathrooms and paint the bedroom"*.
- Each requirement is extracted and mapped to a catalogue service with a quantity. Quantities apply only to per-unit services (per AC, per tap); inspection visits and packages stay at one, and durations or home sizes ("3 days", "2 BHK") are never read as quantities. LLM quantities are clamped on the server and again in the browser.
- **Your requirements** lists every requirement and where it went: planned, not selected, removed (with **Restore**), skipped question, or not available. Nothing disappears silently.
- Cards show quantity steppers, prices (catalogue price × quantity), and included / not included. Customers can change, remove, restore and **add any catalogue service**.
- Continue goes to the existing summary: a professional (previous professionals first) and an independent date/time per service, the checklist per service, a consolidated price list and total, and a **Not in this booking** list.
- Services, prices and availability always come from the catalogue and the booking engine, never from the model.

## 6. Architecture

```
03-MVP-Prototype/
├─ server/index.js          Node http server: serves dist/, POST /api/recommend (LLM proxy), GET /api/health
├─ src/
│  ├─ types.ts              Domain types
│  ├─ data/
│  │  ├─ catalogue.json     27 services, 8 categories (shared by client and server)
│  │  ├─ catalogue.ts       Typed accessors + ID validation
│  │  └─ seed.ts            Demo customer, 13 professionals, booking history
│  ├─ lib/                  Pure business logic (no React)
│  │  ├─ matcher.ts         Deterministic catalogue matcher, clarifications, safety detection
│  │  ├─ assistant.ts       Calls /api/recommend, validates LLM output, falls back to the matcher
│  │  ├─ availability.ts    Simulated slots, eligibility, slot and cart validation
│  │  ├─ bookings.ts        Confirm, cancel, reschedule, simulated completion, 90-day window
│  │  ├─ analytics.ts       Event tracking (localStorage)
│  │  ├─ metrics.ts         Metric formulas computed from the event log
│  │  ├─ storage.ts         State persistence
│  │  └─ date.ts            Formatting helpers
│  ├─ state/                React context store + flow hooks
│  ├─ components/           UI kit (ui.tsx) and booking components (booking.tsx)
│  └─ pages/                One file per screen
└─ tests/                   Vitest unit + integration tests
```

- **Stack:** React 19, TypeScript (strict), Vite, Tailwind CSS v4, React Router (HashRouter), Lucide icons, Vitest.
- **No shadcn/ui:** a small in-house UI kit covers what's needed without extra dependencies.
- **Persistence:** app state and analytics events live in `localStorage`, so bookings survive a refresh.
- **HashRouter:** deep links and refreshes work on any static host without rewrite rules.
- **Simulated availability:** slots come from a hash of the professional ID, date and time. They stay stable across refreshes and are testable. Existing bookings and other items in the cart are excluded.

## 7. Setup

Requires Node 20+.

```bash
cd 03-MVP-Prototype
npm install
npm run dev          # http://localhost:5173 — works fully without the server (catalogue fallback)
npm run server       # optional, in a second terminal: AI proxy on :8787 (Vite proxies /api to it)
```

Quality checks:

```bash
npm run lint
npm run typecheck
npm test
npm run build && npm start   # production: one Node process serves the app and the API on $PORT (default 8787)
```

## 8. Environment variables

Copy `.env.example` to `.env`. Every variable is optional. Without a key the app uses the built-in matcher.

| Variable | Default | Purpose |
|---|---|---|
| `LLM_API_KEY` | *(empty)* | API key for any OpenAI-compatible chat completions endpoint. Server-side only, never sent to the browser. |
| `LLM_BASE_URL` | `https://generativelanguage.googleapis.com/v1beta/openai` | Gemini's OpenAI-compatible endpoint. For OpenRouter use `https://openrouter.ai/api/v1`; for OpenAI use `https://api.openai.com/v1`. |
| `LLM_MODEL` | `gemini-2.5-flash-lite` | Model ID for the chosen provider. |
| `LLM_TIMEOUT_MS` | `12000` | Upstream timeout. |
| `PORT` | `8787` | Server port. |

The server reads `.env` itself. Don't `source` it into your shell.

## 9. AI integration and fallback

The request flow:

1. **Safety check first, always local.** A gas smell or leak shows emergency steps (including the 1906 LPG helpline) and is never offered as an ordinary booking. Sparks, smoke or shock show steps for staying safe and route the issue to an *Electrical Inspection*. Flooding or a burst pipe shows water-safety steps.
2. **LLM call.** The browser POSTs the text to `/api/recommend`. The server builds a prompt from the catalogue (IDs, names, problems) and asks for JSON only. The response holds `recommendations`, `clarifications` and `unsupported`. The prompt forbids inventing services, prices or availability, forbids diagnosis, and forbids upselling.
3. **Validation, twice.** The server drops unknown service IDs. The client validates the payload again: unknown IDs become "couldn't match", strings are length-capped, and duplicate services are merged. Prices and durations always come from the catalogue, never from the model.
4. **Fallback.** The client switches to the deterministic matcher in any of these cases:
   - no key configured (HTTP 503);
   - a network error or timeout (15 s);
   - a non-JSON response (static hosting);
   - an empty result.

   The UI labels these results **"Catalogue match (offline mode)"**, with the reason. Live results carry a **"Live AI recommendations"** badge.
5. **The deterministic matcher:**
   - It splits text into clauses on punctuation and on "and", "also" or "plus".
   - It normalises synonyms (a/c, aircon, fridge…) and corrects typos within one or two edits of known keywords.
   - It applies ordered keyword rules that map to catalogue IDs, and merges duplicates.
   - It asks clarifying questions for vague requests, such as "washing machine not working properly", "my AC" with no problem, or "haircut" with no recipient.
   - It reports known out-of-catalogue requests (painting, laptops, Wi-Fi…) and any unmatched clause as unsupported.
6. **Nothing is booked automatically.** The customer picks the services, a professional and a slot for each, then confirms.

> The live LLM path is covered by stubbed tests only. It has not been run against a real API key in this repository.

## 10. Deployment

The app needs no credentials, so the simplest deployment is static:

- **Static (Netlify, Vercel, GitHub Pages, Cloudflare Pages):**
  - Build command: `npm run build`
  - Publish directory: `dist`
  - Root directory: `03-MVP-Prototype`

  `/api/recommend` won't exist, so the app runs in labelled catalogue-match mode. HashRouter means no rewrite rules are needed.
- **With live AI (Render, Railway, Fly.io or any Node host):**
  - Root: `03-MVP-Prototype`
  - Build: `npm ci && npm run build`
  - Start: `npm start`
  - Set `LLM_API_KEY` (and optionally `LLM_BASE_URL` and `LLM_MODEL`) as secret environment variables.

  The server binds `$PORT` and has a 20-requests-per-minute in-memory rate limit per IP.

## 11. Product metrics and events

All metrics are computed on `#/metrics` from the local event log, from real interactions in this browser. Each one shows its formula and its numerator/denominator. A metric shows "—" when its denominator is zero.

| Metric | Formula |
|---|---|
| Preferred-professional rebooking conversion | rebooking flows confirmed with a previously booked professional ÷ rebooking flows started |
| Time to complete rebooking | median(`rebooking_completed` − `rebooking_started`) per flow |
| AI recommendation acceptance rate | distinct services kept at Continue ÷ distinct services shown (initial results + clarification answers + swaps), summed per assistant flow |
| AI discovery-to-booking conversion | assistant flows with ≥1 `booking_confirmed` ÷ flows with `household_issues_submitted` |
| Cross-category booking conversion | assistant flows with a booking in a category never booked before ÷ assistant flows submitted |
| Unavailable preferred-professional rate | rebooking flows with `preferred_professional_unavailable` ÷ rebooking flows started |
| Booking cancellation rate | `booking_cancelled` ÷ `booking_confirmed` |
| Service checklist adoption | confirmed bookings with marked tasks, preferences or instructions ÷ confirmed bookings |
| Planner requirement coverage | requirements matched to a service ÷ requirements identified (matched + clarifications + unsupported), per planner run |

A professional is "unavailable" when they have no open slot in the next 7 days.

Every event records:
- `id`, `name`, `ts` (ISO timestamp)
- `customerId` (anonymous `demo_cust_7f3a`)
- `sessionId` (per tab)
- `flowId` and `bookingId` where relevant
- `props` with feature metadata such as source, serviceId, categoryId, newCategory, withPreviousPro and mode.

| Event | Fired when |
|---|---|
| `home_viewed` | Home mounts |
| `trusted_professional_viewed` | a professional profile opens |
| `professional_saved` | the heart is toggled (`props.saved` true or false) |
| `previous_professional_selected` | a rebooking starts with a past professional, or one is picked in selection |
| `alternative_professional_selected` | a professional not booked before is picked |
| `preferred_professional_unavailable` | the preferred professional has no slot within 7 days on the slot screen |
| `availability_notification_requested` | Notify me is tapped |
| `rebooking_started` | Book again or Rebook is tapped (anywhere) |
| `slot_selected` | a time slot is chosen |
| `rebooking_completed` | a rebooking-flow booking is confirmed (includes `durationMs`) |
| `ai_assistant_opened` | the Home input is focused or the assistant page opens |
| `household_issues_submitted` | a description is submitted (new, edit or add) |
| `clarification_requested` / `clarification_answered` | a clarifying question is shown or answered |
| `services_recommended` | results arrive (`count`, `mode`, `unsupported`, `safety`) |
| `recommendation_accepted` | per kept service, on Continue |
| `recommendation_removed` | Remove is tapped |
| `recommendation_edited` | the service is changed or the description is edited |
| `multi_service_booking_started` | Continue on recommendations |
| `booking_confirmed` | per booking record created |
| `service_completed_simulated` | the demo-only completion action is used |
| `booking_cancelled` | a booking is cancelled (with a reason) |
| `checklist_opened` | the service checklist opens (`prefilled`, `source`) |
| `checklist_prefilled` | a new cart item is prefilled from saved preferences |
| `checklist_saved` | the checklist is saved (counts, `wasPrefilled`, `edited`, `remember`) |
| `out_of_scope_suggested` | instructions ask for work another service covers |
| `out_of_scope_service_added` | the suggested service is added (`via`: instructions, exclusion, checkout) |
| `clarification_skipped` | a clarifying question is skipped (the requirement stays listed) |
| `recommendation_added` | a service is added from the catalogue or an exclusion, or a removed one is restored |
| `recommendation_quantity_changed` | a quantity stepper is used (`where`: plan or checkout) |

`services_recommended` also carries `requirements`, `matchedRequirements` and `units`; `booking_confirmed` carries `quantity`, `hasChecklist` and `checklistPrefilled`.

The metrics page also shows a **90-day window** for the demo customer: the anchor, completed qualifying repeats, and pending (confirmed but not completed) bookings. This is n = 1 and illustrative only. Real 90-day impact needs longitudinal transaction data and a controlled experiment.

## 12. Demo walkthrough (about 5 minutes)

1. **Journey A — rebook a trusted professional.**
   1. On Home, tap **Book again** on Sunita Devi.
   2. Pick a date and a time. The notes are prefilled from her last visit.
   3. Tap **Continue**, review the address and price, then **Confirm booking**.
   4. On the Confirmation screen, tap **View my bookings**.
   5. Refresh the page: the booking is still there.
2. **Unavailable professional.**
   1. Tap **Book again** on Ramesh Kumar. He is on leave.
   2. Note the next available date and the struck-through days.
   3. Try **Notify me**, then **Choose another professional**.
3. **Journey B — describe several problems.**
   1. Type *"My AC is not cooling properly, the kitchen tap keeps leaking, the bedroom switch is not working and the sofa needs cleaning. Also my washing machine is not working properly"*.
   2. Answer the washing-machine question.
   3. Review the five recommendations: untick one, remove one, or change one.
   4. Tap **Continue**.
   5. Choose a professional and a slot for each service. Ramesh appears under "previous professional" for AC.
   6. Confirm all bookings, then open Booking History.
4. **Service checklist.**
   1. Tap **Book again** on Sunita Devi, pick a slot, **Continue**.
   2. The summary shows 2 bathrooms and her saved checklist, marked *From last time*. Tap it.
   3. Star another task, then type *"Please also fix the leaking tap"*. Tap **Add Tap & Leak Repair**, then **Save checklist**.
   4. Pick a plumber and slot for the new item, confirm, and open the bathroom booking to see the checklist.
5. **AI service planner.**
   1. Type *"Service 2 ACs before summer, deep clean both bathrooms and paint the bedroom"*.
   2. Check **Your requirements**: painting is listed as not available. Quantities read 2 ACs and 2 bathrooms.
   3. Change a quantity, remove and restore a service, open *What's included and not included*, and **Add a service from the catalogue**.
   4. Continue: the summary has a professional and slot per service, the total, and the *Not in this booking* list.
6. **Safety.** Type *"I smell gas near the stove and the hall switch is sparking"*.
7. **Manage bookings.** Open an upcoming booking and try **Reschedule**, **Cancel**, and the demo-only **Simulate service completion**.
8. **Metrics.** Go to Profile → **Product metrics** and check the formulas, denominators and raw events.
9. **Reset.** Profile → **Reset demo data** restores the seed and clears all analytics events.

## 13. Known limitations

- All data is simulated and kept in one browser's `localStorage`. There is no backend database, no authentication and no multi-device sync.
- Availability is a deterministic simulation. Only the demo customer's own bookings block slots.
- Quantity multiplies the per-unit price only; slot length does not grow with quantity in this simulation.
- Out-of-scope detection reuses the keyword matcher on instructions, so unusual phrasing can be missed. Preferences are a fixed list per category.
- The fallback matcher is keyword-based. It handles common phrasing and typos but not every way people describe problems. Hinglish support is minimal without the LLM.
- The live LLM path has not been run against a real key in this repository (stub-tested only).
- Notifications are simulated; nothing is sent.
- Metrics reflect prototype interactions only and say nothing about real retention.
- Images are remote (Unsplash, randomuser.me). If they fail to load, icons or initials appear instead. Portraits are generic placeholders and don't depict the named, fictional professionals. AC services use an icon because no suitable verified photo was found.

## 14. Future enhancements

- Run a real experiment: A/B the trusted-professionals rail and the assistant against the current app, and read 90-day repeat rates from transaction data.
- Add multiple addresses, and share the checklist with the professional's app so they can confirm each task.
- Let professionals opt in to share availability; feed notify-me alerts from real roster changes.
- Add assistant evaluation: a labelled golden set of household descriptions to track precision and recall of service matching across model versions.
- Add voice and regional-language input.
- Sync server-side events to a product-analytics tool.

## 15. Tests

`npm test` runs 62 Vitest tests:

| Area | File |
|---|---|
| Multi-issue matching, typos, duplicates, quantities, unsupported requests, clarifications, safety | `tests/matcher.test.ts` |
| Checklist cleaning, out-of-scope suggestions, saving and prefill defaults, quantity pricing and LLM quantity clamping | `tests/checklist.test.ts` |
| LLM payload validation, the fallback modes, input validation | `tests/assistant.test.ts` |
| Professional eligibility, leave, unavailable or taken slot validation, cart conflicts | `tests/availability.test.ts` |
| Booking creation, persistence, double-submit protection, cancel, reschedule, simulated completion, the 90-day window | `tests/bookings.test.ts` |
| Event tracking fields and every metric formula | `tests/metrics.test.ts` |
| Server: 503 without a key, filtering of invented IDs | `tests/server.test.js` |
| UI integration: Journey A (incl. persistence and unavailable pro), Journey B (incl. recommendation confirmation), checklist with smart rebooking, and the planner (quantities, requirements, add/remove/restore, multi-service confirm) | `tests/journeys.test.tsx` |
