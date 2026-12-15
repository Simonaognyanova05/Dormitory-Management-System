import { Card, Center, Group, Loader, Progress, RingProgress, SimpleGrid, Stack, Text, ThemeIcon, Title, UnstyledButton } from "@mantine/core";
import { IconBed, IconChecks, IconClockHour4, IconInbox, type Icon } from "@tabler/icons-react";
import { useEffect, useState } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import type { ApplicationSummary, ApplicationsByStatus, OccupancyReport } from "../api/types";
import { useUser } from "../auth/AuthContext";
import { ErrorAlert, PageHeader, StatusBadge } from "../components/common";
import { formatDate } from "../labels";

function StatCard({ label, value, hint, icon: Icon, color, to }: {
  label: string; value: number | string; hint: string; icon: Icon; color: string; to: string;
}) {
  return (
    <Card component={Link} to={to} style={{ textDecoration: "none" }}>
      <Group justify="space-between" align="flex-start" wrap="nowrap">
        <div>
          <Text size="xs" tt="uppercase" fw={600} c="dimmed">{label}</Text>
          <Text fz={32} fw={700} lh={1.2} mt={6}>{value}</Text>
          <Text size="xs" c="dimmed" mt={4}>{hint}</Text>
        </div>
        <ThemeIcon size={44} radius="md" variant="light" color={color}>
          <Icon size={24} stroke={1.7} />
        </ThemeIcon>
      </Group>
    </Card>
  );
}

export function AdminDashboardPage() {
  const user = useUser();
  const navigate = useNavigate();
  const [statuses, setStatuses] = useState<ApplicationsByStatus | null>(null);
  const [occupancy, setOccupancy] = useState<OccupancyReport | null>(null);
  const [waiting, setWaiting] = useState<ApplicationSummary[]>([]);
  const [error, setError] = useState<unknown>(null);

  useEffect(() => {
    api.applicationsByStatus({}).then(setStatuses).catch(setError);
    api.occupancyReport().then(setOccupancy).catch(setError);
    api.listApplications({ status: "submitted", page_size: 6 }).then((p) => setWaiting(p.items)).catch(setError);
  }, []);

  if (error) return <ErrorAlert error={error} />;
  if (!statuses || !occupancy) return <Center p="xl"><Loader /></Center>;

  const count = (status: string) => statuses.statuses.find((s) => s.status === status)?.count ?? 0;
  const { capacity, occupied, free } = occupancy.totals;
  const filled = capacity ? Math.round((occupied / capacity) * 100) : 0;

  return (
    <Stack gap="lg" maw={1200}>
      <PageHeader title={`Good day, ${user.full_name.split(" ")[0]}`} description="What needs your attention in the dormitories today." />

      <SimpleGrid cols={{ base: 1, xs: 2, lg: 4 }}>
        <StatCard label="New" value={count("submitted")} hint="submitted, not yet taken" icon={IconInbox} color="gold" to="/admin/applications?status=submitted" />
        <StatCard label="Under review" value={count("under_review")} hint="being checked" icon={IconClockHour4} color="navy" to="/admin/applications?status=under_review" />
        <StatCard label="Approved" value={count("approved")} hint={`of ${statuses.total} applications`} icon={IconChecks} color="teal" to="/admin/applications?status=approved" />
        <StatCard label="Free places" value={free} hint={`of ${capacity} in ${occupancy.dormitories.length} dormitories`} icon={IconBed} color="grape" to="/admin/dormitories" />
      </SimpleGrid>

      <SimpleGrid cols={{ base: 1, md: 2 }}>
        <Card>
          <Group justify="space-between" mb="md">
            <Title order={4}>Waiting for review</Title>
            <Text component={Link} to="/admin/applications?status=submitted" size="sm" c="navy.6">See all</Text>
          </Group>
          {waiting.length === 0 && <Text c="dimmed" size="sm">Nothing waiting. Well done.</Text>}
          <Stack gap={4}>
            {waiting.map((a) => (
              <UnstyledButton key={a.id} onClick={() => navigate(`/admin/applications/${a.id}`)} p="xs"
                style={{ borderRadius: "var(--mantine-radius-sm)" }} className="hover-row">
                <Group justify="space-between" wrap="nowrap">
                  <div style={{ minWidth: 0 }}>
                    <Text size="sm" fw={500} truncate>{a.student.full_name}</Text>
                    <Text size="xs" c="dimmed">Submitted {formatDate(a.submitted_at)}</Text>
                  </div>
                  <StatusBadge status={a.status} />
                </Group>
              </UnstyledButton>
            ))}
          </Stack>
        </Card>

        <Card>
          <Group justify="space-between" mb="md">
            <Title order={4}>Occupancy</Title>
            <Text component={Link} to="/admin/reports" size="sm" c="navy.6">Floor plans</Text>
          </Group>
          <Group wrap="nowrap" align="center" gap="xl">
            <RingProgress size={130} thickness={12} roundCaps
              sections={[{ value: filled, color: "navy.6" }]}
              label={<Text ta="center" fw={700} fz="xl">{filled}%</Text>} />
            <Stack gap="sm" style={{ flex: 1 }}>
              {occupancy.dormitories.map((d) => (
                <div key={d.id}>
                  <Group justify="space-between" mb={4}>
                    <Text size="sm" fw={500}>{d.name}</Text>
                    <Text size="xs" c="dimmed">{d.occupied}/{d.capacity}</Text>
                  </Group>
                  <Progress value={d.capacity ? (d.occupied / d.capacity) * 100 : 0} color="navy.6" size="sm" radius="xl" />
                </div>
              ))}
            </Stack>
          </Group>
        </Card>
      </SimpleGrid>
    </Stack>
  );
}
