const assert = require('node:assert/strict');
const Ajv2020 = require('ajv/dist/2020');
const addFormats = require('ajv-formats');
const spec = require('../../openapi.json');

const ajv = new Ajv2020({ strict: false, allErrors: true });
addFormats(ajv);
const validators = new Map();

function resolve(value) {
  if (!value.$ref) return value;
  return value.$ref.split('/').slice(1).reduce((node, key) => node[key], spec);
}

function validator(schema) {
  const key = JSON.stringify(schema);
  if (!validators.has(key)) validators.set(key, ajv.compile({ components: spec.components, ...schema }));
  return validators.get(key);
}

function assertSchema(schema, value) {
  const check = validator(schema);
  // Report schema locations only, never potentially sensitive instance values.
  assert.ok(check(value), `API schema mismatch: ${JSON.stringify(check.errors)}`);
}

function assertProcessReply(response, body, expectedStatus) {
  assert.equal(response.status, expectedStatus);
  assert.match(response.headers.get('content-type'), /application\/json/);
  const definition = resolve(spec.paths['/api/v1/ocr/process'].post.responses[String(expectedStatus)]);
  assertSchema(definition.content['application/json'].schema, body);
  if (expectedStatus === 200) {
    assertSchema({ type: 'string', enum: ['openai', 'mock'] }, response.headers.get('x-ocr-ai-provider'));
  }
  if (body.error?.details?.retryAfterSeconds !== undefined) {
    assert.equal(response.headers.get('retry-after'), String(body.error.details.retryAfterSeconds));
  }
}

module.exports = { spec, resolve, validator, assertSchema, assertProcessReply };
