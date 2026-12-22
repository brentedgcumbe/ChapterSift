import {
  defaults,
  type Book,
  type Library,
  type Item,
  type Row,
} from "./model";
const titles = [
  ["The Time Machine", "H. G. Wells", "Alex Rivera", "3 hr 14 min", "94 MB"],
  [
    "Pride and Prejudice",
    "Jane Austen",
    "Lee Morgan",
    "11 hr 28 min",
    "327 MB",
  ],
  [
    "The Secret Garden",
    "Frances Hodgson Burnett",
    "Sam Bell",
    "8 hr 40 min",
    "250 MB",
  ],
  ["Moby-Dick", "Herman Melville", "", "", ""],
  ["The Blue Castle", "L. M. Montgomery", "Dana Chen", "7 hr 15 min", "211 MB"],
  [
    "The Wind in the Willows",
    "Kenneth Grahame",
    "Robin Lee",
    "5 hr 20 min",
    "154 MB",
  ],
];
const now = () => Date.now() / 1000;
function matches(index: number): Item[] {
  if (index === 3) return [];
  const [title, author, narrator, duration, size] = titles[index];
  const base = {
    url: "",
    language: "English",
    duration,
    narrator,
    size,
    format: "M4B",
    strong: true,
    reason: "Title and author match",
  };
  const primary = {
    ...base,
    id: index + "a",
    key: index + "a",
    hash: "demo-" + index + "a",
    name: title + " – " + author,
  };
  if (index !== 0) return [primary];
  return [
    primary,
    {
      ...base,
      id: "0b",
      key: "0b",
      hash: "demo-0b",
      name: "The Time Machine (Abridged)",
      format: "MP3",
      narrator: "Taylor West",
      duration: "2 hr 12 min",
      size: "72 MB",
      strong: false,
      reason: "Title only. Verify the author and edition.",
    },
  ];
}
export function sample(): Library {
  return {
    settings: { ...defaults, enabled: true },
    revision: "demo",
    updated: now(),
    history: [],
    books: titles.map(([title, author], i) => ({
      title,
      author,
      id: String(i),
      items: i === 0 ? matches(i) : [],
      searched: i === 0 || i === 3 ? now() : 0,
    })),
  };
}
export function simulate(
  data: Library,
  endpoint: string,
  body: Record<string, unknown>,
): [Library, string] {
  if (endpoint === "refresh")
    return [sample(), "Sample library reset. No service was contacted."];
  if (endpoint === "search") {
    const books = data.books.map((b: Book) =>
      (body.ids as string[]).includes(b.id)
        ? { ...b, items: matches(+b.id), searched: now() }
        : b,
    );
    return [
      { ...data, books },
      "Demo search complete. These are sample results.",
    ];
  }
  if (endpoint === "restore")
    return [
      { ...data, history: data.history.filter((r) => r.id !== body.key) },
      "Sample result restored.",
    ];
  const book = data.books.find((b) => b.id === body.book_id)!;
  const item = book.items.find((i) => i.id === body.item_id)!;
  const skip = endpoint === "dismiss";
  const row: Row = {
    ...item,
    book: book.title,
    author: book.author,
    id: skip ? "skip:" + item.key : "send:" + item.hash,
    status: skip ? "Dismissed" : "Simulated",
    message: skip
      ? "Restore this result in History."
      : "Simulated approval. Nothing was sent to a download client.",
    time: now(),
  };
  return [{ ...data, history: [row, ...data.history] }, row.message];
}
