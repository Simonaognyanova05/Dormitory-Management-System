import { Alert, Button, Card, Center, Group, Loader, Stack, Stepper, Text, ThemeIcon, Title } from "@mantine/core";
import { IconHomePlus } from "@tabler/icons-react";
import { useCallback, useEffect, useState } from "react";

import { api, ApiError } from "../api/client";
import type { ApplicationDetail, ApplicationStatus } from "../api/types";
import { ApplicantForm, changesBetween, valuesFrom, type ApplicantValues } from "../components/ApplicantForm";
import { ErrorAlert, PageHeader, StatusBadge, StatusHistory } from "../components/common";
import { DocumentsPanel } from "../components/DocumentsPanel";
import { MyPlacement } from "../components/Placements";
import { STATUS_LABELS, formatDate } from "../labels";

/** Which step of the process the application is on: fill in, submitted, under review, decided. */
const STEP: Record<ApplicationStatus, number> = {
  draft: 0, needs_correction: 0, submitted: 1, under_review: 2, approved: 4, rejected: 4,
};

function Progress({ status }: { status: ApplicationStatus }) {
  const rejected = status === "rejected";
  return (
    <Card>
      <Stepper active={STEP[status]} size="sm" color={rejected ? "red" : undefined} allowNextStepsSelect={false}>
        <Stepper.Step label="Fill in" description={status === "needs_correction" ? "Correction asked" : "Details and documents"} />
        <Stepper.Step label="Submitted" description="Waiting for review" />
        <Stepper.Step label="Under review" description="Checked by the office" />
        <Stepper.Step label="Decision" description={rejected ? "Rejected" : status === "approved" ? "Approved" : "Approved or rejected"} />
      </Stepper>
    </Card>
  );
}

export function MyApplicationPage() {
  // undefined: loading; null: the student has no application yet.
  const [application, setApplication] = useState<ApplicationDetail | null | undefined>(undefined);
  const [values, setValues] = useState<ApplicantValues | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState<"create" | "save" | "submit" | null>(null);
  const [saved, setSaved] = useState(false);

  const show = useCallback((detail: ApplicationDetail) => {
    setApplication(detail);
    setValues(valuesFrom(detail.applicant));
  }, []);

  const load = useCallback(async () => {
    try {
      // The newest application is first; older ones can only be rejected ones.
      const page = await api.listApplications({ page_size: 1 });
      if (page.items.length === 0) setApplication(null);
      else show(await api.getApplication(page.items[0].id));
    } catch (e) {
      setError(e);
    }
  }, [show]);

  useEffect(() => {
    load();
  }, [load]);

  async function run(kind: "create" | "save" | "submit", action: () => Promise<void>) {
    setBusy(kind);
    setError(null);
    setSaved(false);
    try {
      await action();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(null);
    }
  }

  const create = () => run("create", async () => show(await api.createApplication()));

  const refresh = async () => {
    if (!application) return;
    let detail: ApplicationDetail;
    try {
      detail = await api.getApplication(application.id);
    } catch (e) {
      setError(e);
      return;
    }
    const saved = valuesFrom(application.applicant);
    const fresh = valuesFrom(detail.applicant);
    setApplication(detail);
    setValues((current) => {
      if (!current) return fresh;
      const merged = { ...fresh };
      for (const key of Object.keys(saved) as (keyof ApplicantValues)[]) {
        if (current[key] !== saved[key]) (merged as Record<string, unknown>)[key] = current[key];
      }
      return merged;
    });
  };

  const changes = application && values ? changesBetween(valuesFrom(application.applicant), values) : {};
  const dirty = Object.keys(changes).length > 0;

  const save = () =>
    run("save", async () => {
      if (!application) return;
      show(await api.updateApplication(application.id, changes));
      setSaved(true);
    });

  // Unsaved changes are saved first, so the student never submits old data.
  const submit = () =>
    run("submit", async () => {
      if (!application) return;
      if (dirty) show(await api.updateApplication(application.id, changes));
      show(await api.submitApplication(application.id));
    });

  if (application === undefined) {
    return error ? <ErrorAlert error={error} /> : <Center p="xl"><Loader /></Center>;
  }

  if (application === null) {
    return (
      <Stack maw={720}>
        <PageHeader title="My application" />
        <ErrorAlert error={error} />
        <Card p={40}>
          <Stack align="center" ta="center" gap="sm">
            <ThemeIcon size={64} radius="xl" variant="light">
              <IconHomePlus size={34} stroke={1.5} />
            </ThemeIcon>
            <Title order={3}>Apply for a dormitory place</Title>
            <Text c="dimmed" maw={420}>
              Fill in your details, upload your student status certificate and submit. You can follow every
              step here.
            </Text>
            <Button size="md" mt="sm" onClick={create} loading={busy === "create"}>
              Start an application
            </Button>
          </Stack>
        </Card>
      </Stack>
    );
  }

  const apiError = error instanceof ApiError ? error : null;
  const missing = new Set(apiError?.missing.map((m) => m.name) ?? []);

  return (
    <Stack maw={900}>
      <PageHeader title="My application" description={`Started ${formatDate(application.created_at)}`}>
        <StatusBadge status={application.status} />
      </PageHeader>
      <Progress status={application.status} />

      {application.status === "needs_correction" && application.admin_note && (
        <Alert color="orange" title="The administration asks for a correction">
          {application.admin_note}
        </Alert>
      )}
      {application.status === "approved" && <MyPlacement />}
      {application.status === "approved" && (
        <Alert color="green" title="Your application is approved">
          {application.decision_reason}
        </Alert>
      )}
      {application.status === "rejected" && (
        <Alert color="red" title="Your application was rejected">
          <Text size="sm">{application.decision_reason}</Text>
          <Button mt="sm" size="xs" variant="white" color="red" onClick={create} loading={busy === "create"}>
            Start a new application
          </Button>
        </Alert>
      )}

      <ErrorAlert error={error} title={apiError?.code === "incomplete_application" ? "Not ready to submit" : undefined} />
      {saved && <Alert color="green" withCloseButton onClose={() => setSaved(false)}>Saved.</Alert>}

      <Card>
        <Title order={4} mb="md">Your details</Title>
        {values && (
          <ApplicantForm
            values={values}
            onChange={setValues}
            readOnly={!application.editable}
            email={application.applicant.email}
            fieldErrors={apiError?.fields}
            missing={missing}
          />
        )}
        {!application.editable && (
          <Text size="sm" c="dimmed" mt="md">
            The application cannot be changed while it is {STATUS_LABELS[application.status].toLowerCase()}.
          </Text>
        )}
      </Card>

      <DocumentsPanel applicationId={application.id} editable={application.editable} onConfirmed={refresh} />

      {application.editable && (
        <Group justify="flex-end">
          <Button variant="default" onClick={save} disabled={!dirty} loading={busy === "save"}>
            Save
          </Button>
          <Button onClick={submit} loading={busy === "submit"}>
            {application.status === "needs_correction" ? "Submit again" : "Submit application"}
          </Button>
        </Group>
      )}

      <Card>
        <Title order={4} mb="md">History</Title>
        <Text size="sm" c="dimmed" mb="sm">
          Created {formatDate(application.created_at)}
          {application.submitted_at && ` · submitted ${formatDate(application.submitted_at)}`}
        </Text>
        <StatusHistory history={application.history} />
      </Card>
    </Stack>
  );
}
