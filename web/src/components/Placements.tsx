import { Badge, Button, Card, Group, Modal, Select, Stack, Table, Text, TextInput, Title } from "@mantine/core";
import { useCallback, useEffect, useState } from "react";

import { api } from "../api/client";
import type { DormitoryDetail, DormitorySummary, Placement } from "../api/types";
import { formatDay, useT } from "../i18n";
import { ErrorAlert } from "./common";

/** Today's local date as YYYY-MM-DD (toISOString would give the UTC date). */
function today(): string {
  const now = new Date();
  return [now.getFullYear(), now.getMonth() + 1, now.getDate()].map((n) => String(n).padStart(2, "0")).join("-");
}

/** Choose a dormitory, then one of its rooms; full rooms cannot be chosen. */
function RoomPicker({ value, onChange, exclude }: {
  value: string | null;
  onChange: (roomId: string | null) => void;
  exclude?: string;  // the room the student is in now
}) {
  const t = useT();
  const [dormitories, setDormitories] = useState<DormitorySummary[]>([]);
  const [dormitoryId, setDormitoryId] = useState<string | null>(null);
  const [detail, setDetail] = useState<DormitoryDetail | null>(null);

  useEffect(() => {
    api.listDormitories().then(setDormitories).catch(() => setDormitories([]));
  }, []);

  useEffect(() => {
    let current = true;  // a slower answer for a previous choice must not replace this one
    setDetail(null);
    onChange(null);
    if (dormitoryId) {
      api.getDormitory(dormitoryId)
        .then((d) => current && setDetail(d))
        .catch(() => current && setDetail(null));
    }
    return () => {
      current = false;
    };
  }, [dormitoryId]);

  return (
    <Group grow align="flex-start">
      <Select
        label={t.common.dormitory}
        placeholder={t.common.choose}
        data={dormitories.map((d) => ({ value: d.id, label: t.placements.dormitoryOption(d.name, d.free), disabled: d.free === 0 }))}
        value={dormitoryId}
        onChange={setDormitoryId}
      />
      <Select
        label={t.common.room}
        placeholder={dormitoryId ? t.common.choose : t.placements.chooseDormitoryFirst}
        disabled={!detail}
        data={(detail?.room_list ?? [])
          .filter((r) => r.id !== exclude)
          .map((r) => ({ value: r.id, label: t.placements.roomOption(r.number, r.free, r.capacity), disabled: r.free === 0 }))}
        value={value}
        onChange={onChange}
      />
    </Group>
  );
}

/** Move or end an active placement, in a dialog. */
export function PlacementActions({ placement, onChanged }: { placement: Placement; onChanged: () => void }) {
  const t = useT();
  const l = t.placements;
  const [mode, setMode] = useState<"move" | "end" | null>(null);
  const [roomId, setRoomId] = useState<string | null>(null);
  const [day, setDay] = useState(today());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);

  function open(next: "move" | "end") {
    setMode(next);
    setRoomId(null);
    setDay(today());
    setError(null);
  }

  async function save() {
    setBusy(true);
    setError(null);
    try {
      if (mode === "move" && roomId) await api.movePlacement(placement.id, roomId, day);
      if (mode === "end") await api.endPlacement(placement.id, day);
      setMode(null);
      onChanged();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <>
      <Group gap="xs">
        <Button size="xs" variant="default" onClick={() => open("move")}>{l.move}</Button>
        <Button size="xs" variant="subtle" color="red" onClick={() => open("end")}>{l.end}</Button>
      </Group>
      <Modal opened={mode !== null} onClose={() => setMode(null)} centered
        title={mode === "move" ? l.moveTitle(placement.student_name) : l.endTitle(placement.student_name)}>
        <Stack>
          <ErrorAlert error={error} />
          {mode === "move" && <RoomPicker value={roomId} onChange={setRoomId} exclude={placement.room_id} />}
          <TextInput type="date" label={mode === "move" ? l.movesOn : l.lastDay} value={day}
            min={placement.start_date} onChange={(e) => setDay(e.currentTarget.value)} />
          <Group justify="flex-end">
            <Button variant="default" onClick={() => setMode(null)}>{t.common.cancel}</Button>
            <Button color={mode === "end" ? "red" : undefined} loading={busy}
              disabled={!day || (mode === "move" && !roomId)} onClick={save}>
              {mode === "move" ? l.move : l.endPlacement}
            </Button>
          </Group>
        </Stack>
      </Modal>
    </>
  );
}

/** The placement card on an application: the current room, its history, and placing an approved student. */
export function PlacementPanel({ applicationId, approved }: { applicationId: string; approved: boolean }) {
  const t = useT();
  const l = t.placements;
  const [placements, setPlacements] = useState<Placement[] | null>(null);
  const [roomId, setRoomId] = useState<string | null>(null);
  const [start, setStart] = useState(today());
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<unknown>(null);
  const [pickerKey, setPickerKey] = useState(0);

  const load = useCallback(() => {
    api.listPlacements({ application_id: applicationId }).then(setPlacements).catch(setError);
  }, [applicationId]);

  useEffect(load, [load]);

  async function place() {
    if (!roomId) return;
    setBusy(true);
    setError(null);
    try {
      await api.createPlacement(applicationId, roomId, start);
      setRoomId(null);
      setPickerKey((k) => k + 1);
      load();
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  if (!placements) return error ? <ErrorAlert error={error} /> : null;
  const active = placements.find((p) => p.status === "active");
  if (!approved && placements.length === 0) return null;

  return (
    <Card withBorder padding="lg">
      <Title order={4} mb="md">{l.title}</Title>
      <Stack>
        <ErrorAlert error={error} />
        {active ? (
          <Group justify="space-between">
            <div>
              <Text fw={500}>{l.where(active.dormitory_name, active.room_number)}</Text>
              <Text size="sm" c="dimmed">{t.dormitories.since(formatDay(active.start_date))}</Text>
            </div>
            <PlacementActions placement={active} onChanged={load} />
          </Group>
        ) : approved ? (
          <>
            <RoomPicker key={pickerKey} value={roomId} onChange={setRoomId} />
            <Group align="flex-end">
              <TextInput type="date" label={l.fromLabel} value={start} onChange={(e) => setStart(e.currentTarget.value)} />
              <Button onClick={place} loading={busy} disabled={!roomId || !start}>{l.placeInRoom}</Button>
            </Group>
          </>
        ) : null}
        {placements.some((p) => p.status === "ended") && <PlacementHistory placements={placements} />}
      </Stack>
    </Card>
  );
}

function PlacementHistory({ placements }: { placements: Placement[] }) {
  const t = useT();
  const l = t.placements;
  return (
    <Table verticalSpacing={4} fz="sm">
      <Table.Tbody>
        {placements.map((p) => (
          <Table.Tr key={p.id}>
            <Table.Td>{l.where(p.dormitory_name, p.room_number)}</Table.Td>
            <Table.Td>{formatDay(p.start_date)} – {p.end_date ? formatDay(p.end_date) : l.now}</Table.Td>
            <Table.Td>
              <Badge size="sm" variant="light" color={p.status === "active" ? "green" : "gray"}>
                {p.status === "active" ? l.current : l.ended}
              </Badge>
            </Table.Td>
          </Table.Tr>
        ))}
      </Table.Tbody>
    </Table>
  );
}

/** The student's own room, shown once they are placed. */
export function MyPlacement() {
  const t = useT();
  const [placements, setPlacements] = useState<Placement[]>([]);

  useEffect(() => {
    api.listPlacements({}).then(setPlacements).catch(() => setPlacements([]));
  }, []);

  const active = placements.find((p) => p.status === "active");
  if (!active) return null;
  return (
    <Card withBorder padding="lg">
      <Title order={4} mb="xs">{t.placements.yourRoom}</Title>
      <Text fw={500}>{t.placements.where(active.dormitory_name, active.room_number)}</Text>
      <Text size="sm" c="dimmed">{t.placements.from(formatDay(active.start_date))}</Text>
    </Card>
  );
}
