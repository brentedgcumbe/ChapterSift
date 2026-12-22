export const clientNames = {
  qbittorrent: "qBittorrent",
  transmission: "Transmission",
  deluge: "Deluge",
} as const;
export type ClientKind = keyof typeof clientNames;
export type Settings = {
  ll_url: string;
  ll_key?: string;
  abb_url: string;
  client: ClientKind;
  destination: string;
  qb_url: string;
  qb_user: string;
  qb_password?: string;
  enabled: boolean;
  paused: boolean;
  delay: number;
  titles: number;
  requests: number;
  results: number;
  days: number;
  empty_days: number;
};
export const defaults: Settings = {
  ll_url: "",
  abb_url: "",
  client: "qbittorrent",
  destination: "",
  qb_url: "",
  qb_user: "",
  enabled: false,
  paused: true,
  delay: 30,
  titles: 5,
  requests: 20,
  results: 3,
  days: 7,
  empty_days: 3,
};
export type Item = {
  id: string;
  key: string;
  name: string;
  strong: boolean;
  reason: string;
  url: string;
  hash: string;
  magnet?: string;
  narrator?: string;
  format?: string;
  language?: string;
  duration?: string;
  size?: string;
  year?: string;
};
export type Book = {
  id: string;
  title: string;
  author: string;
  items: Item[];
  searched: number;
  partial?: boolean;
  prior?: {
    blocked: boolean;
    status: string;
    name: string;
    client: string;
    time: number;
    check: string;
  };
};
export type Row = {
  id: string;
  key: string;
  book: string;
  author: string;
  name: string;
  hash: string;
  url: string;
  status: string;
  message: string;
  time: number;
};
export type Job = {
  running: boolean;
  error: boolean;
  message: string;
  count: number;
  total: number;
  requests: number;
  cached: number;
  wait: number;
};
export type Library = {
  settings: Settings;
  revision: string;
  books: Book[];
  history: Row[];
  job?: Job;
  updated: number;
};
export type Access = { owner: boolean; auth: boolean; local: boolean };
export type State = Access &
  ({ configured?: false } | ({ configured: true } & Library));
export type Reply = { message?: string; absent?: boolean; status?: string };
export type Act = (
  endpoint: string,
  values?: Record<string, unknown>,
) => Promise<Reply | undefined>;
export const offline =
  location.protocol === "file:" ||
  document.documentElement.hasAttribute("data-preview");
export const moment = (seconds: number) =>
  new Date(seconds * 1000).toLocaleString(undefined, {
    dateStyle: "medium",
    timeStyle: "short",
  });

export async function api<T>(path: string, values?: unknown): Promise<T> {
  if (offline) throw Error("Open the Docker app to connect services.");
  const res = await fetch(
    "/api/" + path,
    values === undefined
      ? { cache: "no-store" }
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Finder": "1" },
          body: JSON.stringify(values),
        },
  );
  const result = await res.json();
  if (!res.ok) throw Error(result.error || "Could not complete this action.");
  return result;
}
export const message = (e: unknown) =>
  e instanceof Error && !(e instanceof TypeError || e instanceof SyntaxError)
    ? e.message
    : "ChapterSift could not reach the server. Check Docker and reload. Check History before approving again.";
export function decision(rows: Row[], item: Item) {
  return (
    rows.find((r) => r.id === "send:" + item.hash) ||
    rows.find((r) => r.id === "skip:" + item.key)
  );
}
