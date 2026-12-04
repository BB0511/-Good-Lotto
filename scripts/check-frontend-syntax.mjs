import { readFileSync, writeFileSync } from 'node:fs';
const html = readFileSync('index.html', 'utf8');
const match = html.match(/<script type="text\/babel">([\s\S]*?)<\/script>/i);
if (!match) throw new Error('React/Babel application script not found in index.html');
writeFileSync('/tmp/good-lotto-app.jsx', match[1]);
console.log('Extracted React application script for JSX syntax validation.');
console.log(match[1].split('\\n').slice(908, 920).map((line, i) => `${i + 909}: ${line}`).join('\\n'));
