// Every internal stage is real; only the external AI HTTP service is a fixture.
// Colored synthetic pages verify preparation/transport, not model recognition.
const assert = require('node:assert/strict');
const http = require('node:http');
const { createHash } = require('node:crypto');
const { once } = require('node:events');
const { before, after, test } = require('node:test');
const sharp = require('sharp');
const { PDFDocument } = require('pdf-lib');
const { createApp } = require('../src/app');
const { loadConfig } = require('../src/config/env');
const { createPythonPreprocessor } = require('../src/services/document-processing/python-preprocessor');
const { createDocumentProcessor } = require('../src/services/document-processing/process-document');
const { assertProcessReply } = require('./helpers/api-contract');
const { pythonCommand } = require('./helpers/python-runtime');

const TOKEN = 'e2e-fixture-service-token';
const PROFILES = {
  student_certificate: ['fullName', 'facultyNumber', 'specialty', 'yearOfStudy'],
  placement_order: ['orderNumber', 'orderDate', 'dormitory', 'room'],
};
const fixtures = {};
const state = { scenario: 'valid', scenarioCalls: 0, preparations: 0, providerRequests: [], expectedPages: 1, assertion: null };
let provider;
let server;
let baseUrl;
let settings;

function rawExtraction(type) {
  const fields = type === 'student_certificate'
    ? { fullName: '  Ivan  Petrov Ivanov ', facultyNumber: '001234567', specialty: 'Computer Science', yearOfStudy: 2 }
    : { orderNumber: ' RD-001 ', orderDate: '3.11.2026 г.', dormitory: ' 01 ', room: '012A' };
  const value = { readable: true, detectedDocumentType: type, fields, uncertainFields: [] };
  if (state.scenario === 'review') {
    if (type === 'student_certificate') { fields.specialty = null; fields.yearOfStudy = 9; value.uncertainFields = ['fullName']; }
    else { fields.orderDate = '31.02.2026'; fields.dormitory = null; value.uncertainFields = ['room']; }
  }
  if (state.scenario === 'mismatch') value.detectedDocumentType = type === 'student_certificate' ? 'placement_order' : 'student_certificate';
  if (state.scenario === 'unreadable' || state.scenario === 'medical') {
    value.readable = state.scenario !== 'unreadable';
    value.detectedDocumentType = state.scenario === 'medical' ? 'medical' : 'unknown';
    for (const field of Object.keys(fields)) fields[field] = null;
  }
  return value;
}

async function listen(instance) {
  instance.listen(0, '127.0.0.1');
  await once(instance, 'listening');
  return `http://127.0.0.1:${instance.address().port}`;
}

async function close(instance) {
  if (!instance?.listening) return;
  await new Promise((resolve) => { instance.closeAllConnections(); instance.close(resolve); });
}

function select(scenario = 'valid', pages = 1) {
  state.scenario = scenario; state.scenarioCalls = 0; state.expectedPages = pages;
}

function body(type, fixture = fixtures.png, id = `e2e-${type}`) {
  return { documentId: id, documentType: type, file: { mimeType: fixture.mimeType, contentBase64: fixture.bytes.toString('base64') } };
}

async function post(payload, status, headers = {}, url = baseUrl) {
  const reply = await fetch(`${url}/api/v1/ocr/process`, {
    method: 'POST', headers: { 'Content-Type': 'application/json', 'X-Service-Token': TOKEN, ...headers },
    body: typeof payload === 'string' ? payload : JSON.stringify(payload),
  });
  const value = await reply.json();
  assert.ifError(state.assertion);
  assertProcessReply(reply, value, status);
  assert.ok(!JSON.stringify(value).includes('pipeline-private-marker'));
  assert.ok(!JSON.stringify(value).includes('e2e-dummy-provider-key'));
  return value;
}

before(async () => {
  const image = await sharp({ create: { width: 40, height: 60, channels: 3, background: 'white' } }).png().toBuffer();
  fixtures.png = { bytes: image, mimeType: 'image/png' };
  fixtures.jpeg = { bytes: await sharp(image).jpeg().toBuffer(), mimeType: 'image/jpeg' };
  const text = await PDFDocument.create();
  text.addPage([192, 288]).drawText('CONTROLLED E2E DOCUMENT', { x: 10, y: 200, size: 9 });
  fixtures.textPdf = { bytes: Buffer.from(await text.save()), mimeType: 'application/pdf' };
  const scanned = await PDFDocument.create();
  for (const color of ['red', 'blue']) {
    const pixels = await sharp({ create: { width: 40, height: 60, channels: 3, background: color } }).png().toBuffer();
    const embedded = await scanned.embedPng(pixels);
    scanned.addPage([192, 288]).drawImage(embedded, { x: 0, y: 0, width: 192, height: 288 });
  }
  fixtures.scannedPdf = { bytes: Buffer.from(await scanned.save()), mimeType: 'application/pdf' };
  const oversized = await PDFDocument.create();
  for (let index = 0; index < 4; index += 1) oversized.addPage([192, 288]);
  fixtures.fourPages = { bytes: Buffer.from(await oversized.save()), mimeType: 'application/pdf' };
  assert.ok(fixtures.scannedPdf.bytes.length <= 4096);

  provider = http.createServer(async (req, res) => {
    try {
      const chunks = [];
      for await (const chunk of req) chunks.push(chunk);
      const serialized = Buffer.concat(chunks).toString('utf8');
      const payload = JSON.parse(serialized);
      assert.equal(req.url, '/v1/chat/completions');
      assert.equal(req.headers.authorization, 'Bearer e2e-dummy-provider-key');
      assert.equal(payload.store, false);
      assert.equal(payload.response_format.json_schema.strict, true);
      assert.ok(!serialized.includes('e2e-source-'));
      const type = payload.response_format.json_schema.name === 'placement_order_extraction' ? 'placement_order' : 'student_certificate';
      assert.equal(payload.response_format.json_schema.name, `${type}_extraction`);
      assert.deepEqual(payload.response_format.json_schema.schema.properties.fields.required, PROFILES[type]);
      const pages = payload.messages[1].content.filter((part) => part.type === 'image_url');
      assert.equal(pages.length, state.expectedPages);
      for (const [index, page] of pages.entries()) {
        assert.ok(page.image_url.url.startsWith('data:image/png;base64,'));
        const pixels = Buffer.from(page.image_url.url.split(',')[1], 'base64');
        const metadata = await sharp(pixels).metadata();
        assert.equal(metadata.format, 'png');
        assert.equal(metadata.channels, 3);
        assert.ok(metadata.width <= 2000 && metadata.height <= 2000);
        if (state.expectedPages === 2) {
          const first = await sharp(pixels).extract({ left: 0, top: 0, width: 1, height: 1 }).raw().toBuffer();
          assert.ok(index === 0 ? first[0] > 200 && first[2] < 30 : first[2] > 200 && first[0] < 30);
        }
      }
      state.providerRequests.push({ type, pages: pages.length });
      state.scenarioCalls += 1;
      res.writeHead(200, { 'Content-Type': 'application/json' });
      if (state.scenario === 'malformed_once' && state.scenarioCalls === 1) res.end('pipeline-private-marker: malformed JSON');
      else res.end(JSON.stringify({ choices: [{ finish_reason: 'stop', message: { role: 'assistant', content: JSON.stringify(rawExtraction(type)) } }] }));
    } catch (error) {
      state.assertion ||= error;
      if (!res.headersSent) res.writeHead(500, { 'Content-Type': 'application/json' });
      res.end('{}');
    }
  });
  const providerUrl = await listen(provider);
  settings = loadConfig({
    SERVICE_TOKEN: TOKEN, PYTHON_COMMAND: pythonCommand, AI_PROVIDER: 'openai',
    OPENAI_API_KEY: 'e2e-dummy-provider-key', OPENAI_MODEL: 'local-provider-fixture', OPENAI_BASE_URL: `${providerUrl}/v1`,
    MAX_FILE_BYTES: '4096', MAX_JSON_BODY_BYTES: '8192',
  });
  const prepare = createPythonPreprocessor(settings);
  const processor = createDocumentProcessor(settings, { prepare: async (...args) => { state.preparations += 1; return prepare(...args); } });
  server = http.createServer(createApp({ config: settings, processDocument: processor }));
  baseUrl = await listen(server);
});

after(async () => { await close(server); await close(provider); });

test('both profiles reject invalid inputs before real Python or provider work', async () => {
  const preparations = state.preparations;
  const calls = state.providerRequests.length;
  for (const type of Object.keys(PROFILES)) {
    const mismatch = body(type); mismatch.file.mimeType = 'image/jpeg';
    assert.equal((await post(mismatch, 415)).error.code, 'unsupported_file');
    const corrupt = body(type, { bytes: Buffer.from('%PDF-1.7 corrupt'), mimeType: 'application/pdf' });
    assert.equal((await post(corrupt, 415)).error.code, 'unsupported_file');
    assert.equal((await post(body(type, fixtures.fourPages), 413)).error.code, 'page_limit_exceeded');
    assert.equal((await post(body(type, { bytes: Buffer.alloc(4097), mimeType: 'image/png' }), 413)).error.code, 'file_too_large');
    const invalid = body(type); invalid.file.contentBase64 = '!!!!';
    assert.equal((await post(invalid, 400)).error.code, 'invalid_base64');
    assert.equal((await post(body(type), 401, { 'X-Service-Token': 'incorrect' })).error.code, 'unauthorized');
  }
  assert.equal((await post(body('medical'), 422)).error.code, 'unsupported_document_type');
  assert.equal((await post('{invalid JSON', 400)).error.code, 'invalid_json');
  assert.equal((await post('x'.repeat(8193), 413)).error.code, 'payload_too_large');
  assert.equal(state.preparations, preparations);
  assert.equal(state.providerRequests.length, calls);
});

test('both profiles complete the full HTTP/Python/provider pipeline for PNG, JPG, text and scanned PDFs', async () => {
  for (const type of Object.keys(PROFILES)) {
    for (const [format, file] of Object.entries({ png: fixtures.png, jpeg: fixtures.jpeg, textPdf: fixtures.textPdf, scannedPdf: fixtures.scannedPdf })) {
      select('valid', format === 'scannedPdf' ? 2 : 1);
      const result = await post(body(type, file, `e2e-source-${type}-${format}`), 200);
      assert.equal(result.status, 'completed');
      assert.equal(result.requiresManualReview, false);
      assert.deepEqual(Object.keys(result.fields), PROFILES[type]);
      assert.deepEqual(result.warnings, []);
      if (type === 'student_certificate') assert.equal(result.fields.facultyNumber, '001234567');
      else assert.deepEqual(result.fields, { orderNumber: 'RD-001', orderDate: '2026-11-03', dormitory: '01', room: '012A' });
    }
  }
});

test('missing, invalid and uncertain model values remain partial through all actual stages', async () => {
  for (const type of Object.keys(PROFILES)) {
    select('review');
    const calls = state.providerRequests.length;
    const result = await post(body(type), 200);
    assert.equal(result.status, 'partial');
    assert.equal(result.requiresManualReview, true);
    assert.deepEqual(new Set(result.fieldIssues.map((issue) => issue.code)), new Set(['missing', 'invalid_format', 'uncertain']));
    assert.equal(type === 'student_certificate' ? result.fields.yearOfStudy : result.fields.orderDate, type === 'student_certificate' ? 9 : '31.02.2026');
    assert.equal(state.providerRequests.length - calls, 1);
  }
});

test('type mismatch, unreadability and medical detection preserve the requested-profile contract', async () => {
  for (const type of Object.keys(PROFILES)) {
    for (const scenario of ['mismatch', 'unreadable', 'medical']) {
      select(scenario);
      const calls = state.providerRequests.length;
      const result = await post(body(type), scenario === 'mismatch' ? 200 : 422);
      if (scenario === 'mismatch') {
        assert.equal(result.documentType, type);
        assert.deepEqual(Object.keys(result.fields), PROFILES[type]);
        assert.deepEqual(result.warnings, ['document_type_mismatch']);
        assert.equal(result.requiresManualReview, true);
      } else {
        assert.equal(result.error.code, scenario === 'medical' ? 'unsupported_document_type' : 'unreadable_document');
        assert.equal(result.error.retryable, false);
        assert.ok(!Object.hasOwn(result, 'fields'));
      }
      assert.equal(state.providerRequests.length - calls, 1);
    }
  }
});

test('order output recovers after one malformed provider reply without rerunning Python or changing originals', async () => {
  select('malformed_once');
  const preparations = state.preparations;
  const calls = state.providerRequests.length;
  const original = fixtures.textPdf.bytes;
  const hash = createHash('sha256').update(original).digest('hex');
  const result = await post(body('placement_order', fixtures.textPdf), 200);
  assert.equal(result.status, 'completed');
  assert.equal(result.fields.orderDate, '2026-11-03');
  assert.equal(state.preparations - preparations, 1);
  assert.equal(state.providerRequests.length - calls, 2);
  assert.equal(createHash('sha256').update(original).digest('hex'), hash);
});

test('missing AI configuration, unavailable Python and expired processing return safe HTTP errors', async (t) => {
  select();
  const calls = state.providerRequests.length;
  for (const [overrides, status, code] of [
    [{ OPENAI_API_KEY: '' }, 503, 'provider_configuration_error'],
    [{ PYTHON_COMMAND: 'missing-e2e-python-executable' }, 503, 'processing_not_configured'],
    [{ PROCESSING_TIMEOUT_MS: '1' }, 504, 'processing_timeout'],
  ]) {
    const cfg = loadConfig({ SERVICE_TOKEN: TOKEN, PYTHON_COMMAND: pythonCommand, AI_PROVIDER: 'openai', OPENAI_API_KEY: 'e2e-dummy-provider-key', OPENAI_MODEL: 'local-provider-fixture', OPENAI_BASE_URL: settings.ai.baseUrl, ...overrides });
    const instance = http.createServer(createApp({ config: cfg }));
    const address = await listen(instance);
    try {
      const result = await post(body('placement_order'), status, {}, address);
      assert.equal(result.error.code, code);
      assert.equal(result.error.retryable, status === 504);
      assert.equal((await fetch(`${address}/health`)).status, 200);
    } finally { await close(instance); }
  }
  assert.equal(state.providerRequests.length, calls);
});

test('concurrent full-pipeline profiles retain independent request IDs, fields and statuses', async () => {
  select();
  const replies = await Promise.all(Object.keys(PROFILES).map((type) => post(body(type, fixtures.png, `e2e-source-concurrent-${type}`), 200)));
  for (const result of replies) {
    assert.equal(result.documentId, `e2e-source-concurrent-${result.documentType}`);
    assert.deepEqual(Object.keys(result.fields), PROFILES[result.documentType]);
    assert.equal(result.status, 'completed');
    assert.deepEqual(result.warnings, []);
  }
});
