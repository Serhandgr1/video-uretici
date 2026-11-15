// Stills of one composition at the given frames (layout check before a long render).
// node kareler.mjs <composition id> <out folder> <frame,frame,...> [props.json]
import {bundle} from '@remotion/bundler';
import {renderStill, selectComposition} from '@remotion/renderer';
import path from 'node:path';
import fs from 'node:fs';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const [id, outDir, list, propsFile] = process.argv.slice(2);
const inputProps = propsFile ? JSON.parse(fs.readFileSync(propsFile, 'utf8')) : {};
fs.mkdirSync(outDir, {recursive: true});
const serveUrl = await bundle({entryPoint: path.join(here, 'src', 'index.ts'), publicDir: path.join(here, 'public')});
const comp = await selectComposition({serveUrl, id, inputProps});
for (const fr of list.split(',').map(Number)) {
  await renderStill({composition: comp, serveUrl, frame: fr, output: path.join(outDir, `kare_${String(fr).padStart(6, '0')}.jpg`),
    imageFormat: 'jpeg', jpegQuality: 85, inputProps});
  console.log('ok', fr);
}
