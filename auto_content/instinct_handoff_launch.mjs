// launchd entry: macOS lets node (not /usr/bin/python3) into Google Drive and
// Messages' chat.db, and a child process inherits that. So node just runs the
// python job named in argv (default: the Drive refill).
import { spawnSync } from 'child_process';
const script = process.argv[2] || 'instinct_handoff.py';
const r = spawnSync('/usr/bin/python3', [new URL('./' + script, import.meta.url).pathname], { stdio: 'inherit' });
process.exit(r.status ?? 1);
