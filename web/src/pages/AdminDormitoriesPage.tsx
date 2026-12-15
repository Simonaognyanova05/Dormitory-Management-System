import { Button, Card, Center, Group, Loader, Progress, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { DormitorySummary } from "../api/types";
import { ErrorAlert, PageHeader } from "../components/common";
import { useT } from "../i18n";

export function OccupancyBar({ capacity, occupied }: { capacity: number; occupied: number }) {
  const percent = capacity ? Math.round((occupied / capacity) * 100) : 0;
  return <Progress value={percent} color={percent >= 100 ? "red" : percent >= 80 ? "orange" : "green"} size="sm" />;
}

export function AdminDormitoriesPage() {
  const t = useT();
  const navigate = useNavigate();
  const [dormitories, setDormitories] = useState<DormitorySummary[] | null>(null);
  const [error, setError] = useState<unknown>(null);
  const [name, setName] = useState("");
  const [address, setAddress] = useState("");
  const [busy, setBusy] = useState(false);
  const [createError, setCreateError] = useState<unknown>(null);

  const load = useCallback(() => {
    api.listDormitories().then(setDormitories).catch(setError);
  }, []);

  useEffect(load, [load]);

  async function create(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setCreateError(null);
    try {
      const created = await api.createDormitory(name.trim(), address.trim());
      navigate(`/admin/dormitories/${created.id}`);
    } catch (e) {
      setCreateError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <Stack maw={1000}>
      <PageHeader title={t.nav.dormitories} description={t.dormitories.description} />
      <ErrorAlert error={error} />
      {!dormitories && !error && <Center p="xl"><Loader /></Center>}
      {dormitories && (
        <Card withBorder padding={0}>
          <Table.ScrollContainer minWidth={600}>
            <Table highlightOnHover verticalSpacing="sm">
              <Table.Thead>
                <Table.Tr>
                  <Table.Th>{t.common.dormitory}</Table.Th>
                  <Table.Th>{t.common.rooms}</Table.Th>
                  <Table.Th>{t.common.places}</Table.Th>
                  <Table.Th>{t.common.free}</Table.Th>
                  <Table.Th w={160}>{t.common.occupancy}</Table.Th>
                </Table.Tr>
              </Table.Thead>
              <Table.Tbody>
                {dormitories.map((d) => (
                  <Table.Tr key={d.id} style={{ cursor: "pointer" }} onClick={() => navigate(`/admin/dormitories/${d.id}`)}>
                    <Table.Td>
                      <Text size="sm" fw={500}>{d.name}</Text>
                      {d.address && <Text size="xs" c="dimmed">{d.address}</Text>}
                    </Table.Td>
                    <Table.Td>{d.rooms}</Table.Td>
                    <Table.Td>{d.occupied} / {d.capacity}</Table.Td>
                    <Table.Td>{d.free}</Table.Td>
                    <Table.Td><OccupancyBar capacity={d.capacity} occupied={d.occupied} /></Table.Td>
                  </Table.Tr>
                ))}
                {dormitories.length === 0 && (
                  <Table.Tr>
                    <Table.Td colSpan={5}><Text c="dimmed" ta="center" p="md">{t.dormitories.none}</Text></Table.Td>
                  </Table.Tr>
                )}
              </Table.Tbody>
            </Table>
          </Table.ScrollContainer>
        </Card>
      )}

      <Card withBorder padding="lg">
        <Title order={4} mb="md">{t.dormitories.add}</Title>
        <form onSubmit={create}>
          <Stack>
            <ErrorAlert error={createError} title={t.dormitories.addFailed} />
            <Group align="flex-end" grow>
              <TextInput label={t.fields.name} required maxLength={100} value={name} onChange={(e) => setName(e.currentTarget.value)} />
              <TextInput label={t.fields.address} maxLength={300} value={address} onChange={(e) => setAddress(e.currentTarget.value)} />
            </Group>
            <Group>
              <Button type="submit" loading={busy} disabled={!name.trim()}>{t.dormitories.addButton}</Button>
            </Group>
          </Stack>
        </form>
      </Card>
    </Stack>
  );
}
