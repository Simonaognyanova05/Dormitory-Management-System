const form = require('../services/ai/placement-form-profile');
const registration = require('../services/ai/address-registration-profile');
const { normalizeProfileFields } = require('./profile-fields');

const LABELS = Object.freeze({
  fullName: 'Full name', phone: 'Phone', permanentAddress: 'Permanent address', city: 'City', addressLine: 'Address',
});
// The same limits as the monolith checks on confirmation.
const MAX_LENGTH = Object.freeze({ fullName: 200, phone: 32, permanentAddress: 300, city: 200, addressLine: 200 });

function normalizeField(field, candidate) {
  if (candidate === undefined || candidate === null || (typeof candidate === 'string' && !candidate.trim())) {
    return { value: null, code: 'missing', message: `${LABELS[field]} was not found. Enter it manually.` };
  }
  if (typeof candidate !== 'string') {
    return { value: null, code: 'invalid_format', message: `${LABELS[field]} must be a string. Check the original.` };
  }
  const value = candidate.normalize('NFC').trim().replace(/\s+/gu, ' ');
  if ([...value].length > MAX_LENGTH[field]) {
    return { value, code: 'invalid_format', message: `${LABELS[field]} exceeds ${MAX_LENGTH[field]} characters. Check the original.` };
  }
  if (field === 'phone' && !/^\+?[0-9]{7,15}$/u.test(value.replace(/[\s\-()./]/gu, ''))) {
    return { value, code: 'invalid_format', message: 'Phone must have 7 to 15 digits. Check the original.' };
  }
  return { value };
}

function normalizePlacementFormFields(rawFields, uncertainFields = []) {
  return normalizeProfileFields(rawFields, uncertainFields, form.FIELD_NAMES, LABELS, normalizeField);
}

function normalizeAddressRegistrationFields(rawFields, uncertainFields = []) {
  return normalizeProfileFields(rawFields, uncertainFields, registration.FIELD_NAMES, LABELS, normalizeField);
}

module.exports = { normalizePlacementFormFields, normalizeAddressRegistrationFields };
