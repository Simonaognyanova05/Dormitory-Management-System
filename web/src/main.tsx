import "@fontsource-variable/inter";
import "@mantine/core/styles.css";
import "./styles.css";

import { Badge, Card, MantineProvider, Paper, Table, createTheme, type MantineColorsTuple } from "@mantine/core";
import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";

import { App } from "./App";
import { AuthProvider } from "./auth/AuthContext";
import { I18nProvider } from "./i18n";

// A university navy for structure, and a warm gold used sparingly for highlights.
const navy: MantineColorsTuple = [
  "#eef2f8", "#dbe3ef", "#b3c3dd", "#8aa2ca", "#6785ba", "#4f6fa8", "#3d5c94", "#2f4c80", "#233d6b", "#172c52",
];
const gold: MantineColorsTuple = [
  "#fff8e1", "#ffefc2", "#ffdd8a", "#ffca52", "#ffbb2a", "#f5ab0f", "#d99400", "#b57b00", "#916200", "#6e4a00",
];

const theme = createTheme({
  primaryColor: "navy",
  primaryShade: 7,
  colors: { navy, gold },
  fontFamily: "'Inter Variable', system-ui, -apple-system, 'Segoe UI', sans-serif",
  headings: { fontFamily: "'Inter Variable', system-ui, sans-serif", fontWeight: "650" },
  defaultRadius: "md",
  components: {
    Card: Card.extend({ defaultProps: { withBorder: true, shadow: "xs", radius: "md", padding: "lg" } }),
    Paper: Paper.extend({ defaultProps: { radius: "md" } }),
    Table: Table.extend({ defaultProps: { verticalSpacing: "sm", horizontalSpacing: "md" } }),
    Badge: Badge.extend({ defaultProps: { radius: "sm" } }),
  },
});

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <MantineProvider theme={theme} forceColorScheme="light">
      <I18nProvider>
        <BrowserRouter>
          <AuthProvider>
            <App />
          </AuthProvider>
        </BrowserRouter>
      </I18nProvider>
    </MantineProvider>
  </StrictMode>,
);
