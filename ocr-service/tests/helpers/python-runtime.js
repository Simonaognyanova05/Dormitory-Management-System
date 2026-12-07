const fs = require('node:fs');
const path = require('node:path');
const dotenv = require('dotenv');

const ROOT = path.resolve(__dirname, '../..');
dotenv.config({ path: path.join(ROOT, '.env'), quiet: true });
const localPython = path.join(ROOT, '.venv', process.platform === 'win32' ? 'Scripts/python.exe' : 'bin/python');
const pythonCommand = process.env.PYTHON_COMMAND?.trim() || (fs.existsSync(localPython) ? localPython : 'python');
const pythonExecutable = /[\\/]/.test(pythonCommand) ? path.resolve(ROOT, pythonCommand) : pythonCommand;

module.exports = { ROOT, pythonCommand, pythonExecutable };
