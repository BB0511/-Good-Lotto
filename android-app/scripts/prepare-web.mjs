import { cp, mkdir, readdir, rm } from 'node:fs/promises';
import { dirname, join, resolve } from 'node:path';
import { fileURLToPath } from 'node:url';

const workspace = resolve(dirname(fileURLToPath(import.meta.url)), '..');
const repository = resolve(workspace, '..');
const output = join(workspace, 'www');
const excluded = new Set([
  '.git', 'node_modules', 'android', 'www', '.github',
  'android-app', 'package.json', 'package-lock.json'
]);

await rm(output, { recursive: true, force: true });
await mkdir(output, { recursive: true });

for (const entry of await readdir(repository, { withFileTypes: true })) {
  if (excluded.has(entry.name)) continue;
  await cp(join(repository, entry.name), join(output, entry.name), {
    recursive: true,
    force: true
  });
}

console.log('Prepared existing app and data assets in android-app/www');
