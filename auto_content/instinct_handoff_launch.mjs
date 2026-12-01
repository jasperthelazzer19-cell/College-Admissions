// launchd entry: macOS lets node (not /usr/bin/python3) into the Google Drive
// folder, and a child process inherits that access. So node just runs the python job.
import { spawnSync } from 'child_process';
const r = spawnSync('/usr/bin/python3', [new URL('./instinct_handoff.py', import.meta.url).pathname], { stdio: 'inherit' });
process.exit(r.status ?? 1);
