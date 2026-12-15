import { Anchor, Badge, Card, Center, Group, Loader, Paper, SegmentedControl, Select, SimpleGrid, Stack, Table, Tabs, Text, TextInput } from "@mantine/core";
import { useEffect, useState } from "react";
import { Link } from "react-router-dom";

import { api } from "../api/client";
import type { ApplicationsByStatus, DormitoryDetail, DormitorySummary, OccupancyReport, Placement, Room } from "../api/types";
import { ErrorAlert, PageHeader, StatusBadge } from "../components/common";
import { OccupancyBar } from "./AdminDormitoriesPage";

export function AdminReportsPage() {
  return (
    <Stack maw={1000}>
      <PageHeader title="Reports" description="Who lives where, how full the dormitories are, and where the applications stand." />
      <Tabs defaultValue="floor" keepMounted={false}>
        <Tabs.List mb="md">
          <Tabs.Tab value="floor">Floor plan</Tabs.Tab>
          <Tabs.Tab value="occupancy">Occupancy</Tabs.Tab>
          <Tabs.Tab value="applications">Applications by status</Tabs.Tab>
        </Tabs.List>
        <Tabs.Panel value="floor"><FloorPlanReport /></Tabs.Panel>
        <Tabs.Panel value="occupancy"><OccupancyReportView /></Tabs.Panel>
        <Tabs.Panel value="applications"><ApplicationsReport /></Tabs.Panel>
      </Tabs>
    </Stack>
  );
}

/** FR-31: applications per status, optionally only those created in a period. */
function ApplicationsReport() {
  const [from, setFrom] = useState("");
  const [to, setTo] = useState("");
  const [report, setReport] = useState<ApplicationsByStatus | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    setError(null);
    api.applicationsByStatus({ created_from: from, created_to: to }).then(setReport).catch(setError);
  }, [from, to]);

  return (
    <Stack>
      <Group align="flex-end">
        <TextInput type="date" label="Created from" value={from} onChange={(e) => setFrom(e.currentTarget.value)} />
        <TextInput type="date" label="Created to" value={to} onChange={(e) => setTo(e.currentTarget.value)} />
      </Group>
      <ErrorAlert error={error} />
      {report && (
        <Card withBorder padding={0} maw={480}>
          <Table verticalSpacing="sm">
            <Table.Tbody>
              {report.statuses.map((s) => (
                <Table.Tr key={s.status}>
                  <Table.Td><StatusBadge status={s.status} /></Table.Td>
                  <Table.Td ta="right">{s.count}</Table.Td>
                </Table.Tr>
              ))}
              <Table.Tr>
                <Table.Td fw={600}>Total</Table.Td>
                <Table.Td ta="right" fw={600}>{report.total}</Table.Td>
              </Table.Tr>
            </Table.Tbody>
          </Table>
        </Card>
      )}
    </Stack>
  );
}

/** FR-32: free and occupied places per dormitory. */
function OccupancyReportView() {
  const [report, setReport] = useState<OccupancyReport | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api.occupancyReport().then(setReport).catch(setError);
  }, []);

  if (!report) return error ? <ErrorAlert error={error} /> : <Center p="xl"><Loader /></Center>;
  const rows = [...report.dormitories.map((d) => ({ ...d, key: d.id })), { key: "total", name: "Total", ...report.totals }];

  return (
    <Card withBorder padding={0}>
      <Table.ScrollContainer minWidth={560}>
        <Table verticalSpacing="sm">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Dormitory</Table.Th>
              <Table.Th ta="right">Places</Table.Th>
              <Table.Th ta="right">Occupied</Table.Th>
              <Table.Th ta="right">Free</Table.Th>
              <Table.Th w={160}>Filled</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {rows.map((r) => (
              <Table.Tr key={r.key} fw={r.key === "total" ? 600 : undefined}>
                <Table.Td>{r.name}</Table.Td>
                <Table.Td ta="right">{r.capacity}</Table.Td>
                <Table.Td ta="right">{r.occupied}</Table.Td>
                <Table.Td ta="right">{r.free}</Table.Td>
                <Table.Td><OccupancyBar capacity={r.capacity} occupied={r.occupied} /></Table.Td>
              </Table.Tr>
            ))}
          </Table.Tbody>
        </Table>
      </Table.ScrollContainer>
    </Card>
  );
}

/** The floor a room is on, from its number: 305 is on floor 3, 1204 on floor 12. */
function floorOf(room: Room): string {
  const digits = room.number.match(/^\d+/)?.[0] ?? "";
  return digits.length >= 3 ? String(Math.floor(Number(digits) / 100)) : "Other";
}

/** One floor of a dormitory: every room, its beds and who sleeps in them. */
function FloorPlanReport() {
  const [dormitories, setDormitories] = useState<DormitorySummary[] | null>(null);
  const [dormitoryId, setDormitoryId] = useState<string | null>(null);
  const [dormitory, setDormitory] = useState<DormitoryDetail | null>(null);
  const [residents, setResidents] = useState<Placement[]>([]);
  const [floor, setFloor] = useState<string | null>(null);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api.listDormitories().then((list) => {
      setDormitories(list);
      setDormitoryId(list[0]?.id ?? null);
    }).catch(setError);
  }, []);

  useEffect(() => {
    if (!dormitoryId) return;
    setDormitory(null);
    setFloor(null);
    Promise.all([api.getDormitory(dormitoryId), api.listPlacements({ dormitory_id: dormitoryId, active_only: true })])
      .then(([detail, placements]) => {
        setDormitory(detail);
        setResidents(placements);
      })
      .catch(setError);
  }, [dormitoryId]);

  if (error) return <ErrorAlert error={error} />;
  if (!dormitories) return <Center p="xl"><Loader /></Center>;
  if (dormitories.length === 0) return <Text c="dimmed">No dormitories yet.</Text>;

  const floors = dormitory ? [...new Set(dormitory.room_list.map(floorOf))].sort((a, b) => Number(a === "Other") - Number(b === "Other") || Number(a) - Number(b)) : [];
  const shown = floor && floors.includes(floor) ? floor : floors[0];
  const rooms = (dormitory?.room_list ?? [])
    .filter((r) => floorOf(r) === shown)
    .sort((a, b) => a.number.localeCompare(b.number, undefined, { numeric: true }));

  return (
    <Stack>
      <Group align="flex-end">
        <Select
          label="Dormitory"
          data={dormitories.map((d) => ({ value: d.id, label: d.name }))}
          value={dormitoryId}
          onChange={setDormitoryId}
          allowDeselect={false}
          w={260}
        />
        {floors.length > 0 && (
          <Stack gap={4}>
            <Text size="sm" fw={500}>Floor</Text>
            <SegmentedControl
              data={floors.map((f) => ({ value: f, label: f === "Other" ? f : `Floor ${f}` }))}
              value={shown}
              onChange={setFloor}
            />
          </Stack>
        )}
      </Group>

      {!dormitory && <Center p="xl"><Loader /></Center>}
      {dormitory && rooms.length === 0 && <Text c="dimmed">This dormitory has no rooms yet.</Text>}
      {rooms.length > 0 && (
        <>
          <Group gap="md">
            <Legend color="green" label="Free" />
            <Legend color="orange" label="Partly taken" />
            <Legend color="red" label="Full" />
          </Group>
          <Paper withBorder p="md" radius="md">
            <SimpleGrid cols={{ base: 2, sm: 3, md: 5 }} spacing="sm">
              {rooms.map((room) => (
                <RoomTile key={room.id} room={room} residents={residents.filter((p) => p.room_id === room.id)} />
              ))}
            </SimpleGrid>
          </Paper>
        </>
      )}
    </Stack>
  );
}

function RoomTile({ room, residents }: { room: Room; residents: Placement[] }) {
  const color = room.occupied === 0 ? "green" : room.free === 0 ? "red" : "orange";
  const freeBeds = Array.from({ length: Math.max(room.free, 0) });

  return (
    <Card withBorder padding="sm" radius="sm" style={{ borderColor: `var(--mantine-color-${color}-6)`, borderWidth: 2 }}>
      <Group justify="space-between" mb={6} wrap="nowrap">
        <Text fw={700}>{room.number}</Text>
        <Badge size="xs" color={color} variant="light">{room.occupied}/{room.capacity}</Badge>
      </Group>
      <Stack gap={4}>
        {residents.map((p) => (
          <Anchor key={p.id} component={Link} to={`/admin/applications/${p.application_id}`} size="xs" lineClamp={1}>
            {p.student_name}
          </Anchor>
        ))}
        {freeBeds.map((_, i) => (
          <Text key={i} size="xs" c="dimmed">Free bed</Text>
        ))}
      </Stack>
    </Card>
  );
}

function Legend({ color, label }: { color: string; label: string }) {
  return (
    <Group gap={6}>
      <div style={{ width: 12, height: 12, borderRadius: 3, background: `var(--mantine-color-${color}-6)` }} />
      <Text size="xs" c="dimmed">{label}</Text>
    </Group>
  );
}
