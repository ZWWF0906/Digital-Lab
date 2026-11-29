// DL-RECOVERY-02: build a branded developer Electron runtime. Electron decides
// "default app" mode from the executable basename, so the branded copy must be
// named electron.exe inside its own complete runtime directory. This keeps
// app.isPackaged=false and gives the Windows taskbar a branded process image.
const fs = require('fs');
const path = require('path');
const ResEdit = require('resedit');

const root = path.resolve(__dirname, '..');
const dist = path.join(root, 'node_modules', 'electron', 'dist');
const source = path.join(dist, 'electron.exe');
const runtime = path.join(dist, 'branded');
const target = path.join(runtime, 'electron.exe');
const icon = path.join(root, 'build', 'icons', 'icon.ico');

if (!fs.existsSync(source) || !fs.existsSync(icon)) {
  console.error('Electron runtime or brand icon missing');
  process.exit(1);
}

if (!fs.existsSync(target)) {
  fs.mkdirSync(runtime, { recursive: true });
  for (const entry of fs.readdirSync(dist)) {
    if (entry === 'branded') continue;
    fs.cpSync(path.join(dist, entry), path.join(runtime, entry), { recursive: true });
  }
}

const executable = ResEdit.NtExecutable.from(fs.readFileSync(source), { ignoreCert: true });
const resources = ResEdit.NtExecutableResource.from(executable);
const groups = ResEdit.Resource.IconGroupEntry.fromEntries(resources.entries);
if (!groups.length) {
  console.error('Electron executable has no icon group');
  process.exit(1);
}
const iconFile = ResEdit.Data.IconFile.from(fs.readFileSync(icon));
for (const group of groups) {
  ResEdit.Resource.IconGroupEntry.replaceIconsForResource(
    resources.entries, group.id, group.lang, iconFile.icons.map((item) => item.data)
  );
}
resources.outputResource(executable);
fs.writeFileSync(target, Buffer.from(executable.generate()));

fs.writeFileSync(path.join(root, 'node_modules', 'electron', 'path.txt'), 'branded/electron.exe', 'utf8');
console.log('Prepared branded developer Electron runtime.');