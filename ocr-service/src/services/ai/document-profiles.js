const { ApiError } = require('../../errors/api-error');
const { DETECTED_DOCUMENT_TYPES: DETECTED_TYPES } = require('../../config/document-types');
const certificate = require('./certificate-profile');
const order = require('./placement-order-profile');
const form = require('./placement-form-profile');
const registration = require('./address-registration-profile');

// Metadata only: do not import validators here, so validation/profile imports stay acyclic.
const PROFILES = Object.freeze({
  student_certificate: Object.freeze({
    fieldNames: certificate.FIELD_NAMES, integerFields: Object.freeze(['yearOfStudy']),
    schemaName: 'student_certificate_extraction', schema: certificate.certificateSchema,
    systemPrompt: certificate.SYSTEM_PROMPT,
    instruction: 'Extract the certificate fields from these pages, in the supplied page order.',
  }),
  placement_order: Object.freeze({
    fieldNames: order.FIELD_NAMES, integerFields: Object.freeze([]),
    schemaName: 'placement_order_extraction', schema: order.placementOrderSchema,
    systemPrompt: order.SYSTEM_PROMPT,
    instruction: 'Extract the placement order fields from these pages, in the supplied page order.',
  }),
  placement_form: Object.freeze({
    fieldNames: form.FIELD_NAMES, integerFields: Object.freeze([]),
    schemaName: 'placement_form_extraction', schema: form.placementFormSchema,
    systemPrompt: form.SYSTEM_PROMPT,
    instruction: 'Extract the placement form fields from these pages, in the supplied page order.',
  }),
  address_registration: Object.freeze({
    fieldNames: registration.FIELD_NAMES, integerFields: Object.freeze([]),
    schemaName: 'address_registration_extraction', schema: registration.addressRegistrationSchema,
    systemPrompt: registration.SYSTEM_PROMPT,
    instruction: 'Extract the registered address fields from these pages, in the supplied page order.',
  }),
});

function getDocumentProfile(documentType) {
  if (typeof documentType !== 'string' || !Object.hasOwn(PROFILES, documentType)) {
    throw new ApiError(422, 'unsupported_document_type', 'This document type cannot be processed.');
  }
  return PROFILES[documentType];
}

module.exports = { getDocumentProfile, DETECTED_TYPES };
