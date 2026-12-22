import { useState, type FormEvent } from "react";
import { ArrowLeft, ArrowRight, Check } from "lucide-react";
import {
  api,
  defaults,
  clientNames,
  type ClientKind,
  offline,
  type Settings,
  type Reply,
  type State,
  message,
} from "./model";
import { Secret, Notice, Help, Copy } from "./common";

const labels = ["Access", "LazyLibrarian", "AudioBookBay", "Downloads"];
const limits = [
  ["titles", "Titles per run", 1, 20],
  ["results", "Results per title", 1, 8],
  ["delay", "Seconds between requests", 10, 600],
  ["requests", "Requests per run", 1, 60],
  ["days", "Match cache (days)", 1, 30],
  ["empty_days", "No matches (days)", 1, 30],
] as const;

function Offline() {
  return (
    <section className="wizard">
      <h1>Connect services</h1>
      <p>This preview uses sample books only.</p>
      <div className="panel">
        <h2>Open the Docker app</h2>
        <p>
          Extract the ChapterSift ZIP. In the extracted folder, open a terminal
          and run the command below.
        </p>
        <pre>docker compose up -d --build</pre>
        <Copy value="docker compose up -d --build" label="Copy command" />
        <p>
          On the Docker computer, open{" "}
          <a href="http://localhost:18787" target="_blank" rel="noreferrer">
            http://localhost:18787
          </a>{" "}
          and choose <b>Connect services</b>. If you changed the host port, use
          that port instead. For a remote server, see page 6 of the guide.
        </p>
        <p>This file never collects credentials or sends downloads.</p>
      </div>
    </section>
  );
}
export function Login({
  done,
  back,
}: {
  done: () => Promise<void>;
  back: () => void;
}) {
  const [password, set] = useState(""),
    [error, fail] = useState(""),
    [busy, lock] = useState(false);
  async function login(e: FormEvent) {
    e.preventDefault();
    lock(true);
    try {
      await api("access/login", { password });
      await done();
    } catch (e) {
      fail(message(e));
    } finally {
      lock(false);
    }
  }
  return (
    <section className="wizard login">
      <h1>Welcome back</h1>
      <p>Sign in to review your wanted audiobooks.</p>
      <form className="panel" onSubmit={login}>
        <Secret
          login
          label="ChapterSift password"
          value={password}
          onChange={set}
        />
        {error && <Notice error>{error}</Notice>}
        <Help label="Forgot your password?">
          Use the password reset steps in the setup guide on your Docker host.
          Your service settings stay in place.
        </Help>
        <footer>
          <button type="button" onClick={back}>
            Try demo
          </button>
          <button className="primary" disabled={busy}>
            {busy ? "Signing in…" : "Sign in"} <ArrowRight />
          </button>
        </footer>
      </form>
    </section>
  );
}
type Props = {
  logout: () => Promise<void>;
  state: State;
  finish: (s: string) => Promise<void>;
  created: () => void;
  back: () => void;
};
export function Setup({ logout, state, finish, created, back }: Props) {
  const saved = state.configured ? state.settings : undefined;
  const [step, go] = useState(state.auth ? 1 : 0);
  const [cfg, set] = useState<Settings>(saved || defaults);
  const [pwd, setPwd] = useState(""),
    [confirm, repeat] = useState("");
  const [error, fail] = useState(""),
    [info, note] = useState(""),
    [busy, lock] = useState(false);
  if (offline) return <Offline />;
  const update = (values: Partial<Settings>) => {
    set({ ...cfg, ...values });
    fail("");
  };
  const keepLL = !!saved && saved.ll_url === cfg.ll_url;
  const keepClientPassword =
    !!saved?.enabled &&
    cfg.client === saved.client &&
    saved.qb_url === cfg.qb_url &&
    saved.qb_user === cfg.qb_user;
  function move(to: number) {
    note("");
    fail("");
    if (to < 0) {
      back();
      return;
    }
    go(to);
    window.scrollTo(0, 0);
  }
  async function next(e: FormEvent) {
    e.preventDefault();
    if (busy) return;
    lock(true);
    fail("");
    note("");
    try {
      if (step === 0) {
        if (!state.auth) {
          if (pwd !== confirm) throw Error("Passwords do not match.");
          await api("access/create", { password: pwd });
          setPwd("");
          repeat("");
          created();
        }
        move(1);
        return;
      }
      const reply = await api<Reply>("settings", {
        settings: cfg,
        revision: state.configured ? state.revision : "",
        stage: step === 1 ? "library" : step === 2 ? "source" : "save",
      });
      if (step === 3) {
        await finish(reply.message || "Saved.");
        return;
      }
      move(step + 1);
      if (step === 1) note(reply.message || "");
    } catch (e) {
      fail(message(e));
    } finally {
      lock(false);
    }
  }
  return (
    <section className="wizard">
      <h1>{saved ? "Service settings" : "Connect services"}</h1>
      <p>Keep using your current folders and download settings.</p>
      <ol className="steps">
        {labels.map((l, i) => (
          <li
            key={l}
            aria-current={i === step ? "step" : undefined}
            className={i < step ? "done" : i === step ? "now" : ""}
          >
            <span>{i < step ? <Check /> : i + 1}</span>
            <b>
              {i + 1} {l}
            </b>
          </li>
        ))}
      </ol>
      <form className="panel" onSubmit={next} key={step}>
        <fieldset disabled={busy}>
          {step === 0 && (
            <>
              <h2>
                {state.auth
                  ? "ChapterSift access"
                  : "Create a ChapterSift password"}
              </h2>
              {state.auth ? (
                <>
                  <p>
                    You're signed in as the owner. Continue to review your
                    connections.
                  </p>
                  <button className="link" type="button" onClick={logout}>
                    Sign out
                  </button>
                </>
              ) : !state.local ? (
                <Notice error>
                  Set the first password through localhost on the Docker host.
                  See the setup guide for remote access.
                </Notice>
              ) : (
                <>
                  <p>
                    Choose a separate password to protect your settings and
                    approvals. Use at least 12 characters.
                  </p>
                  <Secret
                    label="New ChapterSift password"
                    value={pwd}
                    onChange={setPwd}
                    create
                  />
                  <Secret
                    label="Confirm password"
                    value={confirm}
                    onChange={repeat}
                    create
                  />
                  <p className="hint">
                    This creates one local owner. You can finish setup later by
                    signing in.
                  </p>
                </>
              )}
            </>
          )}
          {step === 1 && (
            <>
              <h2>Connect LazyLibrarian</h2>
              <p>Use a read-only API key to import wanted audiobooks.</p>
              <label className="field">
                LazyLibrarian URL
                <input
                  required
                  autoComplete="off"
                  placeholder="http://lazylibrarian:5299"
                  value={cfg.ll_url}
                  onChange={(e) =>
                    update({ ll_url: e.target.value, ll_key: "" })
                  }
                />
                <span>Use an address the Docker container can reach.</span>
              </label>
              <Secret
                label="API key"
                value={cfg.ll_key || ""}
                onChange={(v) => update({ ll_key: v })}
                required={!keepLL}
                placeholder={keepLL ? "Leave blank to keep the saved key" : ""}
              />
              <Help label="Where do I find this?">
                <p>
                  In LazyLibrarian, open Config and find the API section under
                  Interface. Enable API access and save. Copy the API Read-Only
                  key if available. The test reads the wanted list without
                  triggering a search.
                </p>
                <p>
                  Enter the service URL, including any base path. If the app is
                  on another host, use that machine’s private hostname or IP and
                  the published port. A Docker service name works on a shared
                  network. Inside this container, localhost points to
                  ChapterSift.
                </p>
                <p>
                  Use HTTPS for connections across untrusted networks. HTTP
                  sends credentials in clear text.
                </p>
              </Help>
            </>
          )}
          {step === 2 && (
            <>
              <h2>Set the search source</h2>
              <p>
                ChapterSift searches only the titles you select. Setup won’t
                contact AudioBookBay.
              </p>
              {info && <Notice>{info}</Notice>}
              <label className="field">
                AudioBookBay domain
                <input
                  autoComplete="off"
                  required
                  placeholder="Enter the domain you use"
                  value={cfg.abb_url}
                  onChange={(e) => update({ abb_url: e.target.value })}
                />
                <span>
                  Paste the HTTPS home address. Leave out search terms and login
                  details.
                </span>
              </label>
              <p className="hint">
                Up to {cfg.titles} titles, {cfg.results} results each and{" "}
                {cfg.requests} page requests per run. ChapterSift waits{" "}
                {cfg.delay} seconds between pages and stops on blocks or
                unexpected responses.
              </p>
              <Help label="Adjust limits and cache">
                <div className="limits">
                  {limits.map(([k, l, min, max]) => (
                    <label key={k} className="field">
                      {l}
                      <input
                        type="number"
                        min={min}
                        max={max}
                        value={cfg[k] || ""}
                        required
                        onChange={(e) => update({ [k]: +e.target.value })}
                      />
                      <span>
                        {min}–{max}
                      </span>
                    </label>
                  ))}
                </div>
              </Help>
            </>
          )}
          {step === 3 && (
            <>
              <h2>Choose how to approve</h2>
              <p>
                Review results yourself or send one approved item to a download
                client.
              </p>
              <label className="option">
                <input
                  type="radio"
                  name="delivery"
                  checked={!cfg.enabled}
                  onChange={() => update({ enabled: false })}
                />
                <span>
                  <b>Search only</b>
                  <small>
                    Copy a magnet manually. You can connect later.
                    {saved?.enabled
                      ? " Saving removes the stored download client login."
                      : ""}
                  </small>
                </span>
              </label>
              <label className="option">
                <input
                  type="radio"
                  name="delivery"
                  checked={cfg.enabled}
                  onChange={() => update({ enabled: true })}
                />
                <span>
                  <b>Connect a download client</b>
                  <small>
                    Use qBittorrent, Transmission or Deluge. Each submission
                    needs your approval.
                  </small>
                </span>
              </label>
              {cfg.enabled && (
                <>
                  <label className="field">
                    Download client
                    <select
                      value={cfg.client}
                      onChange={(e) =>
                        update({
                          client: e.target.value as ClientKind,
                          qb_url: "",
                          qb_user: "",
                          qb_password: "",
                          destination: "",
                          paused: true,
                        })
                      }
                    >
                      {Object.entries(clientNames).map(([id, name]) => (
                        <option key={id} value={id}>
                          {name}
                        </option>
                      ))}
                    </select>
                    <span>
                      {cfg.client === "qbittorrent"
                        ? "Check that the existing audiobooks category routes to your watched folder."
                        : cfg.client === "transmission"
                          ? "Use the RPC service. Leave both login fields empty only if authentication is disabled."
                          : "Connect to the intended daemon in Deluge Web first. ChapterSift will never switch it."}
                    </span>
                  </label>
                  <label className="field">
                    Web UI URL
                    <input
                      required
                      placeholder={
                        {
                          qbittorrent: "http://downloader:8080",
                          transmission: "http://transmission:9091",
                          deluge: "http://deluge:8112",
                        }[cfg.client]
                      }
                      value={cfg.qb_url}
                      onChange={(e) =>
                        update({ qb_url: e.target.value, qb_password: "" })
                      }
                    />
                    <span>
                      Use the base address and port reachable from Docker.
                    </span>
                  </label>
                  {cfg.client !== "deluge" && (
                    <label className="field">
                      Username
                      <input
                        required={
                          cfg.client === "qbittorrent" || !!cfg.qb_password
                        }
                        autoComplete="off"
                        value={cfg.qb_user}
                        onChange={(e) =>
                          update({ qb_user: e.target.value, qb_password: "" })
                        }
                      />
                    </label>
                  )}
                  <Secret
                    label="Web UI password"
                    required={
                      !keepClientPassword &&
                      (cfg.client !== "transmission" || !!cfg.qb_user)
                    }
                    value={cfg.qb_password || ""}
                    onChange={(v) => update({ qb_password: v })}
                    placeholder={
                      keepClientPassword
                        ? "Leave blank to keep the saved password"
                        : ""
                    }
                  />
                  {cfg.client !== "qbittorrent" && (
                    <label className="field">
                      Destination folder
                      <input
                        required
                        value={cfg.destination}
                        placeholder="/downloads/audiobooks"
                        onChange={(e) =>
                          update({ destination: e.target.value })
                        }
                      />
                      <span>
                        Use the absolute path as {clientNames[cfg.client]} sees
                        it. Check that the folder exists and is writable.{" "}
                        {cfg.client === "deluge" &&
                          "Move completed is disabled for this item only."}
                      </span>
                    </label>
                  )}
                  <label className="option">
                    <input
                      type="checkbox"
                      checked={cfg.paused}
                      onChange={(e) => update({ paused: e.target.checked })}
                    />
                    <span>
                      <b>Start approved items paused</b>
                      <small>
                        {cfg.paused
                          ? "Check the destination before resuming in " +
                            clientNames[cfg.client] +
                            "."
                          : "Approved downloads will start immediately."}
                      </small>
                    </span>
                  </label>
                  <Help label="What does the connection test do?">
                    {cfg.client === "qbittorrent"
                      ? "ChapterSift checks Web API access and the audiobooks category."
                      : "ChapterSift checks access and the folder format. It cannot verify folder permissions."}{" "}
                    The test adds nothing. Use HTTPS outside a trusted network.
                  </Help>
                </>
              )}
            </>
          )}
        </fieldset>
        {error && <Notice error>{error}</Notice>}
        <footer>
          <button type="button" disabled={busy} onClick={() => move(step - 1)}>
            <ArrowLeft /> Back
          </button>
          <button
            className="primary"
            disabled={busy || (step === 0 && !state.local && !state.auth)}
          >
            {busy
              ? "Working…"
              : step === 0
                ? state.auth
                  ? "Continue"
                  : "Create password"
                : step === 1
                  ? "Test & continue"
                  : step === 2
                    ? "Continue"
                    : cfg.enabled
                      ? "Test & save"
                      : "Save & open"}
            <ArrowRight />
          </button>
        </footer>
      </form>
    </section>
  );
}
