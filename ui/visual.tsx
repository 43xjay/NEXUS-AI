import SOL from "@web3icons/react/icons/tokens/TokenSOL";
import BTC from "@web3icons/react/icons/tokens/TokenBTC";
import ETH from "@web3icons/react/icons/tokens/TokenETH";
import XRP from "@web3icons/react/icons/tokens/TokenXRP";
import DOGE from "@web3icons/react/icons/tokens/TokenDOGE";
import ADA from "@web3icons/react/icons/tokens/TokenADA";
import AVAX from "@web3icons/react/icons/tokens/TokenAVAX";
import LINK from "@web3icons/react/icons/tokens/TokenLINK";
import DOT from "@web3icons/react/icons/tokens/TokenDOT";
import LTC from "@web3icons/react/icons/tokens/TokenLTC";
import UNI from "@web3icons/react/icons/tokens/TokenUNI";
import SUI from "@web3icons/react/icons/tokens/TokenSUI";
import PEPE from "@web3icons/react/icons/tokens/TokenPEPE";
import SHIB from "@web3icons/react/icons/tokens/TokenSHIB";
const icons: Record<string, typeof SOL> = {
  SOL,
  BTC,
  ETH,
  XRP,
  DOGE,
  ADA,
  AVAX,
  LINK,
  DOT,
  LTC,
  UNI,
  SUI,
  PEPE,
  SHIB,
};
import { useEffect, useRef, useState, useId } from "react";
import { type Props, api, type Mode, tone, pct, color } from "./api";
import {
  createChart,
  CandlestickSeries,
  HistogramSeries,
  LineSeries,
  createSeriesMarkers,
  type UTCTimestamp,
  ColorType,
} from "lightweight-charts";
import { Orbit, Maximize2, Minimize2, AudioLines } from "lucide-react";
const thumbnails = import.meta.glob<string>("./coins/*.{png,jpg,webp}", {
  eager: true,
  import: "default",
  query: "?url",
});
export function Coin({ sym, size = 26 }: { sym: string; size?: number }) {
  const image =
    thumbnails["./coins/" + sym + ".png"] ??
    thumbnails["./coins/" + sym + ".jpg"] ??
    thumbnails["./coins/" + sym + ".webp"];
  if (image)
    return (
      <img src={image} width={size} height={size} className="coin" alt="" />
    );
  const C = icons[sym];
  return C ? (
    <span className={"coin " + sym} style={{ width: size, height: size }}>
      <C
        variant={["XRP", "SOL"].includes(sym) ? "branded" : "background"}
        size={size}
      />
    </span>
  ) : (
    <span
      className={"coin coinLetter " + sym}
      style={{ width: size, height: size, fontSize: Math.round(size * 0.5) }}
    >
      {sym[0]}
    </span>
  );
}
export function Spark({
  values,
  down = false,
  area = false,
}: {
  values: number[];
  down?: boolean;
  area?: boolean;
}) {
  let low = Math.min(...values),
    hi = Math.max(...values);
  const id = useId();
  if (!values.length) return <span className="muted">—</span>;
  const points = (values.length === 1 ? [...values, ...values] : values)
    .map((v, i) =>
      [
        (i * 100) / Math.max(1, values.length - 1),
        hi === low ? 22 : 37 - (33 * (v - low)) / (hi - low),
      ].join(","),
    )
    .join(" ");
  return (
    <svg
      className="spark"
      viewBox="0 0 100 42"
      preserveAspectRatio="none"
      role="img"
      aria-label="Price history"
      style={{ color: down ? "var(--red)" : "var(--green)" }}
    >
      <defs>
        <linearGradient id={id} x2="0" y2="1">
          <stop stopColor="currentColor" stopOpacity=".32" />
          <stop offset="1" stopColor="currentColor" stopOpacity="0" />
        </linearGradient>
      </defs>
      <polygon
        points={"0,42 " + points + " 100,42"}
        fill={"url(#" + id + ")"}
      />
      <polyline
        fill="none"
        stroke="currentColor"
        strokeWidth={area ? 2 : 1.45}
        strokeLinejoin="round"
        vectorEffect="non-scaling-stroke"
        points={points}
      />
    </svg>
  );
}
const nodes: [string, number, number, string, string][] = [
  ["BTC", 23, 18, "M300 180 C186 174 258 48 138 65", "#ffa62f"],
  ["ETH", 73, 14, "M300 180 C410 150 319 30 438 50", "#8f99ff"],
  ["SOL", 88, 42, "M300 180 C432 90 435 207 528 151", "#4ef3d2"],
  ["DOGE", 12, 51, "M300 180 C205 111 148 226 72 184", "#f3cb52"],
  ["LINK", 29, 80, "M300 180 C172 225 272 310 174 288", "#468aff"],
  ["AVAX", 79, 76, "M300 180 C433 189 383 295 474 274", "#ff5862"],
  ["XRP", 49, 9, "M300 180 C251 92 324 89 294 32", "#c6d7eb"],
  ["ADA", 54, 84, "M300 180 C372 226 292 249 324 302", "#699eff"],
];
const stars = Array.from({ length: 290 }, (_, i) => (
  <circle
    key={i}
    cx={300 + 299 * Math.sin(i * 1.57 + i * i)}
    cy={180 + 179 * Math.sin(i * 21.35)}
    r={i % 11 === 0 ? 1.3 : 0.68}
    fill={i % 3 ? "#71b1ff" : "#52ffd5"}
    opacity={0.15 + (i % 7) * 0.08}
  />
));
export function Core({
  s,
  select,
  sym,
  liveFocus = false,
}: Props & { liveFocus?: boolean }) {
  const [big, expand] = useState(false);
  const focus = s.focusSymbol ?? sym;
  const priority = liveFocus
    ? [focus]
    : Array.from(
        new Set([
          sym,
          ...Object.keys(s.account.positions),
          ...Object.values(s.account.pending).map((o) => o.symbol),
          focus,
        ]),
      );
  const visible = priority.slice(0, nodes.length);
  const extras = visible.filter(
    (symbol) => !nodes.some(([name]) => name === symbol),
  );
  const network = nodes.map((node, i): typeof node => {
    const swap = liveFocus
      ? node[0] === "SOL"
      : !visible.includes(node[0]) &&
        nodes.slice(i).filter(([n]) => !visible.includes(n)).length <=
          extras.length;
    const name = swap ? extras.shift() : undefined;
    return name ? [name, node[1], node[2], node[3], node[4]] : node;
  });
  const current = s.live.session;
  const decision = (name: string) =>
    liveFocus
      ? name === focus
        ? current.decision
        : undefined
      : s.signals[name]?.decision;
  const pending = liveFocus && s.live.unresolved?.[0];
  const event = s.events[0],
    halted = s.emergency || !s.healthy;
  const active = halted
    ? "Emergency stop"
    : !s.fresh
      ? "Awaiting feed"
      : liveFocus
        ? pending
          ? (pending.status === "Dispatching" ? "Sending " : "Confirming ") +
            pending.side +
            " · " +
            focus +
            "/USD"
          : (current.decision ?? "Analyzing") +
            " · " +
            focus +
            "/USD · " +
            (current.reason ?? "Awaiting account checks")
        : !s.running
          ? "Trading paused"
          : event?.type === "Trade"
            ? event.message
            : event?.type === "Order"
              ? "Order approved"
              : s.focusSymbol
                ? "Analyzing " + focus + "/USD"
                : "Scanning markets";
  return (
    <section
      className={
        "core panel " + (big ? "expanded " : "") + (halted ? "halted" : "")
      }
    >
      <div className="heading">
        <Orbit className="blue" />
        Nexus Core
        <span
          className={
            "pill " +
            (halted
              ? "red"
              : s.fresh && (liveFocus || s.running)
                ? "green"
                : "muted")
          }
        >
          <i />
          {halted
            ? "Stopped"
            : !s.fresh
              ? "Idle"
              : liveFocus
                ? "Live"
                : s.running
                  ? "Scanning"
                  : "Paused"}
        </span>
        <button
          title={big ? "Collapse network" : "Expand network"}
          className="end icon"
          onClick={() => expand(!big)}
        >
          {big ? <Minimize2 /> : <Maximize2 />}
        </button>
      </div>
      <div className="field">
        <svg
          className="sky"
          viewBox="0 0 600 360"
          preserveAspectRatio="none"
          aria-hidden="true"
        >
          <defs>
            <filter id="glow" x="-60%" y="-60%" width="220%" height="220%">
              <feGaussianBlur stdDeviation="4" />
            </filter>
            <radialGradient id="fade">
              <stop stopColor="#1fb3ff" stopOpacity=".35" />
              <stop offset="1" stopColor="#1661ff" stopOpacity="0" />
            </radialGradient>
          </defs>
          <ellipse cx="300" cy="180" rx="240" ry="174" fill="url(#fade)" />
          {stars}
          {network.map(([name, , , path, c], i) => {
            const signal = decision(name);
            const stroke = halted
              ? "#fd505d"
              : signal === "BUY"
                ? "#38ffac"
                : focus === name && (signal === "REJECT" || signal === "SELL")
                  ? "#ff587a"
                  : i % 3 === 0
                    ? "#38dfff"
                    : "#5397ff";
            return (
              <g key={name} opacity={s.quotes[name] ? 1 : 0.26}>
                <path
                  d={path}
                  stroke={stroke}
                  opacity=".5"
                  strokeWidth="7"
                  filter="url(#glow)"
                  fill="none"
                />
                {[-1, 0, 1].map((j) => (
                  <path
                    key={j}
                    d={path}
                    transform={"translate(0 " + j * 4 + ")"}
                    fill="none"
                    stroke={stroke}
                    strokeWidth={j ? 0.8 : 1.9}
                    strokeOpacity={j ? 0.45 : 0.9}
                    strokeDasharray={j === 1 ? "1 4" : undefined}
                  />
                ))}
                {s.fresh &&
                  !halted &&
                  [0, 1, 2].map((n) => (
                    <circle
                      key={n}
                      r={n ? 1.45 : 2.8}
                      fill={n ? c : "white"}
                      style={{ filter: "drop-shadow(0 0 4px " + stroke + ")" }}
                    >
                      <animateMotion
                        dur={2.4 + i * 0.18 + "s"}
                        begin={-n * 1.02 - i + "s"}
                        path={path}
                        keyPoints="1;0"
                        keyTimes="0;1"
                        calcMode="linear"
                        repeatCount="indefinite"
                      />
                    </circle>
                  ))}
              </g>
            );
          })}
        </svg>
        <div className="orbit">
          <div />
          <div />
          <div />
        </div>
        <div className={"orb " + color(decision(focus) ?? "")}>
          <div className="eyes">
            <b />
            <b />
          </div>
        </div>
        {network.map(([name, x, y, , c], i) => (
          <button
            key={name}
            title={"Inspect " + name}
            aria-label={"Inspect " + name}
            disabled={!s.quotes[name]}
            onClick={() => select(name)}
            className={
              "node " +
              (name === sym ? "chosen " : "") +
              ((
                liveFocus
                  ? name === focus && +(current.base ?? 0) > 0
                  : s.account.positions[name]
              )
                ? "held"
                : "")
            }
            style={{
              left: x + "%",
              top: y + "%",
              animationDelay: -i * 0.73 + "s",
              color: c,
            }}
          >
            <Coin sym={name} size={i < 3 ? 38 : 31} />
            {s.quotes[name] && (
              <small className={tone(s.quotes[name].change)}>
                {pct(s.quotes[name].change)}
              </small>
            )}
          </button>
        ))}
      </div>
      <div className="thought">
        <AudioLines size={17} />
        {active}
      </div>
    </section>
  );
}
export function Gauge({ value }: { value: number }) {
  return (
    <div className="gauge">
      <svg viewBox="0 0 80 80">
        <circle
          cx="40"
          cy="40"
          r="34"
          fill="none"
          stroke="#222b39"
          strokeWidth="6"
        />
        <circle
          cx="40"
          cy="40"
          r="34"
          fill="none"
          stroke={value > 70 ? "var(--green)" : "#609eff"}
          strokeWidth="6"
          strokeLinecap="round"
          strokeDasharray="213.63"
          strokeDashoffset={213.63 * (1 - value / 100)}
          transform="rotate(-90 40 40)"
        />
      </svg>
      <strong>{value}</strong>
      <small>/100</small>
    </div>
  );
}
type Bar = [number, number, number, number, number, number];
export function Chart({ s, sym }: Props) {
  const div = useRef<HTMLDivElement>(null),
    [interval, set] = useState(1),
    [status, msg] = useState("");
  const p = s.account.positions[sym],
    r = s.config.rules;
  const fills = s.trades.filter((t) => t.symbol === sym);
  useEffect(() => {
    if (!div.current) return;
    const chart = createChart(div.current, {
      autoSize: true,
      layout: {
        background: { type: ColorType.Solid, color: "transparent" },
        textColor: "#8794a9",
        fontSize: 10,
        fontFamily: "Inter Variable",
      },
      grid: {
        vertLines: { color: "#1a202a" },
        horzLines: { color: "#1a202a" },
      },
      timeScale: { timeVisible: true, borderVisible: false, barSpacing: 6 },
      rightPriceScale: {
        borderVisible: false,
        scaleMargins: { top: 0.09, bottom: 0.24 },
      },
    });
    const up = "#22db99",
      down = "#fa546c";
    const series = chart.addSeries(CandlestickSeries, {
      upColor: up,
      downColor: down,
      wickUpColor: up,
      wickDownColor: down,
      borderVisible: false,
    });
    const volume = chart.addSeries(HistogramSeries, {
      priceScaleId: "volume",
      priceFormat: { type: "volume" },
      lastValueVisible: false,
      priceLineVisible: false,
    });
    volume
      .priceScale()
      .applyOptions({ scaleMargins: { top: 0.83, bottom: 0 } });
    const ma = chart.addSeries(LineSeries, {
      lineWidth: 1,
      color: "#9384fe",
      lastValueVisible: false,
      priceLineVisible: false,
    });
    const markers = createSeriesMarkers(series, []);
    if (p)
      for (const [price, title, c] of [
        [+p.price * (1 - r.stop / 100), "SL", down],
        [+p.price * (1 + r.target / 100), "TP", up],
      ] as const)
        series.createPriceLine({ price, color: c, title, lineWidth: 1 });
    let active = true,
      first = true;
    async function load() {
      try {
        const { bars } = await api<{ bars: Bar[] }>(s.mode + "/bars/" + sym);
        if (!active) return;
        msg(bars.length ? "" : "Waiting for candles…");
        if (!bars.length) return;
        const grouped = new Map<number, Bar>();
        for (const [t, o, h, l, c, v] of bars) {
          const k = t - (t % (interval * 60)),
            b = grouped.get(k);
          grouped.set(k, [
            k,
            b?.[1] ?? o,
            Math.max(h, b?.[2] ?? 0),
            Math.min(l, b?.[3] ?? l),
            c,
            (b?.[5] ?? 0) + v,
          ]);
        }
        const data = Array.from(grouped.values()).map(
          ([t, open, high, low, close, v]) => ({
            time: t as UTCTimestamp,
            open,
            high,
            low,
            close,
            v,
          }),
        );
        const precision =
          data.at(-1)!.close < 0.001
            ? 9
            : data.at(-1)!.close < 0.1
              ? 7
              : data.at(-1)!.close < 1
                ? 6
                : data.at(-1)!.close < 20
                  ? 4
                  : 2;
        series.applyOptions({
          priceFormat: { type: "price", precision, minMove: 10 ** -precision },
        });
        series.setData(data);
        volume.setData(
          data.map((b) => ({
            time: b.time,
            value: b.v,
            color: (b.open > b.close ? down : up) + "66",
          })),
        );
        ma.setData(
          data.slice(9).map((b, i) => ({
            time: b.time,
            value: data.slice(i, i + 10).reduce((x, y) => x + y.close, 0) / 10,
          })),
        );
        markers.setMarkers(
          fills
            .slice()
            .reverse()
            .filter((t) => t.filled >= data[0].time)
            .map((t) => ({
              time: t.filled as UTCTimestamp,
              position: t.side === "BUY" ? "belowBar" : "aboveBar",
              shape: t.side === "BUY" ? "arrowUp" : "arrowDown",
              color: t.side === "BUY" ? up : down,
              text: t.side,
            })),
        );
        if (first) {
          chart.timeScale().setVisibleLogicalRange({
            from: Math.max(
              0,
              data.length - Math.max(42, (div.current!.clientWidth - 55) / 7),
            ),
            to: data.length + 2,
          });
          first = false;
        }
      } catch {
        if (active) msg("Chart unavailable");
      }
    }
    load();
    const timer = setInterval(load, 4000);
    return () => {
      active = false;
      clearInterval(timer);
      chart.remove();
    };
  }, [sym, interval, s.mode, p?.time, r.stop, r.target, fills.length]);
  return (
    <>
      <div className="periods">
        {[1, 5, 15, 60].map((n) => (
          <button
            key={n}
            onClick={() => set(n)}
            className={n === interval ? "on" : ""}
          >
            {n === 60 ? "1h" : n + "m"}
          </button>
        ))}
      </div>
      <div className="chart">
        {/* React owns the status overlay. Lightweight Charts owns the entire plot subtree. */}
        <div ref={div} className="chartPlot" />
        {status && <small>{status}</small>}
      </div>
    </>
  );
}
