import {defineConfig} from 'vite';
import {renderSeoHead} from './scripts/seo.mjs';

export default defineConfig({
 plugins:[{
  name:'tytis-seo-metadata',
  transformIndexHtml(html){return html.replace('<!--seo-head-->',renderSeoHead());},
 }],
});
