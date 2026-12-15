import { Alert, Badge, Group, List, Text, Timeline, Title } from "@mantine/core";
import type { ReactNode } from "react";

import { ApiError } from "../api/client";
import type { ApplicationStatus, StatusHistoryEntry } from "../api/types";
import { errorMessage, fieldErrorMessage, formatDate, missingMessage, useT } from "../i18n";
import { STATUS_COLORS } from "../labels";

export function StatusBadge({ status }: { status: ApplicationStatus }) {
  const t = useT();
  return (
    <Badge color={STATUS_COLORS[status]} variant="light" size="md" tt="none" style={{ flexShrink: 0, overflow: "visible" }}>
      {t.status[status]}
    </Badge>
  );
}

export function ErrorAlert({ error, title }: { error: unknown; title?: string }) {
  const t = useT();
  if (!error) return null;
  const apiError = error instanceof ApiError ? error : null;
  const lines = [
    ...(apiError?.fields ?? []).map((f) => `${t.fields[f.field] ?? f.field}: ${fieldErrorMessage(t, f)}`),
    ...(apiError?.missing ?? []).map((m) => missingMessage(t, m)),
  ];
  return (
    <Alert color="red" title={title ?? t.common.somethingWrong} variant="light">
      <Text size="sm">{errorMessage(t, error)}</Text>
      {lines.length > 0 && (
        <List size="sm" mt="xs">
          {lines.map((line) => (
            <List.Item key={line}>{line}</List.Item>
          ))}
        </List>
      )}
    </Alert>
  );
}

export function StatusHistory({ history }: { history: StatusHistoryEntry[] }) {
  const t = useT();
  if (history.length === 0) return <Text c="dimmed">{t.common.noChanges}</Text>;
  return (
    <Timeline active={history.length - 1} bulletSize={16} lineWidth={2}>
      {history.map((entry, index) => (
        <Timeline.Item key={index} title={t.status[entry.to_status]}>
          <Text size="xs" c="dimmed">
            {formatDate(entry.changed_at)}
          </Text>
          {entry.reason && <Text size="sm">{t.common.reasonLine(entry.reason)}</Text>}
        </Timeline.Item>
      ))}
    </Timeline>
  );
}

/** The title row of a page: title, a short description and optional actions on the right. */
export function PageHeader({ title, description, children }: { title: ReactNode; description?: ReactNode; children?: ReactNode }) {
  return (
    <Group justify="space-between" align="flex-end" wrap="wrap" gap="sm">
      <div>
        <Title order={2}>{title}</Title>
        {description && <Text c="dimmed" size="sm" mt={4}>{description}</Text>}
      </div>
      {children && <Group gap="sm">{children}</Group>}
    </Group>
  );
}
