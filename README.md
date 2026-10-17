# Tytis landing page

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

## Contact / Netlify Forms

All four contact buttons open an on-site walkthrough request dialog. Required fields: name, email, store; optional message. Submission stays on the page with pending, success and failure states. A request is not a booked appointment. No Gmail redirects. A mailto fallback appears only after a submission failure.

The static form in index.html registers the React form with Netlify at deploy time; fields match the AJAX POST body. A honeypot filters basic spam. Requests are stored in Netlify Forms, not in the Tytis store app.

Before accepting requests:
1. In the site's Netlify Forms settings, enable form detection.
2. Redeploy the updated dist folder and confirm the `walkthrough` form is detected.
3. Forms > Submission notifications > Add notification > Email notification: select `walkthrough` and set the recipient to `donovan.butler@tytis.io`.
4. Submit a real test request on the hosted site and verify the dashboard receipt and email notification. This has not been performed automatically, and email delivery is not yet confirmed.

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

Edit `src/content/founders.js`: two draft profiles, with no invented names,
credentials or photographs. Replace name, role and background; set `photo` to a
local `/founders/name.webp` path when ready. The portrait slots use a shared
midnight constellation background until a photo exists.

Background template (2–3 sentences):
> [Name] brings [relevant experience] to Tytis. They lead [responsibility],
> focused on [customer problem]. [One sentence on motivation].

The #demo section uses the existing 85-second narrated actual-app film in
`public/media/tytis-product-demo.mp4`, with a local poster, English WebVTT captions
and expandable transcript. It is an edited public-data replay of an earlier app
build, not a live performance test; its disclosure remains visible. Native video
controls, inline mobile playback and no autoplay. `preload="none"` avoids loading
the MP4 before the viewer requests it.

Founder text is intentionally a draft. Rebuild with `npm run build`; deploy all
of `dist/`, including its media directory.
