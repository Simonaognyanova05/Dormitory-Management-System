import { AppShell, Badge, Burger, Button, Group, NavLink, Stack, Text, Title } from "@mantine/core";
import { useDisclosure } from "@mantine/hooks";
import { useEffect, useState } from "react";
import { NavLink as RouterLink, Outlet, useLocation } from "react-router-dom";

import { api } from "../api/client";
import { useAuth, useUser } from "../auth/AuthContext";
import { ROLE_LABELS } from "../labels";
import { ErrorAlert } from "./common";

const STUDENT_LINKS = [
  { to: "/application", label: "My application" },
  { to: "/notifications", label: "Notifications" },
];

const ADMIN_LINKS = [
  { to: "/admin/applications", label: "Applications" },
  { to: "/admin/dormitories", label: "Dormitories and rooms" },
  { to: "/admin/reports", label: "Reports" },
];

export function Layout() {
  const user = useUser();
  const { logout } = useAuth();
  const [opened, { toggle, close }] = useDisclosure();
  const [logoutError, setLogoutError] = useState<unknown>(null);
  const location = useLocation();
  const links = user.role === "admin" ? ADMIN_LINKS : STUDENT_LINKS;
  const [unread, setUnread] = useState(0);

  useEffect(() => {
    if (user.role !== "student") return;
    api.listNotifications({ page_size: 1 }).then((p) => setUnread(p.unread), () => {});
  }, [user.role, location.pathname]);

  return (
    <AppShell
      header={{ height: 60 }}
      navbar={{ width: 240, breakpoint: "sm", collapsed: { mobile: !opened } }}
      padding="md"
    >
      <AppShell.Header>
        <Group h="100%" px="md" justify="space-between" wrap="nowrap">
          <Group wrap="nowrap">
            <Burger opened={opened} onClick={toggle} hiddenFrom="sm" size="sm" />
            <Title order={4}>Dormitory applications</Title>
          </Group>
          <Group gap="sm" wrap="nowrap">
            <Stack gap={0} visibleFrom="xs" align="flex-end">
              <Text size="sm" fw={500}>
                {user.full_name}
              </Text>
              <Text size="xs" c="dimmed">
                {ROLE_LABELS[user.role]}
              </Text>
            </Stack>
            <Button
              variant="default"
              size="xs"
              onClick={() => logout().catch(setLogoutError)}
            >
              Log out
            </Button>
          </Group>
        </Group>
      </AppShell.Header>

      <AppShell.Navbar p="sm">
        {links.map((link) => (
          <NavLink
            key={link.to}
            component={RouterLink}
            to={link.to}
            label={link.label}
            rightSection={
              link.to === "/notifications" && unread > 0 && !location.pathname.startsWith(link.to) ? (
                <Badge size="sm" circle>{unread}</Badge>
              ) : null
            }
            active={location.pathname.startsWith(link.to)}
            onClick={close}
          />
        ))}
      </AppShell.Navbar>

      <AppShell.Main>
        {logoutError ? <ErrorAlert error={logoutError} title="Could not log out" /> : null}
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
