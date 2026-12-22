import { useEffect, useState } from "react";
import { Send } from "lucide-react";
import { Modal, Notice, Secret } from "./common";
import { api, message } from "./model";

type Mode = "off" | "smtp" | "url";
type Security = "starttls" | "ssl" | "insecure";
type Settings = {
  mode: Mode;
  security: Security;
  host: string;
  port: number;
  username: string;
  sender: string;
  recipient: string;
  ready: boolean;
  stopped: boolean;
  attention: boolean;
};
type Saved = {
  revision: string;
  settings: Settings & { has_url: boolean; has_password: boolean };
};
type Draft = Omit<Settings, "port"> & {
  port: string;
  url: string;
  password: string;
};
const events = [
  ["ready", "A search has results to review"],
  ["stopped", "A search stops unexpectedly"],
  ["attention", "A download submission needs attention"],
] as const;
const defaultPorts = { starttls: "587", ssl: "465", insecure: "25" };

function form(saved: Saved): Draft {
  const { has_url, has_password, ...fields } = saved.settings;
  return { ...fields, port: String(fields.port), password: "", url: "" };
}

export function Alerts({ close }: { close: () => void }) {
  const [saved, setSaved] = useState<Saved>();
  const [draft, setDraft] = useState<Draft>();
  const [pending, setPending] = useState<"" | "test" | "save">("");
  const [status, setStatus] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    let active = true;
    api<Saved>("alerts")
      .then((data) => {
        if (active) {
          setSaved(data);
          setDraft(form(data));
        }
      })
      .catch((e) => {
        if (active) setError(message(e));
      });
    return () => {
      active = false;
    };
  }, []);
  function change(values: Partial<Draft>) {
    if (!draft) return;
    setDraft({ ...draft, ...values });
    setStatus("");
    setError("");
  }
  async function submit(action: "test" | "save") {
    if (!draft || !saved || pending) return;
    setPending(action);
    setStatus("");
    setError("");
    const settings =
      draft.mode === "off"
        ? { mode: "off" }
        : {
            mode: draft.mode,
            ready: draft.ready,
            stopped: draft.stopped,
            attention: draft.attention,
            ...(draft.mode === "url"
              ? { url: draft.url }
              : {
                  host: draft.host,
                  port: Number(draft.port),
                  security: draft.security,
                  sender: draft.sender,
                  recipient: draft.recipient,
                  username: draft.username,
                  password: draft.password,
                }),
          };
    const payload = { revision: saved.revision, settings };
    try {
      if (action === "test") {
        const reply = await api<{ message: string }>("alerts/test", payload);
        setStatus(reply.message);
      } else {
        const reply = await api<Saved & { message: string }>(
          "alerts/save",
          payload,
        );
        setSaved(reply);
        setDraft(form(reply));
        setStatus(reply.message);
      }
    } catch (e) {
      setError(message(e));
    } finally {
      setPending("");
    }
  }
  const old = saved?.settings;
  const keepPassword =
    old?.has_password &&
    draft &&
    old.host === draft.host.trim().toLowerCase() &&
    old.port === Number(draft.port) &&
    old.username === draft.username.trim() &&
    old.security === draft.security;
  return (
    <Modal close={close} busy={!!pending}>
      <div className="alertForm">
        <h2 id="modal-title">Alerts</h2>
        <p className="hint">
          Choose where Apprise sends updates. Messages leave out book details,
          download links and logs.
        </p>
        {!draft || !old ? (
          error ? (
            <Notice error>{error}</Notice>
          ) : (
            <p role="status">Loading settings…</p>
          )
        ) : (
          <form
            onSubmit={(e) => {
              e.preventDefault();
              void submit("save");
            }}
          >
            <fieldset disabled={!!pending}>
              <label className="field">
                Destination
                <select
                  value={draft.mode}
                  onChange={(e) => change({ mode: e.target.value as Mode })}
                >
                  <option value="off">Off</option>
                  <option value="smtp">SMTP email</option>
                  <option value="url">Apprise URL</option>
                </select>
              </label>
              {draft.mode === "off" && (
                <p className="hint">
                  {old.mode === "off"
                    ? "Alerts are optional. Choose a destination to send a test."
                    : "Saving Off removes the stored destination and login. A message already in transit may still arrive."}
                </p>
              )}
              {draft.mode === "url" && (
                <>
                  <Secret
                    label="Apprise URL"
                    value={draft.url}
                    onChange={(url) => change({ url })}
                    maxLength={2048}
                    required={!old.has_url}
                    placeholder={
                      old.has_url
                        ? "Blank keeps saved URL"
                        : "apprises://host/key"
                    }
                  />
                  <p className="hint">
                    Enter one private service URL. Apprise API, ntfy, Gotify,
                    Slack, Discord, Telegram, Pushover, secure email and JSON
                    webhooks are supported. Keep the URL private.
                  </p>
                </>
              )}
              {draft.mode === "smtp" && (
                <>
                  <div className="smtpGrid">
                    <label className="field">
                      SMTP server
                      <input
                        value={draft.host}
                        onChange={(e) => change({ host: e.target.value })}
                        required
                        placeholder="smtp.example.org"
                        spellCheck={false}
                        autoCapitalize="none"
                        maxLength={253}
                      />
                    </label>
                    <label className="field">
                      Connection
                      <select
                        value={draft.security}
                        onChange={(e) => {
                          const security = e.target.value as Security;
                          const port =
                            draft.port === defaultPorts[draft.security]
                              ? defaultPorts[security]
                              : draft.port;
                          change({
                            security,
                            port,
                            ...(security === "insecure"
                              ? { username: "", password: "" }
                              : {}),
                          });
                        }}
                      >
                        <option value="starttls">STARTTLS</option>
                        <option value="ssl">TLS</option>
                        <option value="insecure">No encryption</option>
                      </select>
                    </label>
                    <label className="field">
                      Port
                      <input
                        type="number"
                        inputMode="numeric"
                        min={1}
                        max={65535}
                        required
                        value={draft.port}
                        onChange={(e) => change({ port: e.target.value })}
                      />
                    </label>
                  </div>
                  <div className="addressGrid">
                    <label className="field">
                      From address
                      <input
                        type="email"
                        placeholder="alerts@example.org"
                        maxLength={320}
                        value={draft.sender}
                        onChange={(e) => change({ sender: e.target.value })}
                        required
                      />
                    </label>
                    <label className="field">
                      To address
                      <input
                        type="email"
                        placeholder="reader@example.org"
                        maxLength={320}
                        value={draft.recipient}
                        onChange={(e) => change({ recipient: e.target.value })}
                        required
                      />
                    </label>
                    {draft.security !== "insecure" && (
                      <>
                        <label className="field">
                          SMTP username
                          <input
                            value={draft.username}
                            placeholder="Optional"
                            autoComplete="off"
                            autoCapitalize="none"
                            maxLength={320}
                            onChange={(e) =>
                              change({ username: e.target.value })
                            }
                          />
                        </label>
                        <Secret
                          label="SMTP password"
                          placeholder={
                            keepPassword ? "Blank keeps password" : "Password"
                          }
                          required={!!draft.username && !keepPassword}
                          value={draft.password}
                          onChange={(password) => change({ password })}
                        />
                      </>
                    )}
                  </div>
                  <p className="hint">
                    {draft.security === "insecure"
                      ? "Use only with a trusted private relay. Mail and addresses travel in clear text. Login is disabled."
                      : "Use your mail provider’s settings. Leave both login fields empty for a relay that allows anonymous mail."}
                  </p>
                </>
              )}
              {draft.mode !== "off" && (
                <fieldset className="eventList">
                  <legend>Notify me when</legend>
                  {events.map(([key, label]) => (
                    <label key={key} className="option">
                      <input
                        type="checkbox"
                        checked={draft[key]}
                        onChange={(e) => change({ [key]: e.target.checked })}
                      />
                      {label}
                    </label>
                  ))}
                </fieldset>
              )}
            </fieldset>
            {error && <Notice error>{error}</Notice>}
            {status && <Notice>{status}</Notice>}
            <footer>
              <button type="button" disabled={!!pending} onClick={close}>
                Close
              </button>
              {draft.mode !== "off" && (
                <button
                  type="button"
                  disabled={!!pending}
                  onClick={(e) => {
                    if (e.currentTarget.form?.reportValidity())
                      void submit("test");
                  }}
                >
                  <Send /> {pending === "test" ? "Sending…" : "Send test alert"}
                </button>
              )}
              <button
                type="submit"
                className="primary"
                disabled={
                  !!pending || (draft.mode === "off" && old.mode === "off")
                }
              >
                {pending === "save" ? "Saving…" : "Save alerts"}
              </button>
            </footer>
          </form>
        )}
      </div>
    </Modal>
  );
}
