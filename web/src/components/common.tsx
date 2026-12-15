import { Alert, Badge, Group, List, Text, Timeline, Title } from "@mantine/core";
import type { ReactNode } from "react";

import { ApiError } from "../api/client";
import type { ApplicationStatus, StatusHistoryEntry } from "../api/types";
import { FIELD_LABELS, STATUS_COLORS, STATUS_LABELS, formatDate } from "../labels";

export function StatusBadge({ status }: { status: ApplicationStatus }) {
  return (
    <Badge color={STATUS_COLORS[status]} variant="light" size="md" tt="none" style={{ flexShrink: 0, overflow: "visible" }}>
      {STATUS_LABELS[status]}
    </Badge>
  );
}

export function ErrorAlert({ error, title = "Something went wrong" }: { error: unknown; title?: string }) {
  if (!error) return null;
  const apiError = error instanceof ApiError ? error : null;
  const message = apiError?.message ?? (error instanceof Error ? error.message : String(error));
  const lines = [
    ...(apiError?.fields ?? []).map((f) => `${FIELD_LABELS[f.field] ?? f.field}: ${f.message}`),
    ...(apiError?.missing ?? []).map((m) => m.message),
  ];
  return (
    <Alert color="red" title={title} variant="light">
      <Text size="sm">{message}</Text>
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
  if (history.length === 0) return <Text c="dimmed">No changes yet.</Text>;
  return (
    <Timeline active={history.length - 1} bulletSize={16} lineWidth={2}>
      {history.map((entry, index) => (
        <Timeline.Item key={index} title={STATUS_LABELS[entry.to_status]}>
          <Text size="xs" c="dimmed">
            {formatDate(entry.changed_at)}
          </Text>
          {entry.reason && <Text size="sm">Reason: {entry.reason}</Text>}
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
