import { AlertCircle, CheckCircle2 } from 'lucide-react';
import type { ReactElement, ReactNode } from 'react';
import { cloneElement, useEffect, useId } from 'react';

export function Field({
  label,
  help,
  children,
}: {
  label: string;
  help?: string;
  children: ReactElement<{ id?: string; 'aria-describedby'?: string }>;
}) {
  const id = useId();
  return (
    <div className="form-field">
      <label className="field-label" htmlFor={id}>
        {label}
      </label>
      {cloneElement(children, { id, 'aria-describedby': help ? `${id}-help` : undefined })}
      {help && <small id={`${id}-help`}>{help}</small>}
    </div>
  );
}

export function FormSection({
  title,
  description,
  children,
}: {
  title: string;
  description?: string;
  children: ReactNode;
}) {
  return (
    <fieldset className="form-section">
      <legend>{title}</legend>
      {description && <p className="form-description">{description}</p>}
      <div className="form-grid">{children}</div>
    </fieldset>
  );
}

export function FormMessage({ error, success }: { error?: string; success?: string }) {
  if (error)
    return (
      <div className="form-message form-error" role="alert">
        <AlertCircle size={18} />
        <span>{error}</span>
      </div>
    );
  if (success)
    return (
      <div className="form-message form-success" role="status">
        <CheckCircle2 size={18} />
        <span>{success}</span>
      </div>
    );
  return null;
}

export function useUnsavedWarning(dirty: boolean) {
  useEffect(() => {
    if (!dirty) return;
    const warn = (event: BeforeUnloadEvent) => {
      event.preventDefault();
      event.returnValue = '';
    };
    window.addEventListener('beforeunload', warn);
    return () => window.removeEventListener('beforeunload', warn);
  }, [dirty]);
}
