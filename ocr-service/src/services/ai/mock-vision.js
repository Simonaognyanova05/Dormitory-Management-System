const { performance } = require('node:perf_hooks');
const { ApiError } = require('../../errors/api-error');
const { getDocumentProfile } = require('./document-profiles');

const MOCK_FIELDS = Object.freeze({
  student_certificate: { fullName: 'Иван Петров Иванов', facultyNumber: '001234567', specialty: 'Компютърни системи и технологии', yearOfStudy: 2 },
  placement_order: { orderNumber: 'РД-001', orderDate: '2026-11-03', dormitory: '01', room: '012А' },
  placement_form: { fullName: 'Иван Петров Иванов', phone: '0888123456', permanentAddress: 'гр. Пловдив, ул. Гладстон 10, ап. 4' },
  address_registration: { city: 'Пловдив', addressLine: 'ул. Гладстон 10, ап. 4' },
});

function createMockVisionClient() {
  return {
    mode: 'mock',
    assertConfigured() {},
    async extract(prepared, documentType, { signal, deadlineAt }) {
      getDocumentProfile(documentType);
      if (signal?.aborted) throw new DOMException('Extraction was cancelled.', 'AbortError');
      if (performance.now() >= deadlineAt) {
        throw new ApiError(504, 'processing_timeout', 'The processing deadline was exceeded.', { retryable: true });
      }
      // Fixed synthetic values for ANY image, even blank input. This is not OCR.
      return {
        readable: true, detectedDocumentType: documentType,
        fields: { ...MOCK_FIELDS[documentType] },
        uncertainFields: [],
      };
    },
  };
}

module.exports = { createMockVisionClient };
