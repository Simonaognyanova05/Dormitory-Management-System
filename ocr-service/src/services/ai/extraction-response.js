const { ApiError } = require('../../errors/api-error');
const { validateAiExtraction } = require('../../validators/ai-extraction');
const { normalizeCertificateFields } = require('../../validators/certificate-fields');
const { normalizePlacementOrderFields } = require('../../validators/placement-order-fields');
const { normalizePlacementFormFields, normalizeAddressRegistrationFields } = require('../../validators/form-fields');
const { getDocumentProfile } = require('./document-profiles');

const NORMALIZERS = Object.freeze({
  student_certificate: normalizeCertificateFields,
  placement_order: normalizePlacementOrderFields,
  placement_form: normalizePlacementFormFields,
  address_registration: normalizeAddressRegistrationFields,
});

function buildExtractionResponse(input, raw, { mock = false } = {}) {
  getDocumentProfile(input.documentType);
  const extraction = validateAiExtraction(raw, input.documentType);
  if (extraction.detectedDocumentType === 'medical') {
    throw new ApiError(422, 'unsupported_document_type', 'This document type cannot be processed.');
  }
  if (!extraction.readable) {
    throw new ApiError(422, 'unreadable_document', 'No readable text was found. Use a clearer document or manual entry.');
  }
  const { fields, fieldIssues } = NORMALIZERS[input.documentType](extraction.fields, extraction.uncertainFields);
  const warnings = mock ? ['mock_result'] : [];
  if (extraction.detectedDocumentType !== input.documentType) warnings.push('document_type_mismatch');
  const requiresManualReview = fieldIssues.length > 0 || warnings.length > 0;
  return {
    documentId: input.documentId, documentType: input.documentType,
    detectedDocumentType: extraction.detectedDocumentType,
    status: requiresManualReview ? 'partial' : 'completed', fields, fieldIssues, warnings, requiresManualReview,
  };
}

module.exports = { buildExtractionResponse };
