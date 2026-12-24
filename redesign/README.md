# TYTIS landing page

This folder is the live site. `npm run build` copies it and `public/` into `dist/`.
Preview it with `npm run build && npm run preview`.

- `index.html`: the page, its styles and its state (calculator, example alert, form).
- `page.js`: keeps the page in step with that state.
- `motion.js`: scroll motion, both directions. Off when the visitor asks for reduced motion.
- `funnel.js`: where a visitor came from, the steps they took, and where a lead goes.
- `config.js`: the only file to edit to turn on Loops and PostHog.
- `assets/`: logo, founder photos and fonts. Nothing loads from another site until Loops or PostHog is turned on.

## Where a lead goes

Every submission is saved in Netlify Forms under `pilot`, with a "Came from" note. With `loopsFormId` set it
also goes to Loops. The visitor sees a thank-you if either one worked. On localhost nothing is sent.

## Turn on Loops and PostHog

1. `loopsFormId`: Loops > Forms > Settings, the last part of the Form Endpoint. Add a contact property with
   the API name `storeName` in Loops first.
2. `posthogKey`: the PostHog project API key. It starts with `phc_`.

Both values are public. Never put a Loops API key or a PostHog personal key in this repo.

PostHog runs without cookies, screen recordings or automatic capture. It never receives emails or store names.
Steps sent: `$pageview`, `example_alert_used`, `calculator_used`, `talk_clicked`, `form_started`, `lead_sent`,
`lead_failed`, `social_clicked`. Each has a `source`.

## Links for posts

- Instagram: `https://tytis.io/?utm_source=instagram&utm_campaign=bio`
- Facebook: `https://tytis.io/?utm_source=facebook&utm_campaign=page`
- Store visits (QR code): `https://tytis.io/?utm_source=visit&utm_campaign=card`
