import { NumberInput, SimpleGrid, TextInput, Textarea } from "@mantine/core";

import type { ApplicantData, ApplicationUpdate, FieldError } from "../api/types";
import { fieldErrorMessage, useT } from "../i18n";

export interface ApplicantValues {
  full_name: string;
  phone: string;
  faculty_number: string;
  specialty: string;
  course: number | "";
  permanent_address: string;
}

export function valuesFrom(data: ApplicantData): ApplicantValues {
  return {
    full_name: data.full_name,
    phone: data.phone ?? "",
    faculty_number: data.faculty_number ?? "",
    specialty: data.specialty ?? "",
    course: data.course ?? "",
    permanent_address: data.permanent_address ?? "",
  };
}

export function changesBetween(saved: ApplicantValues, current: ApplicantValues): ApplicationUpdate {
  const changes: ApplicationUpdate = {};
  if (current.full_name !== saved.full_name) changes.full_name = current.full_name;
  for (const key of ["phone", "faculty_number", "specialty", "permanent_address"] as const) {
    if (current[key] !== saved[key]) changes[key] = current[key].trim() || null;
  }
  if (current.course !== saved.course) changes.course = current.course === "" ? null : current.course;
  return changes;
}

interface Props {
  values: ApplicantValues;
  onChange: (values: ApplicantValues) => void;
  readOnly: boolean;
  email: string;
  fieldErrors?: FieldError[];
  missing?: Set<string>;
}

export function ApplicantForm({ values, onChange, readOnly, email, fieldErrors = [], missing }: Props) {
  const t = useT();
  const set = <K extends keyof ApplicantValues>(key: K, value: ApplicantValues[K]) =>
    onChange({ ...values, [key]: value });
  const errorOf = (name: string) => {
    const error = fieldErrors.find((f) => f.field === name);
    if (error) return fieldErrorMessage(t, error);
    return missing?.has(name) ? t.application.requiredBeforeSubmit : undefined;
  };

  return (
    <SimpleGrid cols={{ base: 1, sm: 2 }}>
      <TextInput label={t.fields.full_name} required readOnly={readOnly} maxLength={200}
        value={values.full_name} error={errorOf("full_name")}
        onChange={(e) => set("full_name", e.currentTarget.value)} />
      <TextInput label={t.fields.email} value={email} readOnly disabled />
      <TextInput label={t.fields.faculty_number} readOnly={readOnly} maxLength={12}
        value={values.faculty_number} error={errorOf("faculty_number")}
        onChange={(e) => set("faculty_number", e.currentTarget.value)} />
      <TextInput label={t.fields.phone} readOnly={readOnly} maxLength={32} type="tel"
        value={values.phone} error={errorOf("phone")}
        onChange={(e) => set("phone", e.currentTarget.value)} />
      <TextInput label={t.fields.specialty} readOnly={readOnly} maxLength={200}
        value={values.specialty} error={errorOf("specialty")}
        onChange={(e) => set("specialty", e.currentTarget.value)} />
      <NumberInput label={t.fields.course} readOnly={readOnly} min={1} max={6} allowDecimal={false}
        value={values.course} error={errorOf("course")}
        onChange={(value) => set("course", typeof value === "number" ? value : "")} />
      <Textarea label={t.fields.permanent_address} readOnly={readOnly} maxLength={300} autosize minRows={2}
        value={values.permanent_address} error={errorOf("permanent_address")}
        style={{ gridColumn: "1 / -1" }}
        onChange={(e) => set("permanent_address", e.currentTarget.value)} />
    </SimpleGrid>
  );
}
