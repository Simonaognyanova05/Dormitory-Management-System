const assert = require('node:assert/strict');
const { test } = require('node:test');
const { spec, resolve, validator, assertSchema } = require('./helpers/api-contract');
const { validateProcessRequest } = require('../src/validators/process-request');
const { loadConfig } = require('../src/config/env');

test('all documented process request/response examples conform to the published schemas', () => {
  const operation = spec.paths['/api/v1/ocr/process'].post;
  const bodies = [operation.requestBody, ...Object.values(operation.responses).map(resolve)];
  for (const body of bodies) {
    for (const media of Object.values(body.content || {})) {
      for (const example of Object.values(media.examples || {})) assertSchema(media.schema, example.value);
      if (media.example) assertSchema(media.schema, media.example);
    }
  }
});

test('the request contract safely handles the maximum Base64 length without regex stack overflow', () => {
  const config = loadConfig({});
  const value = { documentId: 'maximum-contract', documentType: 'student_certificate', file: { mimeType: 'image/png', contentBase64: Buffer.alloc(config.limits.maxFileBytes).toString('base64') } };
  assertSchema({ $ref: '#/components/schemas/ProcessRequest' }, value);
  assert.equal(validateProcessRequest(value, config.limits).buffer.length, config.limits.maxFileBytes);
  // File signature validity is checked in admission after this syntax/size boundary.
});

test('schema syntax checks stay linear while the API enforces canonical Base64', () => {
  const check = validator({ $ref: '#/components/schemas/ProcessRequest' });
  const template = spec.paths['/api/v1/ocr/process'].post.requestBody.content['application/json'].examples.transportExample.value;
  for (const contentBase64 of ['!!!!', 'TQ==\n', 'data:image/png;base64,TQ==', 'TQ===']) {
    assert.equal(check({ ...template, file: { ...template.file, contentBase64 } }), false);
  }
  for (const contentBase64 of ['TR==', 'AAAAA']) {
    assert.throws(() => validateProcessRequest({ ...template, file: { ...template.file, contentBase64 } }, loadConfig({}).limits), (error) => error.code === 'invalid_base64');
  }
});

test('completed responses cannot hide missing fields, invalid dates or review warnings', () => {
  const examples = spec.paths['/api/v1/ocr/process'].post.responses['200'].content['application/json'].examples;
  const check = validator({ $ref: '#/components/schemas/ProcessResponse' });
  for (const [example, mutate] of [
    ['completeCertificate', (value) => { value.fields.facultyNumber = null; }],
    ['completeCertificate', (value) => { value.fields.yearOfStudy = 9; }],
    ['completePlacementOrder', (value) => { value.fields.orderDate = '2026-02-31'; }],
    ['completePlacementOrder', (value) => { value.warnings = ['mock_result']; }],
  ]) {
    const value = structuredClone(examples[example].value);
    mutate(value);
    assert.equal(check(value), false);
  }
});
