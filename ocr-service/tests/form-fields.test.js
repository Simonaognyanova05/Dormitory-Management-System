const assert = require('node:assert/strict');
const { test } = require('node:test');
const { getDocumentProfile } = require('../src/services/ai/document-profiles');
const { buildExtractionResponse } = require('../src/services/ai/extraction-response');

function raw(documentType, fields, uncertainFields = []) {
  return { readable: true, detectedDocumentType: documentType, fields, uncertainFields };
}

test('placement form and address registration have their own field sets', () => {
  assert.deepEqual(getDocumentProfile('placement_form').fieldNames, ['fullName', 'phone', 'permanentAddress']);
  assert.deepEqual(getDocumentProfile('address_registration').fieldNames, ['city', 'addressLine']);
});

test('a complete placement form is completed, with whitespace tidied', () => {
  const input = { documentId: 'form-1', documentType: 'placement_form' };
  const result = buildExtractionResponse(input, raw('placement_form', {
    fullName: ' Мария  Петрова Иванова ', phone: '0888 123 456', permanentAddress: 'гр. Русе,\nул. Борисова 5',
  }));
  assert.equal(result.status, 'completed');
  assert.deepEqual(result.fields, {
    fullName: 'Мария Петрова Иванова', phone: '0888 123 456', permanentAddress: 'гр. Русе, ул. Борисова 5',
  });
});

test('a placement form flags a bad phone, a missing address and uncertain handwriting', () => {
  const input = { documentId: 'form-2', documentType: 'placement_form' };
  const result = buildExtractionResponse(input, raw('placement_form', {
    fullName: 'Мария Петрова', phone: '12-34', permanentAddress: null,
  }, ['fullName']));
  assert.equal(result.status, 'partial');
  assert.deepEqual(result.fieldIssues.map((issue) => [issue.field, issue.code]), [
    ['fullName', 'uncertain'], ['phone', 'invalid_format'], ['permanentAddress', 'missing'],
  ]);
});

test('an address registration returns city and address line', () => {
  const input = { documentId: 'reg-1', documentType: 'address_registration' };
  const result = buildExtractionResponse(input, raw('address_registration', { city: 'Пловдив', addressLine: 'ул. Гладстон 10, ап. 4' }));
  assert.equal(result.status, 'completed');
  assert.deepEqual(result.fields, { city: 'Пловдив', addressLine: 'ул. Гладстон 10, ап. 4' });
});

test('an address over the length limit is flagged', () => {
  const input = { documentId: 'reg-2', documentType: 'address_registration' };
  const result = buildExtractionResponse(input, raw('address_registration', { city: 'Пловдив', addressLine: 'а'.repeat(201) }));
  assert.deepEqual(result.fieldIssues.map((issue) => [issue.field, issue.code]), [['addressLine', 'invalid_format']]);
});
