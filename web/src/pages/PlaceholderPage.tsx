import { Card, Stack, Text, Title } from "@mantine/core";

export function PlaceholderPage({ title, module }: { title: string; module: string }) {
  return (
    <Stack maw={720}>
      <Title order={2}>{title}</Title>
      <Card withBorder padding="lg">
        <Text c="dimmed">This page comes with the {module} module, which is not built yet.</Text>
      </Card>
    </Stack>
  );
}
