import { Anchor, Button, Card, Center, Group, Loader, NumberInput, SimpleGrid, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useCallback, useEffect, useState, type FormEvent } from "react";
import { Link, useParams } from "react-router-dom";

import { api } from "../api/client";
import type { DormitoryDetail, Placement, Room } from "../api/types";
import { ErrorAlert } from "../components/common";
import { PlacementActions, formatDay } from "../components/Placements";
import { OccupancyBar } from "./AdminDormitoriesPage";

export function AdminDormitoryDetailPage() {
  const { id = "" } = useParams();
  const [dormitory, setDormitory] = useState<DormitoryDetail | null>(null);
  const [residents, setResidents] = useState<Placement[]>([]);
  const [error, setError] = useState<unknown>(null);

  const load = useCallback(() => {
    api.getDormitory(id).then(setDormitory).catch(setError);
    api.listPlacements({ dormitory_id: id, active_only: true }).then(setResidents).catch(setError);
  }, [id]);

  useEffect(load, [load]);

  const back = <Anchor component={Link} to="/admin/dormitories" size="sm">← All dormitories</Anchor>;
  if (!dormitory) {
    return <Stack>{back}{error ? <ErrorAlert error={error} /> : <Center p="xl"><Loader /></Center>}</Stack>;
  }

  return (
    <Stack maw={1000}>
      {back}
      <div>
        <Title order={2}>{dormitory.name}</Title>
        {dormitory.address && <Text c="dimmed" size="sm">{dormitory.address}</Text>}
      </div>
      <SimpleGrid cols={{ base: 2, sm: 4 }}>
        <Stat label="Rooms" value={dormitory.rooms} />
        <Stat label="Places" value={dormitory.capacity} />
        <Stat label="Occupied" value={dormitory.occupied} />
        <Stat label="Free" value={dormitory.free} />
      </SimpleGrid>

      <Card withBorder padding="lg">
        <Title order={4} mb="md">Rooms</Title>
        <ErrorAlert error={error} />
        <Table verticalSpacing="xs">
          <Table.Thead>
            <Table.Tr>
              <Table.Th>Room</Table.Th>
              <Table.Th w={180}>Capacity</Table.Th>
              <Table.Th>Occupied</Table.Th>
              <Table.Th w={140}>Occupancy</Table.Th>
            </Table.Tr>
          </Table.Thead>
          <Table.Tbody>
            {dormitory.room_list.map((room) => (
              <RoomRow key={room.id} dormitoryId={dormitory.id} room={room} onChanged={load} />
            ))}
          </Table.Tbody>
        </Table>
        <AddRoom dormitoryId={dormitory.id} onAdded={load} />
      </Card>

      <Card withBorder padding="lg">
        <Title order={4} mb="md">Residents</Title>
        {residents.length === 0 ? (
          <Text c="dimmed" size="sm">Nobody is placed here yet. Students are placed from their approved application.</Text>
        ) : (
          <Table verticalSpacing="xs">
            <Table.Tbody>
              {residents.map((p) => (
                <Table.Tr key={p.id}>
                  <Table.Td>
                    <Anchor component={Link} to={`/admin/applications/${p.application_id}`} size="sm">{p.student_name}</Anchor>
                  </Table.Td>
                  <Table.Td>Room {p.room_number}</Table.Td>
                  <Table.Td>since {formatDay(p.start_date)}</Table.Td>
                  <Table.Td><PlacementActions placement={p} onChanged={load} /></Table.Td>
                </Table.Tr>
              ))}
            </Table.Tbody>
          </Table>
        )}
      </Card>
    </Stack>
  );
}

function Stat({ label, value }: { label: string; value: number }) {
  return (
    <Card withBorder padding="sm">
      <Text size="xs" c="dimmed">{label}</Text>
      <Text size="xl" fw={600}>{value}</Text>
    </Card>
  );
}

function RoomRow({ dormitoryId, room, onChanged }: { dormitoryId: string; room: Room; onChanged: () => void }) {
  const [capacity, setCapacity] = useState<number | string>(room.capacity);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const changed = Number(capacity) !== room.capacity;

  async function save() {
    setBusy(true);
    setError(null);
    try {
      await api.updateRoom(dormitoryId, room.id, { capacity: Number(capacity) });
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Table.Tr>
        <Table.Td fw={500}>{room.number}</Table.Td>
        <Table.Td>
          <Group gap="xs" wrap="nowrap">
            <NumberInput size="xs" w={70} min={1} max={20} allowDecimal={false} value={capacity} onChange={setCapacity} />
            {changed && <Button size="xs" loading={busy} onClick={save}>Save</Button>}
          </Group>
        </Table.Td>
        <Table.Td>{room.occupied} / {room.capacity}</Table.Td>
        <Table.Td><OccupancyBar capacity={room.capacity} occupied={room.occupied} /></Table.Td>
      </Table.Tr>
      {error ? (
        <Table.Tr>
          <Table.Td colSpan={4}><ErrorAlert error={error} title="Could not change the room" /></Table.Td>
        </Table.Tr>
      ) : null}
    </>
  );
}

function AddRoom({ dormitoryId, onAdded }: { dormitoryId: string; onAdded: () => void }) {
  const [number, setNumber] = useState("");
  const [capacity, setCapacity] = useState<number | string>(2);
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function add(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      await api.addRoom(dormitoryId, number.trim(), Number(capacity));
      setNumber("");
      onAdded();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <form onSubmit={add}>
      <Stack gap="xs" mt="md">
        <ErrorAlert error={error} title="Could not add the room" />
        <Group align="flex-end">
          <TextInput label="Room number" required maxLength={20} w={140} value={number}
            onChange={(e) => setNumber(e.currentTarget.value)} />
          <NumberInput label="Places" min={1} max={20} allowDecimal={false} w={100} value={capacity} onChange={setCapacity} />
          <Button type="submit" variant="default" loading={busy} disabled={!number.trim()}>Add room</Button>
        </Group>
      </Stack>
    </form>
  );
}
