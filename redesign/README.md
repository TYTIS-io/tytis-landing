# TYTIS landing redesign (Lanes brand)

`index.html` is a single self-contained page: open it straight in a browser, no build needed.
Fonts load from Google Fonts; logo, icons and photos are inlined.

What's in it
- Dot-grid hero that lights up under the cursor, word-by-word blur-in headline, shimmer CTA
- Waitlist: just an email, in two places (hero and closing card). Each completes in place. The header
  button only shows when neither form is on screen. Joining sends one Netlify `pilot` submission (email only).
  The confirmation then offers three optional taps (camera count, recorder brand, city), sent as a second
  submission with the same email; `scripts/pilot-waitlist.gs` adds that note to the existing row, so one
  person = one sheet row. Picked-but-unsent answers go via sendBeacon when the visitor leaves.
  The sheet only fills once the 7 setup steps in the main README are done and the page is deployed on Netlify.
- Store-type marquee, pinned scroll timeline (entrance → aisle 3 → register), "How it runs" layer stack,
  spotlight privacy cards, founders, FAQ, closing card with the lanes drawing in
- Respects reduced motion; no horizontal scroll at 360 px

Not wired into the Vite/React app yet. To ship: port the sections into `src/` or serve this file as the root.
Open items: scheduling link, demo video link, legal review of the face-data line.
