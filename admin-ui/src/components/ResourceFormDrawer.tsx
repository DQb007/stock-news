import { FormEvent, ReactNode, useEffect, useMemo, useState } from "react";
import { DetailDrawer } from "./DetailDrawer";
import { SelectControl } from "./SelectControl";

export interface FormField {
  name: string;
  label: string;
  type?: "text" | "number" | "password" | "textarea" | "checkbox" | "select";
  required?: boolean;
  options?: Array<{ label: string; value: string }>;
}

interface ResourceFormDrawerProps {
  open: boolean;
  title: string;
  fields: FormField[];
  initialValues?: Record<string, unknown>;
  error?: string | null;
  busy?: boolean;
  submitText?: string;
  onClose: () => void;
  onSubmit: (payload: Record<string, unknown>) => void;
  footer?: ReactNode;
}

export function ResourceFormDrawer({
  open,
  title,
  fields,
  initialValues = {},
  error,
  busy = false,
  submitText = "保存",
  onClose,
  onSubmit,
  footer
}: ResourceFormDrawerProps) {
  const defaults = useMemo(() => serializeInitialValues(fields, initialValues), [fields, initialValues]);
  const [values, setValues] = useState<Record<string, string | boolean>>(defaults);

  useEffect(() => {
    if (open) {
      setValues(defaults);
    }
  }, [defaults, open]);

  if (!open) {
    return null;
  }

  function handleSubmit(event: FormEvent<HTMLFormElement>) {
    event.preventDefault();
    const payload: Record<string, unknown> = {};
    for (const field of fields) {
      const value = values[field.name];
      if (field.type === "number") {
        payload[field.name] = Number(value || 0);
      } else if (field.type === "checkbox") {
        payload[field.name] = Boolean(value);
      } else if (field.type === "textarea" && looksLikeJsonField(field.name)) {
        payload[field.name] = value ? JSON.parse(String(value)) : {};
      } else {
        payload[field.name] = value;
      }
    }
    onSubmit(payload);
  }

  return (
    <DetailDrawer
      open={open}
      title={title}
      onClose={onClose}
      className="form-drawer"
      footer={
        footer ?? (
          <div className="form-footer-actions">
            <button className="ghost-button text-button" type="button" onClick={onClose}>
              取消
            </button>
            <button className="primary-button compact" type="submit" form="resource-form" disabled={busy}>
              {busy ? "正在保存" : submitText}
            </button>
          </div>
        )
      }
    >
      <form className="resource-form" id="resource-form" onSubmit={handleSubmit}>
        {fields.map((field) => (
          <label className="resource-field" key={field.name}>
            <span>{field.label}</span>
            {renderField(field, values[field.name], (value) =>
              setValues((current) => ({ ...current, [field.name]: value }))
            )}
          </label>
        ))}
        {error ? <div className="form-error">{error}</div> : null}
      </form>
    </DetailDrawer>
  );
}

function renderField(
  field: FormField,
  value: string | boolean,
  onChange: (value: string | boolean) => void
) {
  if (field.type === "textarea") {
    return <textarea value={String(value ?? "")} onChange={(event) => onChange(event.target.value)} />;
  }
  if (field.type === "checkbox") {
    return (
      <button
        className={`switch-control${value ? " checked" : ""}`}
        type="button"
        role="switch"
        aria-checked={Boolean(value)}
        onClick={() => onChange(!value)}
      >
        <span />
      </button>
    );
  }
  if (field.type === "select") {
    return (
      <SelectControl
        value={String(value ?? "")}
        options={field.options ?? []}
        onChange={(nextValue) => onChange(nextValue)}
      />
    );
  }
  return (
    <input
      type={field.type ?? "text"}
      required={field.required}
      value={String(value ?? "")}
      onChange={(event) => onChange(event.target.value)}
    />
  );
}

function serializeInitialValues(fields: FormField[], values: Record<string, unknown>) {
  const output: Record<string, string | boolean> = {};
  for (const field of fields) {
    const value = values[field.name];
    if (field.type === "checkbox") {
      output[field.name] = Boolean(value);
    } else if (field.type === "textarea" && looksLikeJsonField(field.name)) {
      output[field.name] = JSON.stringify(value ?? {}, null, 2);
    } else if (Array.isArray(value)) {
      output[field.name] = value.join(", ");
    } else {
      output[field.name] = value === null || value === undefined ? "" : String(value);
    }
  }
  return output;
}

function looksLikeJsonField(name: string) {
  return name.endsWith("_json") || name === "config_json";
}
