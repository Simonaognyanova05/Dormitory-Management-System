import { Card, Center, Group, Loader, Pagination, Select, Stack, Table, Text, TextInput } from "@mantine/core";
import { useDebouncedValue } from "@mantine/hooks";
import { useEffect, useState } from "react";
import { useNavigate, useSearchParams } from "react-router-dom";

import { api } from "../api/client";
import { APPLICATION_STATUSES, type ApplicationStatus, type ApplicationSummary, type Page } from "../api/types";
import { ErrorAlert, PageHeader, StatusBadge } from "../components/common";
import { STATUS_LABELS, formatDate } from "../labels";

const PAGE_SIZE = 20;

export function AdminApplicationsPage() {
  const navigate = useNavigate();
  // Filters live in the address, so going back from a detail page keeps them.
  const [params, setParams] = useSearchParams();
  const status = (params.get("status") as ApplicationStatus | null) ?? undefined;
  const page = Number(params.get("page") ?? 1);
  const [search, setSearch] = useState(params.get("q") ?? "");
  const [q] = useDebouncedValue(search.trim(), 300);

  const [data, setData] = useState<Page<ApplicationSummary> | null>(null);
  const [error, setError] = useState<unknown>(null);

  function update(changes: Record<string, string | undefined>) {
    const next = new URLSearchParams(params);
    for (const [key, value] of Object.entries(changes)) {
      if (value) next.set(key, value);
      else next.delete(key);
    }
    setParams(next, { replace: true });
  }

  useEffect(() => {
    if (q !== (params.get("q") ?? "")) update({ q: q || undefined, page: undefined });
  }, [q]);

  useEffect(() => {
    let current = true;
    setError(null);
    api
      .listApplications({ status, q: params.get("q") ?? undefined, page, page_size: PAGE_SIZE })
      .then((result) => current && setData(result))
      .catch((e) => current && setError(e));
    return () => {
      current = false;
    };
  }, [params]);

  const pages = data ? Math.max(1, Math.ceil(data.total / PAGE_SIZE)) : 1;

  return (
    <Stack>
      <PageHeader title="Applications" description="Search, filter and review the students' applications." />
      <Group align="flex-end">
        <TextInput
          label="Search"
          placeholder="Name, email or faculty number"
          value={search}
          onChange={(e) => setSearch(e.currentTarget.value)}
          w={{ base: "100%", sm: 320 }}
          maxLength={100}
        />
        <Select
          label="Status"
          placeholder="All"
          clearable
          data={APPLICATION_STATUSES.map((s) => ({ value: s, label: STATUS_LABELS[s] }))}
          value={status ?? null}
          onChange={(value) => update({ status: value ?? undefined, page: undefined })}
          w={{ base: "100%", sm: 220 }}
        />
      </Group>

      <ErrorAlert error={error} />
      {!data && !error && (
        <Center p="xl">
          <Loader />
        </Center>
      )}
      {data && (
        <Card withBorder padding={0}>
          <Table.ScrollContainer minWidth={760}>
            <Table highlightOnHover verticalSpacing="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>Student</Table.Th>
                  <Table.Th>Status</Table.Th>
                  <Table.Th>Submitted</Table.Th>
                  <Table.Th>Last change</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {data.items.map((item) => (
                  <Table.Tr
                    key={item.id}
                    style={{ cursor: "pointer" }}
                    onClick={() => navigate(`/admin/applications/${item.id}`)}
                  >
                    <Table.Td>
                      <Text size="sm" fw={500}>{item.student.full_name}</Text>
                      <Text size="xs" c="dimmed">{item.student.email}</Text>
                    </Table.Td>
                    <Table.Td><StatusBadge status={item.status} /></Table.Td>
                    <Table.Td>{formatDate(item.submitted_at)}</Table.Td>
                    <Table.Td>{formatDate(item.updated_at)}</Table.Td>
                  </Table.Tr>
                ))}
                {data.items.length === 0 && (
                  <Table.Tr>
                    <Table.Td colSpan={4}>
                      <Text c="dimmed" ta="center" p="md">No applications match.</Text>
                    </Table.Td>
                  </Table.Tr>
                )}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Card>
      )}
      {data && pages > 1 && (
        <Group justify="space-between">
          <Text size="sm" c="dimmed">{data.total} applications</Text>
          <Pagination total={pages} value={page} onChange={(p) => update({ page: String(p) })} />
        </Group>
      )}
    </Stack>
  );
}
