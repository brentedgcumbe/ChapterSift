import { useState, useEffect, useRef, type ReactNode } from "react";
import { Eye, EyeOff, ChevronDown, X, Info, CircleAlert } from "lucide-react";
export function Secret({
  label,
  value,
  onChange,
  placeholder,
  required = true,
  maxLength = 512,
  login = false,
  create = false,
}: {
  label: string;
  value: string;
  onChange: (v: string) => void;
  placeholder?: string;
  required?: boolean;
  maxLength?: number;
  login?: boolean;
  create?: boolean;
}) {
  const [show, set] = useState(false);
  return (
    <label className="field">
      {label}
      <span className="secret">
        <input
          type={show ? "text" : "password"}
          value={value}
          onChange={(e) => onChange(e.target.value)}
          required={required}
          placeholder={placeholder}
          autoComplete={
            login ? "current-password" : create ? "new-password" : "off"
          }
          maxLength={create || login ? 256 : maxLength}
          minLength={create ? 12 : 1}
          autoCapitalize="none"
          autoCorrect="off"
          spellCheck={false}
        />
        <button
          type="button"
          className="bare"
          aria-label={(show ? "Hide " : "Show ") + label}
          onClick={() => set(!show)}
        >
          {show ? <EyeOff /> : <Eye />}
        </button>
      </span>
    </label>
  );
}
export function Help({
  label,
  children,
  open = false,
}: {
  label: string;
  children: ReactNode;
  open?: boolean;
}) {
  return (
    <details open={open}>
      <summary>
        {label}
        <ChevronDown />
      </summary>
      <div>{children}</div>
    </details>
  );
}
export function Notice({
  children,
  error = false,
  close,
}: {
  children: ReactNode;
  error?: boolean;
  close?: () => void;
}) {
  return (
    <div
      role={error ? "alert" : "status"}
      className={"notice" + (error ? " error" : "")}
    >
      {error ? <CircleAlert /> : <Info />}
      <div>{children}</div>
      {close && (
        <button className="bare" aria-label="Dismiss notice" onClick={close}>
          <X />
        </button>
      )}
    </div>
  );
}
export function Modal({
  close,
  children,
  busy = false,
}: {
  close: () => void;
  children: ReactNode;
  busy?: boolean;
}) {
  const ref = useRef<HTMLDialogElement>(null);
  useEffect(() => {
    const el = ref.current!;
    el.showModal();
    return () => el.close();
  }, []);
  return (
    <dialog
      ref={ref}
      aria-labelledby="modal-title"
      onCancel={(e) => {
        e.preventDefault();
        if (!busy) close();
      }}
    >
      <button
        disabled={busy}
        className="bare close"
        onClick={close}
        aria-label="Close dialog"
      >
        <X />
      </button>
      {children}
    </dialog>
  );
}
export function Copy({ value, label }: { value: string; label: string }) {
  const [done, set] = useState("");
  async function copy() {
    try {
      await navigator.clipboard.writeText(value);
      set("Copied");
    } catch {
      set("Select and copy the text below");
    }
  }
  return (
    <>
      <button className="link" type="button" onClick={copy}>
        {done || label}
      </button>
      {done.startsWith("Select") && (
        <textarea readOnly value={value} onFocus={(e) => e.target.select()} />
      )}
    </>
  );
}
