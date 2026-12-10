# TYTIS landing redesign (Lanes brand)

`index.html` is a single self-contained page: open it straight in a browser, no build needed.
Fonts load from Google Fonts; logo, icons and photos are inlined.

What's in it
- Dot-grid hero that lights up under the cursor, word-by-word blur-in headline, shimmer CTA
- Inline pilot funnel (email → store → cameras → needs). On Netlify it posts to the existing `pilot` form (name, email, store, message).
- Store-type marquee, pinned scroll timeline (entrance → aisle 3 → register), "How it runs" layer stack,
  spotlight privacy cards, founders, FAQ, closing card with the lanes drawing in
- Respects reduced motion; no horizontal scroll at 360 px

Not wired into the Vite/React app yet. To ship: port the sections into `src/` or serve this file as the root.
Open items: scheduling link, demo video link, legal review of the face-data line.
