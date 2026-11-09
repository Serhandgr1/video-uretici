// Renders many Remotion clips with ONE bundle and one browser (the per-call `npx remotion render` spends ~20 s
// bundling every time). Usage: node toplu.mjs jobs.json
// jobs.json: [{"id": "cekim", "props": {...}, "out": "C:/.../x.mp4", "alpha": false}, ...]
// The bundle is kept in build/<code hash> and reused until the code in src/ changes. Processor only.
import {bundle} from '@remotion/bundler';
import {renderMedia, selectComposition} from '@remotion/renderer';
import crypto from 'node:crypto';
import fs from 'node:fs';
import path from 'node:path';
import {fileURLToPath} from 'node:url';

const here = path.dirname(fileURLToPath(import.meta.url));
const jobs = JSON.parse(fs.readFileSync(process.argv[2], 'utf8'));
const conc = Number(process.env.KURGU_CONC || 4);

const h = crypto.createHash('sha1');
for (const f of fs.readdirSync(path.join(here, 'src')).sort()) h.update(fs.readFileSync(path.join(here, 'src', f)));
const buildDir = path.join(here, 'build', h.digest('hex').slice(0, 10));
let serveUrl = buildDir;
if (!fs.existsSync(path.join(buildDir, 'index.html'))) {
  fs.mkdirSync(path.join(here, 'public'), {recursive: true});
  serveUrl = await bundle({entryPoint: path.join(here, 'src', 'index.ts'), outDir: buildDir, publicDir: path.join(here, 'public')});
}
// the bundle copies public/ once; pictures added later must be visible too, so public/ in the bundle is a junction
// to the real folder (removing a junction never touches the files it points to)
const pubOut = path.join(buildDir, 'public');
if (!fs.existsSync(pubOut) || !fs.lstatSync(pubOut).isSymbolicLink()) {
  fs.rmSync(pubOut, {recursive: true, force: true});
  fs.symlinkSync(path.join(here, 'public'), pubOut, 'junction');
}

let n = 0;
for (const j of jobs) {
  n++;
  const tmp = j.out + '.part' + (j.alpha ? '.mov' : '.mp4');
  try {
    const comp = await selectComposition({serveUrl, id: j.id, inputProps: j.props, logLevel: 'error'});
    await renderMedia({
      composition: comp, serveUrl, inputProps: j.props, outputLocation: tmp, concurrency: conc, logLevel: 'error',
      ...(j.alpha
        ? {codec: 'prores', proResProfile: '4444', pixelFormat: 'yuva444p10le', imageFormat: 'png'}
        : {codec: 'h264', crf: 14, x264Preset: 'medium', imageFormat: 'jpeg', jpegQuality: 95}),
    });
    fs.renameSync(tmp, j.out);
    console.log(`OK ${n}/${jobs.length} ${path.basename(j.out)}`);
  } catch (e) {
    try { fs.unlinkSync(tmp); } catch {}
    console.log(`FAIL ${n}/${jobs.length} ${path.basename(j.out)} ${String(e).slice(0, 300)}`);
  }
}
