import { Alert, Anchor, Badge, Button, Card, FileInput, Group, Loader, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useCallback, useEffect, useRef, useState } from "react";

import { api, ApiError } from "../api/client";
import type { DocumentField, DocumentInfo, DocumentType, LetterEvaluation } from "../api/types";
import { useUser } from "../auth/AuthContext";
import {
  AUTO_READ_TYPES,
  DOCUMENT_TYPE_LABELS,
  ELIGIBILITY_LABELS,
  EXTRACTION_ERRORS,
  FIELD_LABELS,
  ISSUE_LABELS,
  ON_REQUEST_TYPES,
  PROCESSING_LABELS,
  formatDate,
} from "../labels";
import { ErrorAlert } from "./common";

const TYPES_WITH_FIELDS: DocumentType[] = [
  "student_status_certificate",
  "placement_order",
  "placement_form",
  "address_registration",
];
const RUNNING = new Set(["pending", "processing"]);
const POLL_MS = 2000;

interface Props {
  applicationId: string;
  /** The student may upload, delete and confirm (draft or needs correction). */
  editable: boolean;
  /** Called after values are confirmed, since they may change the student's profile. */
  onConfirmed?: () => void;
}

export function DocumentsPanel({ applicationId, editable, onConfirmed }: Props) {
  const [documents, setDocuments] = useState<DocumentInfo[] | null>(null);
  const [error, setError] = useState<unknown>(null);

  // Polls and reloads after actions overlap: only the newest request may update the list.
  const latest = useRef(0);
  const load = useCallback(() => {
    const request = ++latest.current;
    api
      .listDocuments(applicationId)
      .then((list) => {
        if (request !== latest.current) return;
        setDocuments(list);
        setError(null);
      })
      .catch((e) => request === latest.current && setError(e));
  }, [applicationId]);

  useEffect(load, [load]);

  // While a document is being read, ask again every few seconds (architecture 4.1.2).
  const running = documents?.some((d) => RUNNING.has(d.processing_status)) ?? false;
  useEffect(() => {
    if (!running) return;
    const timer = setInterval(load, POLL_MS);
    return () => clearInterval(timer);
  }, [running, load]);

  return (
    <Card withBorder padding="lg">
      <Title order={4} mb="md">Documents</Title>
      <Stack>
        <ErrorAlert error={error} />
        {editable && <UploadForm applicationId={applicationId} onUploaded={load} />}
        {documents === null && !error && <Loader size="sm" />}
        {documents?.length === 0 && <Text c="dimmed" size="sm">No documents uploaded yet.</Text>}
        {documents?.map((document) => (
          <DocumentCard
            key={document.id}
            document={document}
            editable={editable}
            onChanged={load}
            onConfirmed={() => {
              load();
              onConfirmed?.();
            }}
          />
        ))}
      </Stack>
    </Card>
  );
}

function UploadForm({ applicationId, onUploaded }: { applicationId: string; onUploaded: () => void }) {
  const [docType, setDocType] = useState<DocumentType>("student_status_certificate");
  const [file, setFile] = useState<File | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  async function upload() {
    if (!file) return;
    setBusy(true);
    setError(null);
    try {
      await api.uploadDocument(applicationId, docType, file);
      setFile(null);
      onUploaded();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Stack gap="xs">
      <ErrorAlert error={error} title="Could not upload" />
      <Group align="flex-end">
        <Select
          label="Type"
          data={Object.entries(DOCUMENT_TYPE_LABELS).map(([value, label]) => ({ value, label }))}
          value={docType}
          onChange={(value) => value && setDocType(value as DocumentType)}
          allowDeselect={false}
          w={{ base: "100%", sm: 240 }}
        />
        <FileInput
          label="File"
          description="PDF, JPG or PNG, up to 10 MB"
          placeholder="Choose a file"
          accept="application/pdf,image/jpeg,image/png"
          value={file}
          onChange={setFile}
          clearable
          w={{ base: "100%", sm: 260 }}
        />
        <Button onClick={upload} disabled={!file} loading={busy}>
          Upload
        </Button>
      </Group>
    </Stack>
  );
}

function DocumentCard({
  document,
  editable,
  onChanged,
  onConfirmed,
}: {
  document: DocumentInfo;
  editable: boolean;
  onChanged: () => void;
  onConfirmed: () => void;
}) {
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const status = PROCESSING_LABELS[document.processing_status];
  const running = RUNNING.has(document.processing_status);
  const failure = EXTRACTION_ERRORS[document.extraction_error ?? ""];
  // A problem with the file itself (scanned, too large...): reading the same file again cannot help.
  const fileProblem = document.processing_status === "failed" && failure?.student !== undefined;
  const readable = AUTO_READ_TYPES.includes(document.doc_type) || ON_REQUEST_TYPES.includes(document.doc_type);
  const canReadAgain = editable && readable && !running && !fileProblem;
  const neverRead = document.processing_status === "not_started" || document.processing_status === "not_applicable";
  const isLetter = document.doc_type === "motivational_letter";
  const isAdmin = useUser().role === "admin";

  async function act(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Card withBorder padding="md" radius="sm">
      <Group justify="space-between" align="flex-start" mb="xs">
        <div>
          <Text fw={500}>{DOCUMENT_TYPE_LABELS[document.doc_type]}</Text>
          <Anchor href={api.documentFileUrl(document.id)} target="_blank" rel="noopener" size="sm">
            {document.original_filename}
          </Anchor>
          <Text size="xs" c="dimmed">
            {formatDate(document.uploaded_at)} · {Math.ceil(document.size_bytes / 1024)} KB
          </Text>
        </div>
        <Group gap="xs">
          {running && <Loader size="xs" />}
          {TYPES_WITH_FIELDS.includes(document.doc_type) && document.fields_confirmed ? (
            <Badge color="green">Values confirmed</Badge>
          ) : (
            <Badge color={status.color} variant="light">{status.label}</Badge>
          )}
        </Group>
      </Group>

      {document.processing_status === "failed" && (
        <Alert color="red" variant="light" mb="xs" title="Could not be read automatically">
          {isAdmin
            ? `${failure?.admin ?? "Unexpected error: see the worker log."} (${document.extraction_error ?? "unknown"})`
            : (failure?.student ??
              `The file is kept: ${isLetter ? "try again later." : "enter the values below by hand, or try again."}`)}
        </Alert>
      )}
      {document.extraction_warning === "document_type_mismatch" && (
        <Alert color="orange" variant="light" mb="xs">
          This does not look like a {DOCUMENT_TYPE_LABELS[document.doc_type].toLowerCase()}. Check that you
          uploaded the right file before confirming the values.
        </Alert>
      )}
      <ErrorAlert error={error} />

      {TYPES_WITH_FIELDS.includes(document.doc_type) && !running && (
        <FieldsForm document={document} editable={editable} onConfirmed={onConfirmed} />
      )}

      {isLetter && isAdmin && document.processing_status === "succeeded" && <EvaluationView documentId={document.id} />}

      {editable && (
        <Group mt="sm" gap="xs">
          {canReadAgain && (
            <Button size="xs" variant="default" loading={busy} onClick={() => act(() => api.startExtraction(document.id))}>
              {neverRead ? "Fill in automatically" : "Read again"}
            </Button>
          )}
          <Button size="xs" variant="subtle" color="red" loading={busy} onClick={() => act(() => api.deleteDocument(document.id))}>
            Delete
          </Button>
        </Group>
      )}
    </Card>
  );
}

function FieldsForm({
  document,
  editable,
  onConfirmed,
}: {
  document: DocumentInfo;
  editable: boolean;
  onConfirmed: () => void;
}) {
  const [fields, setFields] = useState<DocumentField[] | null>(null);
  const [values, setValues] = useState<Record<string, string>>({});
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  const show = useCallback((rows: DocumentField[]) => {
    setFields(rows);
    setValues(Object.fromEntries(rows.map((f) => [f.name, f.confirmed_value ?? f.extracted_value ?? ""])));
  }, []);

  // Reload when reading finishes: the status is part of the key that changes.
  useEffect(() => {
    api.getFields(document.id).then(show).catch(setError);
  }, [document.id, document.processing_status, show]);

  async function confirm() {
    setBusy(true);
    setError(null);
    try {
      show(await api.confirmFields(document.id, Object.entries(values).map(([name, value]) => ({ name, value }))));
      onConfirmed();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  if (!fields) return error ? <ErrorAlert error={error} /> : null;
  // Errors for a named field go under it; anything else (e.g. "fields.0.value") in the alert.
  const fieldErrors = (error instanceof ApiError ? error.fields : []).filter((f) =>
    fields.some((field) => field.name === f.field),
  );

  return (
    <Stack gap="xs">
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {fields.map((field) => {
          const issue = field.issues.map((code) => ISSUE_LABELS[code] ?? code).join(", ");
          const changed = field.extracted_value !== null && values[field.name] !== field.extracted_value;
          return (
            <TextInput
              key={field.name}
              label={FIELD_LABELS[field.name] ?? field.name}
              value={values[field.name] ?? ""}
              readOnly={!editable}
              maxLength={300}
              onChange={(e) => setValues({ ...values, [field.name]: e.currentTarget.value })}
              error={fieldErrors.find((f) => f.field === field.name)?.message}
              description={
                issue ? `Check this: ${issue.toLowerCase()}` : changed ? `Read as: ${field.extracted_value}` : undefined
              }
              styles={issue ? { input: { borderColor: "var(--mantine-color-orange-6)" } } : undefined}
            />
          );
        })}
      </SimpleGrid>
      {editable && (
        <Group>
          <Button size="xs" onClick={confirm} loading={busy}>
            {document.fields_confirmed ? "Save changes" : "Confirm values"}
          </Button>
          <ErrorAlert error={fieldErrors.length ? null : error} />
        </Group>
      )}
    </Stack>
  );
}

/** The AI evaluation of a motivational letter, for admins. An aid: the conditions need official documents. */
function EvaluationView({ documentId }: { documentId: string }) {
  const [evaluation, setEvaluation] = useState<LetterEvaluation | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api.getEvaluation(documentId).then(setEvaluation).catch(setError);
  }, [documentId]);

  if (!evaluation) return error ? <ErrorAlert error={error} /> : <Loader size="sm" />;
  const result = ELIGIBILITY_LABELS[evaluation.eligibility_result];

  return (
    <Stack gap="xs">
      <Group gap="xs">
        <Text fw={500}>AI score: {evaluation.overall_score.toFixed(2)} / 5</Text>
        <Badge color={result.color} variant="light">{result.label}</Badge>
      </Group>
      <Table withRowBorders={false} verticalSpacing={2}>
        <Table.Tbody>
          {Object.entries(evaluation.scores).map(([key, s]) => (
            <Table.Tr key={key}>
              <Table.Td>{s.criterion}</Table.Td>
              <Table.Td>{s.score.toFixed(1)}</Table.Td>
            </Table.Tr>
          ))}
          {Object.entries(evaluation.eligibility).map(([key, e]) => (
            <Table.Tr key={key}>
              <Table.Td>{e.requirement}</Table.Td>
              <Table.Td>
                <Badge size="sm" variant="light" color={ELIGIBILITY_LABELS[e.status].color}>
                  {ELIGIBILITY_LABELS[e.status].label}
                </Badge>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      <Text size="xs" c="dimmed">
        Assessed from the letter alone. Check the conditions against official documents.
      </Text>
    </Stack>
  );
}
