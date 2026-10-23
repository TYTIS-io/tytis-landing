import {readFileSync} from 'node:fs';
import {founders} from '../src/content/founders.js';
import {socials} from '../src/content/social.js';

export const site={
 url:'https://tytis.io/',
 name:'Tytis',
 title:'Tytis | Camera Alerts & Evidence Management for Retailers',
 description:'Tytis connects compatible store cameras to watchlist alerts, footage search, and organized case evidence. Local processing. Your team verifies matches.',
 image:'https://tytis.io/social/tytis-preview.jpg',
 imageAlt:'Tytis camera alerts, footage search and case evidence, with an actual app preview.',
};
const absolute=path=>new URL(path,site.url).href;
const demo=JSON.parse(readFileSync(new URL('../docs/demo/demo-30.json',import.meta.url),'utf8'));
export function structuredData(){return {
 '@context':'https://schema.org',
 '@graph':[
  {'@type':'Organization','@id':`${site.url}#organization`,name:site.name,url:site.url,
   description:site.description,logo:absolute('/brand/tytis-symbol-light.png'),email:'donovan.butler@tytis.io',
   sameAs:socials.map(social=>social.url),
   founder:founders.map(person=>({'@type':'Person',name:person.name,jobTitle:person.role,sameAs:[person.linkedin]}))},
  {'@type':'WebSite','@id':`${site.url}#website`,name:site.name,url:site.url,inLanguage:'en-US',publisher:{'@id':`${site.url}#organization`}},
  {'@type':'WebPage','@id':`${site.url}#webpage`,url:site.url,name:site.title,description:site.description,
   isPartOf:{'@id':`${site.url}#website`},about:{'@id':`${site.url}#organization`},video:{'@id':`${site.url}#product-demo`}},
  {'@type':'VideoObject','@id':`${site.url}#product-demo`,name:'Tytis product demo in 30 seconds',
   description:'An edited walkthrough of the actual Tytis app using public demo data: possible watchlist alerts, human verification, footage review and case evidence. AI narration; some interface details differ.',
   thumbnailUrl:[absolute('/media/tytis-demo-30-poster.jpg?v=fixed-framing')],
   uploadDate:'2026-10-19T22:46:09-07:00',duration:'PT30S',
   contentUrl:absolute('/media/tytis-demo-30.mp4?v=fixed-framing'),url:`${site.url}#demo`,
   inLanguage:'en-US',publisher:{'@id':`${site.url}#organization`},transcript:demo.scenes.map(scene=>scene.text).join(' ')}
 ]};}
const escape=value=>String(value).replaceAll('&','&amp;').replaceAll('"','&quot;').replaceAll('<','&lt;').replaceAll('>','&gt;');
export function renderSeoHead(){
 const properties={
  'og:type':'website','og:site_name':site.name,'og:locale':'en_US','og:url':site.url,'og:title':site.title,'og:description':site.description,
  'og:image':site.image,'og:image:width':'1200','og:image:height':'630','og:image:type':'image/jpeg','og:image:alt':site.imageAlt,
 };
 const names={description:site.description,robots:'index,follow,max-image-preview:large,max-video-preview:-1',
  'twitter:card':'summary_large_image','twitter:title':site.title,'twitter:description':site.description,'twitter:image':site.image,'twitter:image:alt':site.imageAlt};
 return [`<title>${escape(site.title)}</title>`,`<link rel="canonical" href="${site.url}"/>`,
  ...Object.entries(names).map(([name,content])=>`<meta name="${name}" content="${escape(content)}"/>`),
  ...Object.entries(properties).map(([property,content])=>`<meta property="${property}" content="${escape(content)}"/>`),
  `<script type="application/ld+json">${JSON.stringify(structuredData()).replaceAll('<','\\u003c')}</script>`].join('\n');
}
