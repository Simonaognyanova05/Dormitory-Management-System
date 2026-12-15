import { AppShell, Avatar, Badge, Box, Burger, Group, Stack, Text, ThemeIcon, UnstyledButton } from "@mantine/core";
import { useDisclosure, useMediaQuery } from "@mantine/hooks";
import {
  IconBell,
  IconBuildingCommunity,
  IconChartBar,
  IconFileText,
  IconLayoutDashboard,
  IconLogout,
  IconUsers,
  type Icon,
} from "@tabler/icons-react";
import { useEffect, useState } from "react";
import { NavLink as RouterLink, Outlet, useLocation } from "react-router-dom";

import { api } from "../api/client";
import { useAuth, useUser } from "../auth/AuthContext";
import { LanguageSwitch, useT } from "../i18n";
import { ErrorAlert } from "./common";

const STUDENT_LINKS = [
  { to: "/application", label: "myApplication", icon: IconFileText },
  { to: "/notifications", label: "notifications", icon: IconBell },
] as const;

const ADMIN_LINKS = [
  { to: "/admin/dashboard", label: "dashboard", icon: IconLayoutDashboard },
  { to: "/admin/applications", label: "applications", icon: IconUsers },
  { to: "/admin/dormitories", label: "dormitories", icon: IconBuildingCommunity },
  { to: "/admin/reports", label: "reports", icon: IconChartBar },
] as const;

export function Brand() {
  const t = useT();
  return (
    <Group gap="sm" wrap="nowrap">
      <ThemeIcon size={38} radius="md" color="gold.5" c="navy.9">
        <IconBuildingCommunity size={22} stroke={1.8} />
      </ThemeIcon>
      <div>
        <Text fw={700} c="white" lh={1.2}>{t.brand.name}</Text>
        <Text size="xs" c="navy.2" lh={1.2}>{t.brand.tagline}</Text>
      </div>
    </Group>
  );
}

function SideLink({ to, label, icon: Icon, active, badge, onClick }: {
  to: string; label: string; icon: Icon; active: boolean; badge?: number; onClick: () => void;
}) {
  return (
    <UnstyledButton
      component={RouterLink}
      to={to}
      onClick={onClick}
      px="sm"
      py={10}
      style={{
        borderRadius: "var(--mantine-radius-md)",
        background: active ? "var(--mantine-color-navy-7)" : undefined,
        color: active ? "white" : "var(--mantine-color-navy-1)",
      }}
    >
      <Group gap="sm" wrap="nowrap">
        <Icon size={20} stroke={1.7} color={active ? "var(--mantine-color-gold-4)" : undefined} />
        <Text size="sm" fw={active ? 600 : 500} style={{ flex: 1 }}>{label}</Text>
        {badge ? <Badge size="sm" circle color="gold.5" c="navy.9">{badge}</Badge> : null}
      </Group>
    </UnstyledButton>
  );
}

export function Layout() {
  const t = useT();
  const user = useUser();
  const { logout } = useAuth();
  const [opened, { toggle, close }] = useDisclosure();
  const [logoutError, setLogoutError] = useState<unknown>(null);
  const location = useLocation();
  const links = user.role === "admin" ? ADMIN_LINKS : STUDENT_LINKS;
  const [unread, setUnread] = useState(0);
  const mobile = useMediaQuery("(max-width: 48em)");

  useEffect(() => {
    if (user.role !== "student") return;
    api.listNotifications({ page_size: 1 }).then((p) => setUnread(p.unread), () => {});
  }, [user.role, location.pathname]);

  const initials = user.full_name.split(/\s+/).map((part) => part[0]).slice(0, 2).join("").toUpperCase();

  return (
    <AppShell
      header={{ height: 60, collapsed: !mobile }}
      navbar={{ width: 260, breakpoint: "sm", collapsed: { mobile: !opened } }}
      padding={{ base: "md", sm: "xl" }}
      styles={{ main: { background: "var(--mantine-color-gray-0)" } }}
    >
      <AppShell.Header bg="navy.9" withBorder={false}>
        <Group h="100%" px="md" justify="space-between">
          <Brand />
          <Burger opened={opened} onClick={toggle} size="sm" color="white" />
        </Group>
      </AppShell.Header>

      <AppShell.Navbar bg="navy.9" withBorder={false} p="md">
        <Box visibleFrom="sm" mb="xl" mt={4}>
          <Brand />
        </Box>
        <Stack gap={4} style={{ flex: 1 }}>
          {links.map((link) => (
            <SideLink
              key={link.to}
              {...link}
              label={t.nav[link.label]}
              active={location.pathname.startsWith(link.to)}
              badge={link.to === "/notifications" && !location.pathname.startsWith(link.to) ? unread : 0}
              onClick={close}
            />
          ))}
        </Stack>

        <Box pt="md" style={{ borderTop: "1px solid var(--mantine-color-navy-7)" }}>
          <Group gap="sm" wrap="nowrap" mb="sm">
            <Avatar color="gold" variant="filled" radius="xl" c="navy.9">{initials}</Avatar>
            <div style={{ minWidth: 0 }}>
              <Text size="sm" fw={600} c="white" truncate>{user.full_name}</Text>
              <Text size="xs" c="navy.2">{t.roles[user.role]}</Text>
            </div>
          </Group>
          <LanguageSwitch dark />
          <UnstyledButton
            onClick={() => logout().catch(setLogoutError)}
            px="sm"
            py={8}
            w="100%"
            style={{ borderRadius: "var(--mantine-radius-md)", color: "var(--mantine-color-navy-1)" }}
          >
            <Group gap="sm">
              <IconLogout size={18} stroke={1.7} />
              <Text size="sm">{t.nav.logout}</Text>
            </Group>
          </UnstyledButton>
        </Box>
      </AppShell.Navbar>

      <AppShell.Main>
        {logoutError ? <ErrorAlert error={logoutError} title={t.nav.logoutFailed} /> : null}
        <Outlet />
      </AppShell.Main>
    </AppShell>
  );
}
