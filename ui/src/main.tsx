import { createRoot } from "react-dom/client";
import { useEffect, useState, useRef } from "react";
import { Headphones, ArrowLeft, ArrowRight, LogOut } from "lucide-react";
import { Login, Setup } from "./Setup";
import { Wanted, History } from "./Wanted";
import { sample, simulate } from "./demo";
import {
  api,
  offline,
  message,
  type Act,
  type Reply,
  type State,
  type Job,
} from "./model";
import { Notice } from "./common";
import { Diagnostics } from "./Diagnostics";
import "./style.css";

type Page = "Wanted" | "Settings" | "History" | "Login";
const guest = { owner: false, auth: false, local: true };
function App() {
  const [state, set] = useState<State | null>(offline ? guest : null);
  const [demoData, updateDemo] = useState(sample);
  const [page, open] = useState<Page>("Wanted");
  const [alert, notify] = useState({ text: "", error: false });
  const [busy, setBusy] = useState(false);
  const sequence = useRef(0);
  const reload = async (first = false) => {
    const id = ++sequence.current;
    const current = await api<State>("state");
    if (id !== sequence.current) return;
    set(current);
    if (!current.auth && current.owner) open("Login");
    else if (first && current.auth && !current.configured) open("Settings");
  };
  useEffect(() => {
    if (!offline)
      reload(true).catch((e) => notify({ text: message(e), error: true }));
  }, []);
  const isRunning = state?.configured && state.job?.running;
  useEffect(() => {
    if (!isRunning || busy) return;
    let active = true,
      pending = false;
    const timer = setInterval(async () => {
      if (pending) return;
      pending = true;
      try {
        const { job } = await api<{ job: Job | null }>("progress");
        if (!active) return;
        if (
          !job?.running ||
          job.count !== (state?.configured ? state.job?.count : 0)
        )
          await reload();
        else set((s) => (s?.configured ? { ...s, job } : s));
      } catch (e) {
        if (active) notify({ text: message(e), error: true });
      } finally {
        pending = false;
      }
    }, 1600);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [isRunning, busy, state?.configured ? state.job?.count : 0]);
  if (!state)
    return (
      <main>
        <h1>ChapterSift</h1>
        {alert.text ? (
          <>
            <Notice error>{alert.text}</Notice>
            <button onClick={() => location.reload()}>Retry</button>
          </>
        ) : (
          <p>Opening library…</p>
        )}
      </main>
    );
  const demo = !state.configured;
  const data = state.configured ? state : demoData;
  const loginNeeded = !state.auth && state.owner;
  function nav(to: Page) {
    if (busy) return;
    notify({ text: "", error: false });
    open(to === "Settings" && loginNeeded ? "Login" : to);
    window.scrollTo(0, 0);
  }
  const act: Act = async (endpoint, body = {}) => {
    if (busy) return;
    setBusy(true);
    notify({ text: "", error: false });
    try {
      if (demo) {
        const [next, text] = simulate(demoData, endpoint, body);
        updateDemo(next);
        notify({ text, error: false });
        return { message: text };
      }
      const reply = await api<Reply>(endpoint, {
        revision: data.revision,
        ...body,
      });
      await reload();
      if (endpoint !== "search")
        notify({
          text: reply.message || "",
          error:
            reply.status === "Unconfirmed" ||
            reply.status === "Check category" ||
            reply.status === "Check folder",
        });
      return reply;
    } catch (e) {
      notify({ text: message(e), error: true });
      await reload().catch(() => {});
      return;
    } finally {
      setBusy(false);
    }
  };
  const logout = async () => {
    sequence.current++;
    try {
      await api("logout", {});
      set({ owner: true, auth: false, local: state.local });
      nav("Login");
    } catch (e) {
      notify({ text: message(e), error: true });
    }
  };
  const props = { data, demo, act, busy };
  const notice = alert.text ? (
    <Notice
      error={alert.error}
      close={() => notify({ text: "", error: false })}
    >
      {alert.text}
    </Notice>
  ) : busy ? (
    <Notice>Checking services…</Notice>
  ) : null;
  return (
    <>
      <header>
        <div className="nav">
          <button
            className="brand bare"
            disabled={busy}
            onClick={() => nav("Wanted")}
          >
            <Headphones />
            ChapterSift
          </button>
          {page !== "Login" && (
            <nav>
              {(["Wanted", "History", "Settings"] as Page[]).map((p) => (
                <button
                  key={p}
                  className={"bare " + (p === page ? "active" : "")}
                  aria-current={p === page ? "page" : undefined}
                  disabled={busy || !!(p === "Settings" && isRunning)}
                  onClick={() => nav(p)}
                >
                  {p}
                </button>
              ))}
            </nav>
          )}
          {page !== "Login" && (
            <div className="account">
              <span className={"status " + (demo ? "demo" : "match")}>
                {demo
                  ? "Demo mode"
                  : data.settings.enabled
                    ? "Library mode"
                    : "Search only"}
              </span>
              {demo ? (
                <button
                  className="bare"
                  disabled={busy}
                  onClick={() =>
                    nav(page === "Settings" ? "Wanted" : "Settings")
                  }
                >
                  {page === "Settings" ? (
                    <>
                      <ArrowLeft />
                      Back to demo
                    </>
                  ) : loginNeeded ? (
                    <>
                      Sign in
                      <ArrowRight />
                    </>
                  ) : (
                    <>
                      Connect services
                      <ArrowRight />
                    </>
                  )}
                </button>
              ) : (
                <button className="bare" disabled={busy} onClick={logout}>
                  <LogOut />
                  Sign out
                </button>
              )}
            </div>
          )}
        </div>
      </header>
      <main>
        {page !== "Wanted" && notice}
        {page === "Login" && (
          <Login
            done={async () => {
              await reload();
              nav("Wanted");
            }}
            back={() => nav("Wanted")}
          />
        )}
        {page === "Settings" && (
          <Setup
            logout={logout}
            state={state}
            created={() => set({ ...state, auth: true, owner: true })}
            finish={async (text) => {
              await reload();
              nav("Wanted");
              notify({ text, error: false });
            }}
            back={() => nav("Wanted")}
          />
        )}
        {page === "History" && <History {...props} />}
        {page !== "Login" && (
          <div hidden={page !== "Wanted"}>
            <Wanted
              key={demo ? "demo" : "live"}
              {...props}
              notice={page === "Wanted" ? notice : null}
            />
          </div>
        )}
        {state.auth && !offline && page !== "Login" && <Diagnostics />}
      </main>
    </>
  );
}
createRoot(document.getElementById("root")!).render(<App />);
