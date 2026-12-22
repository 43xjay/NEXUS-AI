export type Mode = "paper" | "demo";
export type Config = {
  botChooses: boolean;
  paperTrials: boolean;
  autoPick: boolean;
  markets: string[];
  rules: Record<string, number>;
  strategies: Record<string, number>;
};
export type Quote = {
  symbol: string;
  name: string;
  price: number;
  source: string;
  time: number;
  volume: number;
  change: number;
  bid: number;
  ask: number;
  askSize: number;
  bidSize: number;
  trades: number;
};
export type Token = {
  symbol: string;
  name: string;
  address: string;
  price: number;
  time: number;
  source: string;
  change: number | null;
  cap: number | null;
  fdv: number | null;
  liquidity: number | null;
  volume: number | null;
  age: number | null;
  activity?: { buys: number; sells: number };
  checks: Record<string, boolean | null>;
  classification: string;
  risk: number;
  top?: number;
  liquidityChange?: number;
};
export type Signal = {
  trial?: boolean;
  edge?: {
    adjusted: number | null;
    minutes: number;
    cost: number;
    gross: number | null;
    net: number | null;
    samples: number;
    bars: number;
  };
  decision: string;
  strategy: string;
  reason: string;
  score: number;
  risk: number;
  features: Record<string, number | string>;
  checks: Record<string, boolean>;
  time: number;
  spread: number;
  cost: number;
  imbalance: number;
  depth: number;
};
export type Position = {
  trial?: boolean;
  symbol: string;
  qty: string;
  basis: string;
  price: string;
  mark: string;
  peak: string;
  time: number;
  strategy: string;
};
export type Order = {
  trial?: boolean;
  botChoice?: boolean;
  id: string;
  symbol: string;
  side: string;
  amount: string;
  reserved?: string;
  strategy: string;
  time: number;
  status: string;
  limit: number | null;
  price: string;
  qty: string;
  value: string;
  pnl: string;
  fee: string;
  slip: string;
  filled: number;
  error?: string;
};
export type Account = {
  id: string;
  cash: string;
  realized: string;
  start: string;
  fees: string;
  maxDD: string;
  positions: Record<string, Position>;
  pending: Record<string, Order>;
  created: number;
  losses: number;
};
export type Event = {
  time: number;
  type: string;
  message: string;
  symbol: string;
};
export type Inbox = {
  items: (Event & { seq: number; read: boolean })[];
  unread: number;
  more: boolean;
};
export type Study = {
  id: string;
  name: string;
  symbol: string;
  requested: number;
  time: number;
  status: string;
  price?: string;
  entry?: string;
  net?: string;
  pnl?: string;
  amount: string;
  cost: number;
  minutes: number;
};
export type State = {
  selection: {
    groups: Record<string, string[]>;
    limit: number;
    watching: string[];
    total: number;
    ready: number;
    passed: number;
    candidates: string[];
    ranked: string[];
  };
  studies?: Record<string, Study>;
  studyResults: Study[];
  studyError: string | null;
  markets: Record<string, string>;
  memeCoins: string[];
  desktop: boolean;
  inbox: Inbox;
  live: LiveState;
  mode: Mode;
  time: number;
  fresh: boolean;
  running: boolean;
  healthy: boolean;
  emergency: boolean;
  error: string | null;
  latency: number | null;
  dex: string;
  stream: string;
  auth: boolean;
  otherRunning: boolean;
  watch: string[];
  account: Account;
  metrics: Record<string, string>;
  config: Config;
  strategies: string[];
  versions: { time: number; config: Config }[];
  curve: [number, string, string][];
  spark: Record<string, number[]>;
  focusSymbol: string | null;
  quotes: Record<string, Quote>;
  signals: Record<string, Signal>;
  events: Event[];
  trades: Order[];
  orders: Order[];
  tokens: Token[];
};
export type Report = {
  modelRuns?: Record<string, Record<string, number | null>>;
  curve: number[][];
  trades: Order[];
  stats: Record<string, number | null>;
  periods: Record<string, Record<string, number | null>>;
  comparison: Record<string, Record<string, number | null>>;
};
export type Cmd = (
  action: string,
  params?: Record<string, unknown>,
) => Promise<boolean>;
export type Props = {
  s: State;
  sym: string;
  select: (symbol: string) => void;
  go: (page: string) => void;
  cmd: Cmd;
};
export async function api<T>(url: string, body?: unknown): Promise<T> {
  const res = await fetch(
    "/api/" + url,
    body === undefined
      ? {}
      : {
          method: "POST",
          headers: { "Content-Type": "application/json", "X-Nexus": "1" },
          body: JSON.stringify(body),
        },
  );
  if (res.status === 401) throw Error("Sign in required");
  if (!res.ok) {
    const error = await res.json().catch(() => ({}));
    throw Error(
      typeof error.detail === "string"
        ? error.detail
        : error.detail?.[0]?.msg || "Request failed",
    );
  }
  return res.json();
}
export const money = (v: number | string | null | undefined, small = false) =>
  v == null
    ? "—"
    : Number(v).toLocaleString("en-US", {
        style: "currency",
        currency: "USD",
        maximumFractionDigits:
          small && +v < 0.00000001
            ? 16
            : small && +v < 1
              ? 10
              : small && +v < 10
                ? 5
                : 2,
      });
export const short = (v: number | null | undefined) =>
  v == null
    ? "—"
    : "$" +
      v.toLocaleString("en-US", {
        notation: "compact",
        maximumFractionDigits: 2,
      });
export const pct = (v: number | string | null | undefined) =>
  v == null ? "—" : (+v > 0 ? "+" : "") + Number(v).toFixed(2) + "%";
export const tone = (v: number | string) =>
  +v < 0 ? "red" : +v > 0 ? "green" : "";
export const color = (v: string) =>
  ["SELL", "REJECT", "Risk", "Emergency"].includes(v)
    ? "red"
    : ["BUY", "Trade", "Order", "Discovery"].includes(v)
      ? "green"
      : "blue";
export const clock = (t: number) =>
  new Date(t * 1000).toISOString().slice(11, 19);
export const stamp = (t: number) =>
  new Date(t * 1000).toISOString().slice(0, 19).replace("T", " ");
export const identifier = () =>
  crypto.getRandomValues(new Uint32Array(4)).join("-");
export type LiveLimits = {
  venue: string;
  symbol: string;
  maxOrder: number;
  budget: number;
  loss: number;
  minutes: number;
  maxFee: number;
  slippage: number;
};
export type LiveState = {
  markets: string[];
  running: boolean;
  info: string;
  available: Record<string, boolean>;
  session: Partial<LiveLimits> & {
    cash?: string;
    base?: string;
    spent?: string;
    mark?: string;
    until?: number;
    equity?: string;
    decision?: string;
    reason?: string;
    score?: number;
    time?: number;
    config?: Config;
  };
  recovery: Record<string, boolean>;
  unresolved: LiveOrder[];
  orders: LiveOrder[];
};
export type LiveOrder = {
  qty: string;
  maxFee?: string;
  verifiedAt?: number;
  recovered?: boolean;

  id: string;
  status: string;
  venue: string;
  symbol: string;
  side: string;
  tx?: string;
  time: number;
  price: string;
  executed?: string;
  fee?: string;
  cost?: string;
};
