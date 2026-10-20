import {build,createServer} from 'vite';
import {readFile,writeFile} from 'node:fs/promises';

await build();
const server=await createServer({server:{middlewareMode:true,hmr:false,watch:null},appType:'custom'});
try {
 const {render}=await server.ssrLoadModule('/src/entry-server.jsx');
 const page=await readFile('dist/index.html','utf8');
 const marker='<div id="root"></div>';
 if(!page.includes(marker)) throw new Error('Missing pre-render target');
 await writeFile('dist/index.html',page.replace(marker,()=>`<div id="root">${render()}</div>`));
 console.log('Pre-rendered Tytis content into dist/index.html.');
} finally {
 await server.close();
}
