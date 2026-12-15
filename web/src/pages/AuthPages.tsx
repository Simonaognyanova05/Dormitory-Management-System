import { Anchor, Box, Button, Group, List, Paper, PasswordInput, SimpleGrid, Stack, Text, TextInput, ThemeIcon, Title } from "@mantine/core";
import { IconBell, IconFileCheck, IconHome } from "@tabler/icons-react";
import { useState, type FormEvent, type ReactNode } from "react";
import { Link, useNavigate } from "react-router-dom";

import { api } from "../api/client";
import { useAuth } from "../auth/AuthContext";
import { ErrorAlert } from "../components/common";
import { Brand } from "../components/Layout";

const POINTS = [
  { icon: IconFileCheck, text: "Apply online and upload your documents; the values are read for you." },
  { icon: IconBell, text: "Follow your application and get notified when its status changes." },
  { icon: IconHome, text: "See your room as soon as you are placed." },
];

function AuthCard({ title, subtitle, children }: { title: string; subtitle: string; children: ReactNode }) {
  return (
    <SimpleGrid cols={{ base: 1, md: 2 }} spacing={0} mih="100vh">
      <Stack visibleFrom="md" justify="space-between" p={48} bg="navy.9">
        <Brand />
        <Stack gap="lg" maw={440}>
          <Title order={1} c="white" fz={36} lh={1.2}>
            A place to live while you study.
          </Title>
          <List spacing="md" center>
            {POINTS.map(({ icon: Icon, text }) => (
              <List.Item key={text} icon={<ThemeIcon color="gold.5" c="navy.9" radius="xl" size={30}><Icon size={17} /></ThemeIcon>}>
                <Text c="navy.1" size="sm">{text}</Text>
              </List.Item>
            ))}
          </List>
        </Stack>
        <Text size="xs" c="navy.3">Technical University of Sofia · Student dormitories</Text>
      </Stack>

      <Box bg="gray.0" p="md" style={{ display: "flex", alignItems: "center", justifyContent: "center" }}>
        <Paper shadow="sm" p={36} w="100%" maw={440} withBorder>
          <Group hiddenFrom="md" mb="lg" p="sm" bg="navy.9" style={{ borderRadius: "var(--mantine-radius-md)" }}>
            <Brand />
          </Group>
          <Title order={2}>{title}</Title>
          <Text c="dimmed" size="sm" mt={4} mb="xl">{subtitle}</Text>
          {children}
        </Paper>
      </Box>
    </SimpleGrid>
  );
}

export function LoginPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    setBusy(true);
    setError(null);
    try {
      const user = await login(email, password);
      navigate(user.role === "admin" ? "/admin/dashboard" : "/application", { replace: true });
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Welcome back" subtitle="Log in to follow your application or manage the dormitories.">
      <form onSubmit={submit}>
        <Stack>
          <ErrorAlert error={error} title="Could not log in" />
          <TextInput label="Email" type="email" required autoComplete="email"
            value={email} onChange={(e) => setEmail(e.currentTarget.value)} />
          <PasswordInput label="Password" required autoComplete="current-password"
            value={password} onChange={(e) => setPassword(e.currentTarget.value)} />
          <Button type="submit" loading={busy} size="md" mt="xs">
            Log in
          </Button>
          <Text size="sm" ta="center">
            No account yet?{" "}
            <Anchor component={Link} to="/register">
              Register
            </Anchor>
          </Text>
        </Stack>
      </form>
    </AuthCard>
  );
}

export function RegisterPage() {
  const { login } = useAuth();
  const navigate = useNavigate();
  const [fullName, setFullName] = useState("");
  const [email, setEmail] = useState("");
  const [password, setPassword] = useState("");
  const [repeat, setRepeat] = useState("");
  const [error, setError] = useState<unknown>(null);
  const [busy, setBusy] = useState(false);
  const mismatch = repeat.length > 0 && repeat !== password;

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (password !== repeat) return;
    setBusy(true);
    setError(null);
    try {
      await api.register(email, password, fullName);
      await login(email, password);
      navigate("/application", { replace: true });
    } catch (e) {
      setError(e);
    } finally {
      setBusy(false);
    }
  }

  return (
    <AuthCard title="Create a student account" subtitle="You need an account to apply for a dormitory place.">
      <form onSubmit={submit}>
        <Stack>
          <ErrorAlert error={error} title="Could not register" />
          <TextInput label="Full name" required maxLength={200} autoComplete="name"
            value={fullName} onChange={(e) => setFullName(e.currentTarget.value)} />
          <TextInput label="Email" type="email" required autoComplete="email"
            value={email} onChange={(e) => setEmail(e.currentTarget.value)} />
          <PasswordInput label="Password" description="At least 8 characters" required
            minLength={8} maxLength={128} autoComplete="new-password"
            value={password} onChange={(e) => setPassword(e.currentTarget.value)} />
          <PasswordInput label="Repeat the password" required autoComplete="new-password"
            error={mismatch ? "The passwords do not match." : undefined}
            value={repeat} onChange={(e) => setRepeat(e.currentTarget.value)} />
          <Button type="submit" loading={busy} disabled={mismatch} size="md" mt="xs">
            Register
          </Button>
          <Text size="sm" ta="center">
            Already registered?{" "}
            <Anchor component={Link} to="/login">
              Log in
            </Anchor>
          </Text>
        </Stack>
      </form>
    </AuthCard>
  );
}
