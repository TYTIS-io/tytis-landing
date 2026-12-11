// Production build: the Lanes landing page (redesign/index.html) plus public/.
// The page is one self-contained HTML file, so there is nothing to bundle.
// The earlier React site still builds with `npm run build:react`.
import { cp, mkdir, rm } from 'node:fs/promises';

await rm('dist', { recursive: true, force: true });
await mkdir('dist', { recursive: true });
await cp('public', 'dist', { recursive: true });
await cp('redesign/index.html', 'dist/index.html');
console.log('Built dist/ from redesign/index.html and public/.');
