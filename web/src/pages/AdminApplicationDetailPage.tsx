import { Alert, Anchor, Button, Card, Center, Group, Loader, Modal, SimpleGrid, Stack, Text, Textarea, Title } from "@mantine/core";
import { useEffect, useState } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { ApplicationDetail, ApplicationStatus } from "../api/types";
import { ErrorAlert, StatusBadge, StatusHistory } from "../components/common";
import { DocumentsPanel } from "../components/DocumentsPanel";
import { PlacementPanel } from "../components/Placements";
import { ADMIN_ACTIONS, FIELD_LABELS, formatDate } from "../labels";

type Action = (typeof ADMIN_ACTIONS)[ApplicationStatus][number];

function Field({ name, value }: { name: string; value: string | number | null }) {
  return (
    <div>
      <Text size="xs" c="dimmed">{FIELD_LABELS[name] ?? name}</Text>
      <Text size="sm">{value ?? "—"}</Text>
    </div>
  );
}

export function AdminApplicationDetailPage() {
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
      ← All applications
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
      <Group justify="space-between">
        <div>
          <Title order={2}>{a.full_name}</Title>
          <Text c="dimmed" size="sm">{a.email}</Text>
        </div>
        <StatusBadge status={application.status} />
      </Group>

      {actions.length > 0 && (
        <Group>
          {actions.map((action) => (
            <Button key={action.target} color={action.color} onClick={() => choose(action)}>
              {action.label}
            </Button>
          ))}
        </Group>
      )}
      {application.status === "needs_correction" && (
        <Alert color="orange" title="Waiting for the student's correction">{application.admin_note}</Alert>
      )}
      {application.decision_reason && (
        <Alert color={application.status === "approved" ? "green" : "red"} title="Decision reason">
          {application.decision_reason}
        </Alert>
      )}

      <Card withBorder padding="lg">
        <Title order={4} mb="md">Applicant's data</Title>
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
        <Title order={4} mb="md">History</Title>
        <Text size="sm" c="dimmed" mb="sm">
          Created {formatDate(application.created_at)}
          {application.submitted_at && ` · submitted ${formatDate(application.submitted_at)}`}
        </Text>
        <StatusHistory history={application.history} />
      </Card>

      <Modal opened={pending !== null} onClose={() => setPending(null)} title={pending?.label} centered>
        {pending && (
          <Stack>
            <ErrorAlert error={actionError} />
            <Textarea
              label="Reason"
              description={pending.needsReason ? "Required. The student sees it." : "Optional. The student sees it."}
              required={pending.needsReason}
              autosize
              minRows={3}
              maxLength={2000}
              value={reason}
              onChange={(e) => setReason(e.currentTarget.value)}
            />
            <Group justify="flex-end">
              <Button variant="default" onClick={() => setPending(null)}>Cancel</Button>
              <Button
                color={pending.color}
                loading={busy}
                disabled={pending.needsReason && !reason.trim()}
                onClick={() => apply(pending)}
              >
                {pending.label}
              </Button>
            </Group>
          </Stack>
        )}
      </Modal>
    </Stack>
  );
}
