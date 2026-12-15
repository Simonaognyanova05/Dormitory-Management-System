import { Card, Center, Group, Loader, Pagination, Stack, Text } from "@mantine/core";
import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { Notification, NotificationPage } from "../api/types";
import { ErrorAlert, PageHeader } from "../components/common";
import { formatDate, useT } from "../i18n";
import type { Messages } from "../i18n/en";

const PAGE_SIZE = 20;

function messageOf(t: Messages, n: Notification): string {
  if (!n.status) return n.message;
  const text = t.notifications.byStatus[n.status]
    ?? t.notifications.other(t.status[n.status as keyof Messages["status"]] ?? n.status);
  return n.reason ? `${text} ${t.common.reasonLine(n.reason)}` : text;
}

export function NotificationsPage() {
  const t = useT();
  const [page, setPage] = useState(1);
  const [data, setData] = useState<NotificationPage | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    let current = true;
    setError(null);
    api
      .listNotifications({ page, page_size: PAGE_SIZE })
      .then((result) => {
        if (!current) return;
        setData(result);
        if (result.unread > 0) return api.markNotificationsRead();
      })
      .catch((e) => current && setError(e));
    return () => {
      current = false;
    };
  }, [page]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <Stack maw={720}>
      <PageHeader title={t.notifications.title} description={t.notifications.description} />
      <ErrorAlert error={error} />
      {!data && !error && (
        <Center p="xl">
          <Loader />
        </Center>
      )}
      {data?.items.length === 0 && <Text c="dimmed">{t.notifications.none}</Text>}
      {data?.items.map((n) => (
        <Card key={n.id} withBorder padding="md" bg={n.read_at ? undefined : "var(--mantine-primary-color-light)"}>
          <Text size="sm" fw={n.read_at ? undefined : 500}>{messageOf(t, n)}</Text>
          <Text size="xs" c="dimmed">{formatDate(n.created_at)}</Text>
        </Card>
      ))}
      {data && pages > 1 && (
        <Group justify="flex-end">
          <Pagination total={pages} value={page} onChange={setPage} />
        </Group>
      )}
    </Stack>
  );
}
