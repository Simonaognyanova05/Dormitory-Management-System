import { Card, Center, Group, Loader, Pagination, Stack, Text } from "@mantine/core";
import { useEffect, useState } from "react";

import { api } from "../api/client";
import type { NotificationPage } from "../api/types";
import { ErrorAlert, PageHeader } from "../components/common";
import { formatDate } from "../labels";

const PAGE_SIZE = 20;

export function NotificationsPage() {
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
      <PageHeader title="Notifications" description="Changes to your application." />
      <ErrorAlert error={error} />
      {!data && !error && (
        <Center p="xl">
          <Loader />
        </Center>
      )}
      {data?.items.length === 0 && <Text c="dimmed">No notifications yet.</Text>}
      {data?.items.map((n) => (
        <Card key={n.id} withBorder padding="md" bg={n.read_at ? undefined : "var(--mantine-primary-color-light)"}>
          <Text size="sm" fw={n.read_at ? undefined : 500}>{n.message}</Text>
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
