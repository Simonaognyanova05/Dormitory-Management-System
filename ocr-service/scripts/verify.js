const { spawnSync } = require('node:child_process');
const { ROOT, pythonCommand, pythonExecutable } = require('../tests/helpers/python-runtime');

// Use npm's JS entry point, avoiding platform-dependent npm.cmd/shell spawning.
const npmCli = process.env.npm_execpath;
if (!npmCli) {
  console.error('Run this verification through npm run verify.');
  process.exitCode = 1;
} else {
  const env = { ...process.env, PYTHON_COMMAND: pythonCommand };
  const stages = [
    ['JavaScript syntax', process.execPath, [npmCli, 'run', 'check']],
    ['Node.js/API contract tests', process.execPath, [npmCli, 'test']],
    ['Actual Python and full HTTP pipeline', process.execPath, [npmCli, 'run', 'test:python']],
    ['Python preparation and fixture tests', pythonExecutable, ['-m', 'unittest', 'discover', '-s', 'python/tests', '-v']],
  ];
  for (const [label, command, args] of stages) {
    console.log(`\n=== ${label} ===`);
    const result = spawnSync(command, args, { cwd: ROOT, env, stdio: 'inherit', shell: false });
    if (result.error || result.status !== 0) {
      console.error(`Verification failed: ${label}. Check dependencies and the test output.`);
      process.exitCode = result.status || 1;
      break;
    }
  }
  if (!process.exitCode) console.log('\nAll automated checks passed. Provider recognition accuracy still requires a real evaluation run.');
}
