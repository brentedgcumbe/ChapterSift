import { useEffect, useState } from "react";
import { Bell, Download, FileText } from "lucide-react";
import { Alerts } from "./Alerts";
import { Copy, Modal, Notice } from "./common";
import { api, message } from "./model";

const issues = "https://github.com/brentedgcumbe/ChapterSift/issues";

function save(text: string) {
  // The download uses the exact snapshot the owner reviewed. No second request.
  const file = new Blob([text], { type: "text/plain;charset=utf-8" });
  const link = document.createElement("a");
  const href = URL.createObjectURL(file);
  link.href = href;
  link.download = "ChapterSift-diagnostics.txt";
  document.body.appendChild(link);
  link.click();
  link.remove();
  window.setTimeout(() => URL.revokeObjectURL(href), 30000);
}

function Preview({ close }: { close: () => void }) {
  const [range, choose] = useState("day");
  const [text, setText] = useState("");
  const [error, fail] = useState("");
  const [refresh, retry] = useState(0);
  useEffect(() => {
    let active = true;
    api<{ text: string }>("diagnostics?window=" + range)
      .then((report) => {
        if (active) setText(report.text);
      })
      .catch((e) => {
        if (active) fail(message(e));
      });
    return () => {
      active = false;
    };
  }, [range, refresh]);
  function update(next: string) {
    setText("");
    fail("");
    choose(next);
    retry((n) => n + 1);
  }
  return (
    <Modal close={close}>
      <div className="report">
        <h2 id="modal-title">Diagnostics</h2>
        <p>
          Review this snapshot before sharing it. Nothing is uploaded
          automatically.
        </p>
        <label className="scope">
          Time range
          <select value={range} onChange={(e) => update(e.target.value)}>
            <option value="day">Last 24 hours</option>
            <option value="week">Last 7 days</option>
            <option value="month">Last 30 days</option>
            <option value="all">Last 6 months</option>
          </select>
        </label>
        {error ? (
          <Notice error>{error}</Notice>
        ) : text ? (
          <pre tabIndex={0} role="region" aria-label="Report preview">
            {text}
          </pre>
        ) : (
          <p role="status">Preparing preview…</p>
        )}
        <div className="tools">
          <button type="button" className="link" onClick={() => update(range)}>
            Refresh preview
          </button>
          {text && <Copy value={text} label="Copy report" />}
        </div>
        <p className="hint">
          Up to 250 recent events. The local log expires after six calendar
          months. Downloaded files stay on your device.
        </p>
        <p className="hint">
          The report omits credentials, addresses, book details and torrent
          identifiers. Attach a reviewed copy to a{" "}
          <a href={issues} target="_blank" rel="noreferrer">
            GitHub issue
          </a>{" "}
          if useful.
        </p>
        <footer>
          <button type="button" onClick={close}>
            Close
          </button>
          <button
            type="button"
            className="primary"
            disabled={!text}
            onClick={() => save(text)}
          >
            <Download /> Download diagnostics
          </button>
        </footer>
      </div>
    </Modal>
  );
}

export function Diagnostics() {
  const [alerts, openAlerts] = useState(false);
  const [visible, show] = useState(false);
  return (
    <>
      <div className="support">
        <button className="link" type="button" onClick={() => openAlerts(true)}>
          <Bell /> Alerts
        </button>
        <button className="link" type="button" onClick={() => show(true)}>
          <FileText /> Diagnostics
        </button>
        <a href={issues} target="_blank" rel="noreferrer">
          Report an issue
        </a>
      </div>
      {alerts && <Alerts close={() => openAlerts(false)} />}
      {visible && <Preview close={() => show(false)} />}
    </>
  );
}
