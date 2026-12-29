// Read-only comparison of a local PNG revision against a preselected mask.
// Requires Node.js and ImageMagick 7 (Q16 or higher). No files are written.
import { readFileSync } from 'node:fs';
import { spawnSync } from 'node:child_process';

function check(condition, message) {
  if (!condition) throw new Error(message);
}

function readPNG(path) {
  const bytes = readFileSync(path);
  check(bytes.length >= 33 && bytes.subarray(0,8).toString('hex') === '89504e470d0a1a0a'
        && bytes.toString('ascii',12,16) === 'IHDR', 'Expected a PNG.');
  const width = bytes.readUInt32BE(16), height = bytes.readUInt32BE(20);
  check(width && height && Number.isSafeInteger(width * height * 8), 'Invalid dimensions.');
  for (let at=8; at+12<=bytes.length; at+=12+bytes.readUInt32BE(at)) {
    check(bytes.toString('ascii',at+4,at+8) !== 'acTL', 'Use a single static PNG.');
  }
  return { width, height, bytes };
}

function decode({width, height, bytes}) {
  const size = width * height * 8;
  const r = spawnSync('magick',
    ['png:-', '-alpha', 'on', '-depth', '16', '-endian', 'MSB', 'rgba:-'],
    {input: bytes, maxBuffer: size + 65536});
  if (r.error) throw r.error;
  check(r.status === 0 && !r.stderr.length && r.stdout.length === size,
        'PNG decode failed or returned warnings.');
  return r.stdout;
}

try {
  const args = process.argv.slice(2);
  check(args.length===3, 'Usage: node check-edit.mjs before.png after.png allowed.png');
  const imgs = args.map(readPNG);
  const {width, height} = imgs[0];
  check(imgs.every(i=>i.width===width && i.height===height), 'Dimensions differ.');
  const version = spawnSync('magick', ['-version'], {encoding:'utf8'});
  check(version.status===0 && /ImageMagick 7\..*Q(16|32|64)/.test(version.stdout),
        'Requires ImageMagick 7 Q16 or higher.');
  const [before, after, mask] = imgs.map(decode);
  let allowed=0, changedInside=0, changedOutside=0, firstOutside=null;
  for (let i=0; i<mask.length; i+=8) {
    const m = mask.readUInt16BE(i);
    check(mask.readUInt16BE(i+6)===65535 && m===mask.readUInt16BE(i+2)
      && m===mask.readUInt16BE(i+4), 'Expected an opaque grayscale mask.');
    if (m) allowed++;
    if (before.readUInt32BE(i)===after.readUInt32BE(i)
       && before.readUInt32BE(i+4)===after.readUInt32BE(i+4)) continue;
    if (m) changedInside++;
    else {
      changedOutside++;
      firstOutside ??= [i/8 % width, Math.floor(i/8/width)];
    }
  }
  check(allowed>0 && allowed<width*height, 'Empty or full-page mask.');
  const ok = changedInside>0 && changedOutside===0;
  console.log(JSON.stringify({ok,width,height,allowed,protectedPixels:width*height-allowed,
    changedInside,changedOutside,firstOutside}));
  process.exitCode = ok ? 0 : 1;
} catch (e) {
  console.error(e.message);
  process.exitCode = 2;
}
