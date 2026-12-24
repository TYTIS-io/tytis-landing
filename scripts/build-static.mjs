// Production build: the landing page (redesign/) plus public/.
// The page is plain HTML, CSS and JavaScript, so there is nothing to bundle.
// The earlier React site still builds with `npm run build:react`.
import { cp, mkdir, rm } from 'node:fs/promises';

await rm('dist', { recursive: true, force: true });
await mkdir('dist', { recursive: true });
await cp('public', 'dist', { recursive: true });
await cp('redesign', 'dist', { recursive: true, filter: (path) => !path.endsWith('README.md') });
console.log('Built dist/ from redesign/ and public/.');
