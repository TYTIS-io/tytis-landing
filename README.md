# Tytis landing page

**The live site is `redesign/`. Start with `redesign/README.md`.** The notes below on the hero, demo and dialogs describe the earlier React site in `src/`. The Netlify Forms and Google Sheet steps still apply to the `pilot` form.

Standalone React + Vite marketing website. This repository is separate from the Umbra/Tytis store application; it does not connect to incident stores, cameras, customer data, or the running product.

## Run

Requires Node.js 20.19+ or 22.12+ and npm.

```sh
npm ci
npm run dev
```

Production build: `npm run build`. Preview the output: `npm run preview`.

## Design

- Responsive midnight-blue editorial layout with Tytis's shared constellation logo.
- Transparent device image: concept enclosure, not a shipping-hardware photograph.
- Interactive alert, footage search and case panels: synthetic illustrative content.
- Keyboard-operable tabs, native modal focus containment, FAQs and mobile menu.
- Reduced motion respected; subtle React Bits SpotlightCard lighting in the workflow preview.
- The device bears only the TYTIS wordmark, without the symbol.

The hero leads with footage search and organized evidence, and a frame from the actual-app film. A bar above the nav and the hero button say Tytis is looking for a small number of live pilots and open a waitlist. The preview frame is extracted at 00:35 from the existing film; it retains the public-data replay context. The nav, demo, device, and closing buttons still request a walkthrough and explain that camera compatibility is reviewed.

`src/components/Research.jsx` presents qualitative survey findings without visible statistics, separately from product adoption. Underlying source counts: 38/56 student respondents selected insufficient monitoring as a campus-safety gap (68%, rounded), and 44/56 chose real-time detection and alerts as what would make them feel more secure (79%, rounded). The expandable source note includes audience categories, question wording, and limitations without displaying counts. These findings describe perceptions, not retailer-wide demand or measured product performance. Dates and recruitment details were not supplied; update the methodology note when confirmed. Do not add respondent contact details or sensitive personal accounts to the website.

## Contact / Netlify Forms

The bar and the hero button open an on-site pilot waitlist. The nav, demo, device, and closing buttons open a walkthrough request. Both dialogs use the same required fields: name, email, store; optional message. Submission stays on the page with pending, success and failure states. A waitlist signup is not a booked install, and a walkthrough request is not a booked appointment. No Gmail redirects. A mailto fallback appears only after a submission failure.

The static forms in index.html register both React forms with Netlify at deploy time; fields match the AJAX POST body. `pilot` and `walkthrough` stay separate. A honeypot filters basic spam. Requests are stored in Netlify Forms, not in the Tytis store app.

`scripts/pilot-waitlist.gs` is the bound script for a private Google Sheet. Columns are time, name, email, store, note, and status. Each new pilot row starts as `new`. The script reads Netlify's submission JSON (`data` for the fields, `created_at` for the time) and appends a row only when that submission is the `pilot` form. A repeated submission id is ignored. The script does not send email. Walkthrough requests are not written to this sheet. Leave the spreadsheet private to the founders. Do not share it as anyone with the link. The Apps Script web app is the only public URL, and a POST is rejected unless its `secret` query parameter matches the script property.

The sheet is not receiving signups yet. Finish these clicks first:
1. Create a private Google Sheet named Tytis pilot waitlist. Do not change its sharing. Extensions > Apps Script, replace the default file with `scripts/pilot-waitlist.gs`, and save.
2. Project Settings > Script properties > Add script property. Name: `PILOT_WEBHOOK_SECRET`. Value: a long random string you choose. Do not put that value in the script or in git.
3. Deploy > New deployment > Web app. Execute as: Me. Who has access: Anyone. Authorize when Google asks. Copy the web app URL that ends in `/exec`.
4. In the site's Netlify Forms settings, enable form detection. Redeploy the updated dist folder and confirm the `walkthrough` and `pilot` forms are detected.
5. Forms > Submission notifications > Add notification > Email notification. Select each form and set the recipient to `donovan.butler@tytis.io`. This email is separate from the script.
6. Forms > Submission notifications > Add notification > Outgoing webhook. Select the `pilot` form only. URL: the `/exec` address plus `?secret=` and the same string as `PILOT_WEBHOOK_SECRET`. Do not add this webhook to `walkthrough`.
7. Submit one real test on the hosted site. Confirm the Netlify Forms receipt, the email, and one new sheet row. That test has not been run. If Netlify reports a webhook delivery error, check the sheet before submitting the same request again.

Local Vite has no Netlify form backend; submission there shows a failure rather than claiming to have sent a request. The frontend rejects a 200 response containing the app shell as an unconfirmed submission. Native browser field validation applies, pending submissions disable resubmission, and failed requests retain field values.

Core processing is described as local, not as an absolute guarantee that every feature never transmits data. Candidate matches require human verification. Clothing locates footage rather than establishing identity. Detected bystanders can be missed. Camera compatibility is confirmed during a walkthrough.

Fonts: DM Sans and Manrope loaded from Google Fonts; system sans-serif fallback works offline. For a fully self-contained production deployment, self-host licensed font files and remove the external import.

## Third-party component

`src/components/SpotlightCard.jsx` and `.css` are from React Bits by David Haz:
https://github.com/DavidHDev/react-bits/tree/main/src/content/Components/SpotlightCard

License retained at `licenses/react-bits.txt` (MIT + Commons Clause). Adaptations: explicit React import for Vite's JSX transform and removal of the Next.js-only `use client` directive. The component is used within this website, not sold as a standalone component.

## Validation

Production Vite build passes. Static asset references checked; transparent device WebP verified. Desktop/mobile CSS and reduced-motion rules implemented. Browser preview was denied by the browser permission gate, so visual browser inspection and interactive runtime checks remain unverified. No deployment has been made.


## Founder profiles and product film

Edit `src/content/founders.js` for Donovan Butler and Mikyla Staton's profiles,
local portraits, short bios, and LinkedIn links. Copy is
based on the supplied August 2026 resume (Mikyla), CV (Donovan), and subsequent
user-provided updates. Both profiles omit standalone achievement/stat blocks.
Donovan's bio describes AI research without a duration and includes
the user-supplied BNY data-warehousing experience, enterprise observability,
founding engineering work at Engevity, and cloud security testing and monitoring.
Unrelated project metrics are omitted. Mikyla's bio focuses on surveillance,
evidence, and security alerts.
Both founders use the confirmed co-founder title; no executive titles, completed
degrees, or pending certifications are inferred from their resumes.

The #demo section uses the existing 85-second narrated actual-app film in
`public/media/tytis-product-demo.mp4`, with a local poster, English WebVTT captions
and expandable transcript. It is an edited public-data replay of an earlier app
build, not a live performance test; its disclosure remains visible. Native video
controls, inline mobile playback and no autoplay. `preload="none"` avoids loading
the MP4 before the viewer requests it.

## Social links

Instagram and Facebook profile URLs (`tytis.io`) live in `src/content/social.js`. They render as icons in the footer and in the contact dialog's success state, and feed the Organization `sameAs` in the structured data. Icon paths are from Simple Icons (CC0). For tracking traffic from social bios, link to the site with UTM parameters, e.g. `https://tytis.io/?utm_source=instagram&utm_medium=social`; the site has no analytics yet.

Rebuild with `npm run build`; deploy all
of `dist/`, including its media directory.
