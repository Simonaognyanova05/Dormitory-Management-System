import { Alert, Anchor, Badge, Button, Card, FileInput, Group, Loader, Select, SimpleGrid, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useCallback, useEffect, useRef, useState } from "react";

import { api, ApiError } from "../api/client";
import type { DocumentField, DocumentInfo, DocumentType, LetterEvaluation } from "../api/types";
import { useUser } from "../auth/AuthContext";
import { fieldErrorMessage, formatDate, useT } from "../i18n";
import { AUTO_READ_TYPES, ELIGIBILITY_COLORS, ON_REQUEST_TYPES, PROCESSING_COLORS } from "../labels";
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
  const t = useT();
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
      <Title order={4} mb="md">{t.documents.title}</Title>
      <Stack>
        <ErrorAlert error={error} />
        {editable && <UploadForm applicationId={applicationId} onUploaded={load} />}
        {documents === null && !error && <Loader size="sm" />}
        {documents?.length === 0 && <Text c="dimmed" size="sm">{t.documents.none}</Text>}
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
  const t = useT();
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
      <ErrorAlert error={error} title={t.documents.uploadFailed} />
      <Group align="flex-end">
        <Select
          label={t.documents.type}
          data={Object.entries(t.documentTypes).map(([value, label]) => ({ value, label }))}
          value={docType}
          onChange={(value) => value && setDocType(value as DocumentType)}
          allowDeselect={false}
          w={{ base: "100%", sm: 240 }}
        />
        <FileInput
          label={t.documents.file}
          description={t.documents.fileHint}
          placeholder={t.documents.chooseFile}
          accept="application/pdf,image/jpeg,image/png"
          value={file}
          onChange={setFile}
          clearable
          w={{ base: "100%", sm: 260 }}
        />
        <Button onClick={upload} disabled={!file} loading={busy}>
          {t.documents.upload}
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
  const t = useT();
  const running = RUNNING.has(document.processing_status);
  const failure = t.extractionErrors[document.extraction_error ?? ""];
  const typeLabel = t.documentTypes[document.doc_type];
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
          <Text fw={500}>{typeLabel}</Text>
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
            <Badge color="green">{t.documents.confirmed}</Badge>
          ) : (
            <Badge color={PROCESSING_COLORS[document.processing_status]} variant="light">
              {t.processing[document.processing_status]}
            </Badge>
          )}
        </Group>
      </Group>

      {document.processing_status === "failed" && (
        <Alert color="red" variant="light" mb="xs" title={t.documents.readFailed}>
          {isAdmin
            ? `${failure?.admin ?? t.documents.unexpected} (${document.extraction_error ?? "unknown"})`
            : (failure?.student ?? (isLetter ? t.documents.keptLetter : t.documents.keptOther))}
        </Alert>
      )}
      {document.extraction_warning === "document_type_mismatch" && (
        <Alert color="orange" variant="light" mb="xs">
          {t.documents.mismatch(typeLabel)}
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
              {neverRead ? t.documents.fillIn : t.documents.readAgain}
            </Button>
          )}
          <Button size="xs" variant="subtle" color="red" loading={busy} onClick={() => act(() => api.deleteDocument(document.id))}>
            {t.common.delete}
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
  const t = useT();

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
  const fieldError = (name: string) => {
    const found = fieldErrors.find((f) => f.field === name);
    return found && fieldErrorMessage(t, found);
  };

  return (
    <Stack gap="xs">
      <SimpleGrid cols={{ base: 1, sm: 2 }}>
        {fields.map((field) => {
          const issue = field.issues.map((code) => t.issues[code] ?? code).join(", ");
          const changed = field.extracted_value !== null && values[field.name] !== field.extracted_value;
          return (
            <TextInput
              key={field.name}
              label={t.fields[field.name] ?? field.name}
              value={values[field.name] ?? ""}
              readOnly={!editable}
              maxLength={300}
              onChange={(e) => setValues({ ...values, [field.name]: e.currentTarget.value })}
              error={fieldError(field.name)}
              description={
                issue ? t.documents.checkThis(issue) : changed ? t.documents.readAs(field.extracted_value ?? "") : undefined
              }
              styles={issue ? { input: { borderColor: "var(--mantine-color-orange-6)" } } : undefined}
            />
          );
        })}
      </SimpleGrid>
      {editable && (
        <Group>
          <Button size="xs" onClick={confirm} loading={busy}>
            {document.fields_confirmed ? t.documents.saveChanges : t.documents.confirm}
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
  const t = useT();

  useEffect(() => {
    api.getEvaluation(documentId).then(setEvaluation).catch(setError);
  }, [documentId]);

  if (!evaluation) return error ? <ErrorAlert error={error} /> : <Loader size="sm" />;

  return (
    <Stack gap="xs">
      <Group gap="xs">
        <Text fw={500}>{t.documents.aiScore(evaluation.overall_score.toFixed(2))}</Text>
        <Badge color={ELIGIBILITY_COLORS[evaluation.eligibility_result]} variant="light">
          {t.eligibility[evaluation.eligibility_result]}
        </Badge>
      </Group>
      <Table withRowBorders={false} verticalSpacing={2}>
        <Table.Tbody>
          {Object.entries(evaluation.scores).map(([key, s]) => (
            <Table.Tr key={key}>
              <Table.Td>{t.criteria[key] ?? s.criterion}</Table.Td>
              <Table.Td>{s.score.toFixed(1)}</Table.Td>
            </Table.Tr>
          ))}
          {Object.entries(evaluation.eligibility).map(([key, e]) => (
            <Table.Tr key={key}>
              <Table.Td>{t.conditions[key] ?? e.requirement}</Table.Td>
              <Table.Td>
                <Badge size="sm" variant="light" color={ELIGIBILITY_COLORS[e.status]}>
                  {t.eligibility[e.status]}
                </Badge>
              </Table.Td>
            </Table.Tr>
          ))}
        </Table.Tbody>
      </Table>
      <Text size="xs" c="dimmed">
        {t.documents.aiNotice}
      </Text>
    </Stack>
  );
}
