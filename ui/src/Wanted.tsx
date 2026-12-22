import { useEffect, useState, useRef, type ReactNode } from "react";
import {
  ArrowRight,
  ChevronLeft,
  ChevronRight,
  ChevronDown,
  Search,
  RefreshCw,
  CircleCheck,
  CircleAlert,
  ExternalLink,
  Check,
} from "lucide-react";
import {
  type Book,
  type Item,
  type Act,
  type Library,
  type Row,
  type Job,
  clientNames,
  decision,
  moment,
} from "./model";
import { Modal, Notice, Copy } from "./common";

export type Workspace = {
  data: Library;
  demo: boolean;
  act: Act;
  busy: boolean;
};
function status(b: Book) {
  if (b.partial) return "Partial";
  if (!b.searched) return "Not searched";
  return b.items.length
    ? b.items.length + " match" + (b.items.length > 1 ? "es" : "")
    : "No matches";
}
function statusKey(b: Book) {
  return b.partial
    ? "partial"
    : !b.searched
      ? "new"
      : b.items.length
        ? "match"
        : "none";
}

function Progress({ job, act, busy }: { job: Job; act: Act; busy: boolean }) {
  const [now, tick] = useState(() => Date.now());
  useEffect(() => {
    if (job.running) {
      const timer = setInterval(() => tick(Date.now()), 1000);
      return () => clearInterval(timer);
    }
  }, [job.running]);
  const wait = Math.ceil(job.wait - now / 1000);
  return (
    <Notice error={job.error}>
      <div className="progress">
        <div>
          <b>{job.message}</b>
          <small>
            {job.count} of {job.total} titles complete · {job.requests} page
            requests · {job.cached} cached{" "}
            {wait > 0 && job.running ? " · Next page in " + wait + "s" : ""}
          </small>
        </div>
        {job.running && (
          <button disabled={busy} onClick={() => act("cancel")}>
            Stop search
          </button>
        )}
      </div>
    </Notice>
  );
}

function Source({ item }: { item: Item }) {
  return (
    <div className="source">
      <a href={item.url} target="_blank" rel="noreferrer">
        View source <ExternalLink />
      </a>
      {item.hash ? (
        <code>Info hash · {item.hash}</code>
      ) : (
        <b>Invalid info hash. Approval unavailable.</b>
      )}
    </div>
  );
}

function Inspector({
  book,
  data,
  demo,
  act,
  busy,
  back,
}: { book: Book; back: () => void } & Workspace) {
  const [index, change] = useState(0);
  const i = Math.min(index, Math.max(0, book.items.length - 1));
  const item = book.items[i];
  const [review, setReview] = useState<Item | null>(null);
  const [error, fail] = useState(false);
  const row = item && decision(data.history, item);
  const [acknowledged, acknowledge] = useState("");
  const prior = book.prior;
  const alreadyChecked = !!prior && acknowledged === prior.check + item?.id;
  const confirmAnother =
    item && prior && !prior.blocked ? (
      <label className="option">
        <input
          type="checkbox"
          checked={alreadyChecked}
          onChange={(e) =>
            acknowledge(e.target.checked ? prior.check + item.id : "")
          }
        />
        <span>I checked my library and want another edition.</span>
      </label>
    ) : null;
  const paused = data.settings.paused;
  const locked = busy || !!data.job?.running;
  const choose = async (endpoint: string) => {
    if (!review) return;
    const result = await act(endpoint, {
      book_id: book.id,
      item_id: review.id,
      ...(endpoint === "approve"
        ? {
            paused,
            confirm: "approve-one",
            previous: alreadyChecked ? prior?.check : "",
          }
        : {}),
    });
    if (result) {
      setReview(null);
      fail(false);
    } else fail(true);
  };
  const waiting = !!data.job?.running;
  return (
    <aside className="inspector" aria-label="Result details">
      <button className="link mobileBack" onClick={back}>
        <ChevronLeft />
        All titles
      </button>
      <div className="insTop">
        <div>
          <h2>{book.title}</h2>
          <p>{book.author || "Unknown author"}</p>
        </div>
        {book.items.length > 1 && (
          <div className="pager">
            <button
              className="bare"
              aria-label="Previous result"
              disabled={!i}
              onClick={() => change(i - 1)}
            >
              <ChevronLeft />
            </button>
            {i + 1} of {book.items.length}
            <button
              className="bare"
              aria-label="Next result"
              disabled={i === book.items.length - 1}
              onClick={() => change(i + 1)}
            >
              <ChevronRight />
            </button>
          </div>
        )}
      </div>
      {prior && (!row || prior.blocked) && (
        <Notice error={prior.blocked}>
          <b>{prior.blocked ? "Submission on hold." : "Possible duplicate."}</b>{" "}
          {prior.client} · {prior.status} · {moment(prior.time)}.{" "}
          {prior.blocked
            ? "Resolve the earlier submission in History first."
            : "Check History and your library before adding another edition."}
        </Notice>
      )}
      {!item ? (
        <div className="empty">
          <Search />
          <h3>{book.searched ? "No matches" : "Not searched"}</h3>
          <p>
            {book.searched
              ? "This search returned no candidates. Try again after the saved search expires."
              : "Check the box next to the title, then choose Search selected."}
          </p>
          {!!book.searched && !demo && (
            <small>Last searched {moment(book.searched)}</small>
          )}
        </div>
      ) : (
        <>
          <div className={"reason" + (item.strong ? "" : " warn")}>
            {item.strong ? <CircleCheck /> : <CircleAlert />}
            {item.reason}
          </div>
          <h3>{item.name}</h3>
          <dl>
            {[
              ["Narrator", item.narrator],
              ["Language", item.language],
              ["Format", item.format],
              ["Duration", item.duration],
              ["Size", item.size],
              ["Year", item.year],
            ]
              .filter((pair) => pair[1])
              .map(([k, v]) => (
                <div key={k}>
                  <dt>{k}:</dt>
                  <dd>{v}</dd>
                </div>
              ))}
          </dl>
          {!demo && (
            <>
              <Source item={item} />
              <small>
                {book.partial ? "Partial results · " : ""}Searched{" "}
                {moment(book.searched)}
              </small>
            </>
          )}
          <div className="bottom">
            {row ? (
              <Notice>
                <b>{row.status}. </b>
                {row.message}
              </Notice>
            ) : (
              <>
                <p>
                  {demo
                    ? "Demo results never reach a download client."
                    : !data.settings.enabled
                      ? "Search only. Connect a client in Settings to approve."
                      : !item.hash
                        ? "Check the source manually."
                        : paused
                          ? "Approved items will be added paused."
                          : "Approved downloads will start immediately."}
                </p>
                {item.magnet ? (
                  <>
                    {confirmAnother}
                    {(!prior || alreadyChecked) && (
                      <Copy
                        value={item.magnet}
                        label="Copy magnet for manual review"
                      />
                    )}
                  </>
                ) : (
                  <button
                    disabled={
                      locked ||
                      !item.hash ||
                      !data.settings.enabled ||
                      prior?.blocked
                    }
                    className="primary wide"
                    onClick={() => {
                      acknowledge("");
                      setReview(item);
                      fail(false);
                    }}
                  >
                    Review approval <ArrowRight />
                  </button>
                )}
                {!demo && (
                  <button
                    className="link dismiss"
                    disabled={locked}
                    onClick={() =>
                      act("dismiss", { book_id: book.id, item_id: item.id })
                    }
                  >
                    Dismiss this result
                  </button>
                )}
              </>
            )}
          </div>
        </>
      )}
      {review && (
        <Modal busy={busy} close={() => setReview(null)}>
          <h2 id="modal-title">
            {demo ? "Simulate approval?" : "Approve one result?"}
          </h2>
          <p>
            Wanted: <b>{book.title}</b> by {book.author || "Unknown author"}
          </p>
          <h3>{review.name}</h3>
          <p>
            {[
              review.narrator,
              review.language,
              review.format,
              review.duration,
              review.size,
            ]
              .filter(Boolean)
              .join(" · ")}
          </p>
          {!review.strong && <Notice error>{review.reason}</Notice>}
          {!demo && <Source item={review} />}
          {prior && (
            <>
              <Notice error>
                <b>Possible duplicate.</b> {prior.name} · {prior.client} ·{" "}
                {prior.status} · {moment(prior.time)}
              </Notice>
              {confirmAnother}
            </>
          )}
          <p>
            {demo ? (
              "This records a sample decision in History. Nothing will be sent."
            ) : (
              <>
                Send only this result to{" "}
                <b>{clientNames[data.settings.client]}</b> using{" "}
                {data.settings.client === "qbittorrent" ? (
                  <>
                    the <b>audiobooks</b> category
                  </>
                ) : (
                  <>
                    the folder <b>{data.settings.destination}</b>
                  </>
                )}
                . It will{" "}
                <b>
                  {paused ? "start paused" : "start downloading immediately"}
                </b>
                . Confirm that you have permission to download this edition.
              </>
            )}
          </p>
          {error && (
            <Notice error>
              Approval could not be confirmed. Close this dialog to check the
              message and History before trying again.
            </Notice>
          )}
          <footer>
            <button disabled={busy} onClick={() => setReview(null)}>
              Cancel
            </button>
            {demo && (
              <button
                className="link"
                disabled={busy}
                onClick={() => choose("dismiss")}
              >
                Dismiss
              </button>
            )}
            <button
              disabled={
                locked ||
                error ||
                waiting ||
                !!(prior && (prior.blocked || !alreadyChecked))
              }
              className="primary"
              onClick={() => choose("approve")}
            >
              {busy
                ? "Checking…"
                : demo
                  ? "Simulate approval"
                  : paused
                    ? "Approve paused"
                    : "Approve & start"}{" "}
              <Check />
            </button>
          </footer>
        </Modal>
      )}
    </aside>
  );
}

export function Wanted(props: Workspace & { notice: ReactNode }) {
  const { data, demo, busy, act } = props;
  const [filter, filterBy] = useState(""),
    [query, queryBy] = useState("");
  const [selected, select] = useState<string[]>(demo ? ["0"] : []);
  const [current, focus] = useState(
    data.books.find((b) => b.items.length)?.id || data.books[0]?.id,
  );
  const [mobile, open] = useState(false);
  const list = useRef<HTMLDivElement>(null);
  const limit = data.settings.titles;
  const running = !!data.job?.running,
    locked = busy || running;
  const visible = data.books.filter(
    (book) =>
      (!filter || filter === statusKey(book)) &&
      (book.title + " " + book.author)
        .toLowerCase()
        .includes(query.toLowerCase().trim()),
  );
  const book = visible.find((b) => b.id === current) || visible[0];
  const checked = selected
    .filter((id) => data.books.some((b) => b.id === id))
    .slice(0, limit);
  const hidden = checked.filter(
    (id) => !visible.some((b) => b.id === id),
  ).length;
  function view(b: Book) {
    focus(b.id);
    if (window.matchMedia("(max-width: 800px)").matches) {
      open(true);
      window.scrollTo(0, 0);
    }
  }
  async function run() {
    if (await act("search", { ids: checked })) {
      focus(checked[0]);
      select([]);
      filterBy("");
      queryBy("");
      open(false);
    }
  }
  async function refresh() {
    if (await act("refresh")) {
      select(demo ? ["0"] : []);
      focus(demo ? "0" : "");
      open(false);
      filterBy("");
      queryBy("");
    }
  }
  return (
    <div className={mobile && book ? "mobileInspect" : ""}>
      <div className="topline">
        <div>
          <h1>Wanted audiobooks</h1>
          <p>
            Select up to {limit} {limit === 1 ? "title" : "titles"} to search on
            AudioBookBay.
          </p>
        </div>
        <div className="buttons">
          <button
            title={demo ? "Reset demo" : "Read LazyLibrarian again"}
            disabled={locked}
            onClick={refresh}
          >
            <RefreshCw />
            Refresh
          </button>
          <button
            disabled={locked || !checked.length}
            className="primary"
            onClick={run}
          >
            <Search />
            Search selected ({checked.length})
          </button>
        </div>
      </div>
      {props.notice}
      {data.job && <Progress job={data.job} act={act} busy={busy} />}
      <div className="workspace">
        <div ref={list} className="list">
          <div className="filters">
            <label className="filter">
              <Search />
              <input
                type="search"
                aria-label="Filter by title or author"
                placeholder="Filter by title or author"
                value={query}
                onChange={(e) => queryBy(e.target.value)}
              />
            </label>
            <label className="dropdown">
              <select
                aria-label="Filter by status"
                value={filter}
                onChange={(e) => filterBy(e.target.value)}
              >
                <option value="">All statuses</option>
                <option value="match">Matches</option>
                <option value="new">Not searched</option>
                <option value="none">No matches</option>
                <option value="partial">Partial</option>
              </select>
              <ChevronDown />
            </label>
          </div>
          {(hidden > 0 || checked.length === limit) && (
            <div className="selection">
              {hidden
                ? hidden + " selected outside this view"
                : "Selection limit reached"}
              <button className="link" onClick={() => select([])}>
                Clear selection
              </button>
            </div>
          )}
          {visible.map((b) => (
            <div
              key={b.id}
              className={"row " + (b.id === book?.id ? "active" : "")}
            >
              <input
                type="checkbox"
                aria-label={"Select " + b.title}
                checked={checked.includes(b.id)}
                disabled={
                  locked || (!checked.includes(b.id) && checked.length >= limit)
                }
                onChange={(e) => {
                  select(
                    e.target.checked
                      ? [...checked, b.id]
                      : checked.filter((k) => k !== b.id),
                  );
                  focus(b.id);
                }}
              />
              <button
                className="rowButton"
                onClick={() => view(b)}
                aria-pressed={b.id === book?.id}
              >
                <span>
                  <b>{b.title}</b>
                  <small>{b.author || "Unknown author"}</small>
                  {b.prior && (
                    <small className="prior">
                      {b.prior.blocked
                        ? "Submission on hold"
                        : "Previous submission"}
                    </small>
                  )}
                </span>
                <span className={"status " + statusKey(b)}>{status(b)}</span>
                <ChevronRight />
              </button>
            </div>
          ))}
          {!visible.length && (
            <div className="empty">
              <h3>
                {data.books.length
                  ? "No titles match these filters"
                  : "No wanted audiobooks"}
              </h3>
              {data.books.length ? (
                <button
                  onClick={() => {
                    filterBy("");
                    queryBy("");
                  }}
                >
                  Clear filters
                </button>
              ) : (
                <p>
                  Mark a title as wanted in LazyLibrarian’s audiobook list, then
                  refresh.
                </p>
              )}
            </div>
          )}
          {!demo && (
            <small className="last">
              {data.books.length} wanted · Last refreshed {moment(data.updated)}
            </small>
          )}
        </div>
        {book && (
          <Inspector
            key={book.id}
            {...props}
            book={book}
            back={() => {
              open(false);
              requestAnimationFrame(() =>
                list.current
                  ?.querySelector<HTMLButtonElement>(".active button")
                  ?.focus(),
              );
            }}
          />
        )}
      </div>
    </div>
  );
}

export function History({ data, act, demo, busy }: Workspace) {
  const [hold, choose] = useState<Row | null>(null);
  const [absent, set] = useState(false);
  async function check(row: Row) {
    const res = await act("recheck", { key: row.id });
    if (res?.absent) {
      choose(row);
      set(false);
    }
  }
  return (
    <section className="history">
      <h1>History</h1>
      <p>
        {demo
          ? "Sample decisions last until you refresh the demo or close this page."
          : "Check each handoff or restore a dismissed result. A confirmed handoff does not mean the download finished."}
      </p>
      {!data.history.length ? (
        <div className="empty">
          <h3>No decisions yet</h3>
          <p>Approvals and dismissed results will appear here.</p>
        </div>
      ) : (
        data.history.map((row) => (
          <article key={row.id}>
            <div>
              <small>
                {moment(row.time)} · {row.book}
              </small>
              <h3>{row.name}</h3>
              <p>
                <b>{row.status}</b> · {row.message}
              </p>
              {!demo && (
                <div className="source">
                  <a href={row.url} target="_blank" rel="noreferrer">
                    View source <ExternalLink />
                  </a>
                  <code>{row.hash}</code>
                </div>
              )}
            </div>
            {row.status === "Dismissed" && (
              <button
                disabled={busy || data.job?.running}
                onClick={() => act("restore", { key: row.id })}
              >
                Restore
              </button>
            )}
            {row.status === "Unconfirmed" && (
              <button
                disabled={busy || data.job?.running}
                onClick={() => check(row)}
              >
                Check again
              </button>
            )}
          </article>
        ))
      )}
      {hold && (
        <Modal busy={busy} close={() => choose(null)}>
          <h2 id="modal-title">Hash not found</h2>
          <h3>{hold.name}</h3>
          <p>
            Check the download client directly. Clearing the hold allows you to
            review this result again after one minute. It does not send
            anything.
          </p>
          <label className="option">
            <input
              type="checkbox"
              checked={absent}
              onChange={(e) => set(e.target.checked)}
            />
            I confirmed the torrent is absent.
          </label>
          <footer>
            <button onClick={() => choose(null)}>Keep hold</button>
            <button
              disabled={!absent || busy}
              onClick={async () => {
                await act("recheck", { key: hold.id, release: true });
                choose(null);
              }}
            >
              Clear hold
            </button>
          </footer>
        </Modal>
      )}
    </section>
  );
}
