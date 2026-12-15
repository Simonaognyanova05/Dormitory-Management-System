import { Alert, Anchor, Button, Card, Center, Group, Loader, Modal, SimpleGrid, Stack, Text, Textarea, Title } from "@mantine/core";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { ApplicationDetail, ApplicationStatus } from "../api/types";
import { ErrorAlert, PageHeader, StatusBadge, StatusHistory } from "../components/common";
import { DocumentsPanel } from "../components/DocumentsPanel";
import { PlacementPanel } from "../components/Placements";
import { formatDate, useT } from "../i18n";
import { ADMIN_ACTIONS } from "../labels";

type Action = (typeof ADMIN_ACTIONS)[ApplicationStatus][number];

function Field({ name, value }: { name: string; value: string | number | null }) {
  const t = useT();
  return (
    <div>
      <Text size="xs" c="dimmed">{t.fields[name] ?? name}</Text>
      <Text size="sm">{value ?? "—"}</Text>
    </div>
  );
}

export function AdminApplicationDetailPage() {
  const t = useT();
  const l = t.applications;
  const { id = "" } = useParams();
  const [application, setApplication] = useState<ApplicationDetail | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [pending, setPending] = useState<Action | null>(null);
  const [reason, setReason] = useState("");
  const [actionError, setActionError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    api.getApplication(id).then(setApplication).catch(setError);
  }, [id]);

  async function apply(action: Action) {
    setBusy(true);
    setActionError(null);
    try {
      setApplication(await api.changeStatus(id, action.target, reason.trim() || undefined));
      setPending(null);
      setReason("");
    } catch (e) {
      setActionError(e);
    } finally {
      setBusy(false);
    }
  }

  function choose(action: Action) {
    setActionError(null);
    setReason("");
    setPending(action);
  }

  const back = (
    <Anchor component={Link} to="/admin/applications" size="sm">
      {l.back}
    </Anchor>
  );

  if (!application) {
    return (
      <Stack>
        {back}
        {error ? <ErrorAlert error={error} /> : <Center p="xl"><Loader /></Center>}
      </Stack>
    );
  }

  const a = application.applicant;
  const actions = ADMIN_ACTIONS[application.status];

  return (
    <Stack maw={900}>
      {back}
      <PageHeader title={a.full_name} description={a.email}>
        <StatusBadge status={application.status} />
      </PageHeader>

      {actions.length > 0 && (
        <Group>
          {actions.map((action) => (
            <Button key={action.target} color={action.color} onClick={() => choose(action)}>
              {t.adminActions[action.target]}
            </Button>
          ))}
        </Group>
      )}
      {application.status === "needs_correction" && (
        <Alert color="orange" title={l.waitingCorrection}>{application.admin_note}</Alert>
      )}
      {application.decision_reason && (
        <Alert color={application.status === "approved" ? "green" : "red"} title={l.decisionReason}>
          {application.decision_reason}
        </Alert>
      )}

      <Card withBorder padding="lg">
        <Title order={4} mb="md">{l.applicantData}</Title>
        <SimpleGrid cols={{ base: 1, sm: 2 }}>
          <Field name="faculty_number" value={a.faculty_number} />
          <Field name="phone" value={a.phone} />
          <Field name="specialty" value={a.specialty} />
          <Field name="course" value={a.course} />
          <Field name="permanent_address" value={a.permanent_address} />
        </SimpleGrid>
      </Card>

      <PlacementPanel key={application.status} applicationId={application.id} approved={application.status === "approved"} />

      <DocumentsPanel applicationId={application.id} editable={false} />

      <Card withBorder padding="lg">
        <Title order={4} mb="md">{t.common.history}</Title>
        <Text size="sm" c="dimmed" mb="sm">
          {t.common.created(formatDate(application.created_at))}
          {application.submitted_at && t.common.submittedOn(formatDate(application.submitted_at))}
        </Text>
        <StatusHistory history={application.history} />
      </Card>

      <Modal opened={pending !== null} onClose={() => setPending(null)} title={pending && t.adminActions[pending.target]} centered>
        {pending && (
          <Stack>
            <ErrorAlert error={actionError} />
            <Textarea
              label={t.common.reason}
              description={pending.needsReason ? l.reasonRequired : l.reasonOptional}
              required={pending.needsReason}
              autosize
              minRows={3}
              maxLength={2000}
              value={reason}
              onChange={(e) => setReason(e.currentTarget.value)}
            />
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setPending(null)}>{t.common.cancel}</Button>
              <Button
                color={pending.color}
                loading={busy}
                disabled={pending.needsReason && !reason.trim()}
                onClick={() => apply(pending)}
              >
                {t.adminActions[pending.target]}
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </Stack>
  );
}
