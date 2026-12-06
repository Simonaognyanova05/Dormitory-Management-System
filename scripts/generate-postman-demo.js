const fs = require('node:fs');
const path = require('node:path');

const root = path.resolve(__dirname, '..');
const output = path.join(root, 'tmp', 'dormitory-ocr-demo.postman_collection.json');

function item(name, url, method, data, checks, authenticated = true) {
  return {
    name,
    request: {
      method, url: `{{baseUrl}}${url}`,
      header: [
        ...(data ? [{ key: 'Content-Type', value: 'application/json' }] : []),
        ...(authenticated && data ? [{ key: 'X-Service-Token', value: '{{serviceToken}}' }] : []),
      ],
      ...(data ? { body: { mode: 'raw', raw: JSON.stringify(data), options: { raw: { language: 'json' } } } } : {}),
    },
    event: [{ listen: 'test', script: { type: 'text/javascript', exec: checks } }],
  };
}

function sample(documentId, documentType, source, mimeType) {
  return { documentId, documentType, file: { mimeType, contentBase64: fs.readFileSync(source).toString('base64') } };
}

const endpoint = '/api/v1/ocr/process';
const status = (code) => `pm.test('HTTP ${code}', () => pm.response.to.have.status(${code}));`;
const error = (code) => `pm.test('Error code', () => pm.expect(pm.response.json().error.code).to.equal(${JSON.stringify(code)}));`;

function extraction(name, payload, expected, missingField) {
  const expectedStatus = missingField ? 'partial' : 'completed';
  const liveCheck = missingField
    ? `pm.expect(result.fields.${missingField}).to.equal(null); pm.expect(result.fieldIssues.some(issue => issue.field === '${missingField}' && issue.code === 'missing')).to.equal(true);`
    : `pm.expect(result.fields).to.deep.equal(${JSON.stringify(expected)});`;
  return item(name, endpoint, 'POST', payload, [status(200),
    `pm.test('Requested profile and document ID', () => { const result = pm.response.json(); pm.expect(result.documentType).to.equal('${payload.documentType}'); pm.expect(result.documentId).to.equal('${payload.documentId}'); });`,
    `pm.test('Expected demo mode and extraction result', () => { const result = pm.response.json(); const mode = pm.variables.get('demoProvider'); pm.expect(pm.response.headers.get('X-OCR-AI-Provider')).to.equal(mode); if (mode === 'mock') { pm.expect(result.status).to.equal('partial'); pm.expect(result.warnings).to.include('mock_result'); pm.expect(result.requiresManualReview).to.equal(true); } else { pm.expect(result.status).to.equal('${expectedStatus}'); pm.expect(result.warnings).to.not.include('mock_result'); ${liveCheck} } });`,
  ]);
}

function main() {
  const certificates = path.join(root, 'tmp', 'benchmark-certificates');
  const orders = path.join(root, 'tmp', 'order-demo');
  const manifest = JSON.parse(fs.readFileSync(path.join(certificates, 'dataset.json'), 'utf8'));
  const filled = manifest.documents.find((entry) => entry.id === 'cert-001');
  const partial = manifest.documents.find((entry) => entry.quality === 'missing_specialty');
  if (!filled || partial?.expectedFields.specialty !== null) throw new Error('Missing certificate demo cases.');
  const orderFields = JSON.parse(fs.readFileSync(path.join(orders, 'expected-fields.json'), 'utf8'));
  const certificate = (id, entry) => sample(id, 'student_certificate', path.join(certificates, entry.file), entry.mimeType);
  const demo = {
    info: { name: 'Dormitory OCR — handoff demo', schema: 'https://schema.getpostman.com/json/collection/v2.1.0/collection.json', description: 'Synthetic files are embedded. Set serviceToken locally. Set demoProvider to the server mode (mock or openai). See DEMO.md.' },
    variable: [{ key: 'baseUrl', value: 'http://127.0.0.1:3000' }, { key: 'serviceToken', value: '' }, { key: 'demoProvider', value: 'mock' }],
    item: [
      item('01 Health', '/health', 'GET', null, [status(200), "pm.test('Service is alive', () => pm.expect(pm.response.json().status).to.equal('ok'));"]),
      extraction('02 Student certificate', certificate('demo-certificate', filled), filled.expectedFields),
      extraction('03 Placement order', sample('demo-order', 'placement_order', path.join(orders, 'placement-order.pdf'), 'application/pdf'), orderFields),
      extraction('04 Certificate with missing specialty', certificate('demo-partial', partial), partial.expectedFields, 'specialty'),
      item('05 Invalid Base64', endpoint, 'POST', { documentId: 'demo-invalid', documentType: 'student_certificate', file: { mimeType: 'image/png', contentBase64: '!!!!' } }, [status(400), error('invalid_base64')]),
      item('06 Missing service token', endpoint, 'POST', {}, [status(401), error('unauthorized')], false),
    ],
  };
  fs.writeFileSync(output, `${JSON.stringify(demo, null, 2)}\n`);
  console.log(`Generated ${path.relative(root, output)} (${demo.item.length} requests).`);
}

try { main(); }
catch (err) {
  console.error(`Could not generate the Postman demo: ${err.message}\nPrepare the two sample folders using DEMO.md.`);
  process.exitCode = 1;
}
