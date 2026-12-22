import { createRoot } from "react-dom/client";
import { useEffect, useState, useRef } from "react";
import {
  LayoutDashboard,
  Radar,
  Search,
  Layers,
  History,
  ChartPie,
  SlidersHorizontal,
  FlaskConical,
  ShieldCheck,
  Activity,
  Wallet,
  Settings,
  Bell,
  HeartPulse,
  Play,
  Pause,
  OctagonX,
  Maximize,
  Minimize,
  ChevronDown,
  Signal,
  Menu,
  X,
  Boxes,
  Lock,
  BrainCircuit,
} from "lucide-react";
import { api, identifier, type State, type Mode, type Cmd } from "./api";
import { KrakenAccount } from "./kraken";
import { Live } from "./live";
import { Board } from "./dashboard";
import { Pages } from "./pages";
import "@fontsource-variable/inter/index.css";
import "@fontsource/jetbrains-mono/latin-400.css";
import "./style.css";
const nav = {
  Dashboard: LayoutDashboard,
  "Market scanner": Radar,
  "Token explorer": Search,
  Positions: Layers,
  "Trade history": History,
  Portfolio: ChartPie,
  Strategies: SlidersHorizontal,
  Backtesting: FlaskConical,
  "Model lab": BrainCircuit,
  "Risk management": ShieldCheck,
  "Activity log": Activity,
  Connections: Wallet,
  "System health": HeartPulse,
  Notifications: Bell,
  Settings: Settings,
};
function Logo() {
  return (
    <div className="logo">
      <svg viewBox="0 0 40 36" width="36">
        <path
          d="M1 31L10 5h8l10 16 5-16h7l-9 26h-7L13 15 8 31Z"
          fill="#29f0ad"
        />
        <path d="M12 31l3-10 6 10zM20 5h9l-3 10z" fill="#18a887" />
      </svg>
      NEXUS <span>AI</span>
    </div>
  );
}
function App({ desktop }: { desktop: boolean }) {
  const [mode, switchMode] = useState<Mode>("paper"),
    [s, update] = useState<State>(),
    [page, go] = useState(desktop ? "Live trading" : "Dashboard"),
    [sym, select] = useState("SOL"),
    [error, fail] = useState(""),
    [offline, lost] = useState(false),
    [drawer, show] = useState(false),
    [auth, login] = useState(false),
    [fs, full] = useState(false);
  const refresh = useRef(() => {});
  useEffect(() => {
    let alive = true,
      ws: WebSocket | undefined,
      timer: number,
      request = 0;
    async function fetchState() {
      const seq = ++request;
      try {
        const data = await api<State>(mode + "/state");
        if (alive && seq === request) {
          update(data);
          lost(false);
        }
      } catch (e) {
        if (alive) {
          lost(true);
          if ((e as Error).message === "Sign in required") login(true);
        }
      }
    }
    refresh.current = fetchState;
    function connect() {
      ws = new WebSocket(
        (location.protocol === "https:" ? "wss://" : "ws://") +
          location.host +
          "/ws",
      );
      ws.onmessage = fetchState;
      ws.onclose = () => {
        if (alive) timer = window.setTimeout(connect, 5000);
      };
    }
    if (!auth) {
      fetchState();
      connect();
    }
    const poll = setInterval(() => !auth && fetchState(), 6000);
    document.onfullscreenchange = () => full(!!document.fullscreenElement);
    return () => {
      alive = false;
      ws?.close();
      clearInterval(poll);
      clearTimeout(timer);
    };
  }, [mode, auth]);
  useEffect(() => {
    const t = setTimeout(() => fail(""), 5500);
    return () => clearTimeout(t);
  }, [error]);
  const cmd: Cmd = async (action, params = {}) => {
    try {
      await api(action === "stop" ? "emergency" : mode + "/command", {
        action,
        key: identifier(),
        ...params,
      });
      refresh.current();
      return true;
    } catch (e) {
      fail((e as Error).message);
      return false;
    }
  };
  function move(name: string) {
    if (name === "Connections") switchMode("paper");
    go(name === "Connections" ? "Live trading" : name);
    show(false);
    window.scrollTo(0, 0);
  }
  const alert = error && (
    <button role="alert" onClick={() => fail("")} className="toast">
      {error}
      <X />
    </button>
  );
  if (auth && (desktop || s?.desktop))
    return (
      <div className="login">
        <Logo />
        <p>
          Local session ended. Close the NEXUS console and relaunch NEXUS.cmd.
        </p>
      </div>
    );
  if (auth)
    return (
      <div className="access">
        <form
          className="login panel"
          method="post"
          onSubmit={async (e) => {
            e.preventDefault();
            try {
              await api("login", {
                password: new FormData(e.currentTarget).get("password"),
              });
              fail("");
              login(false);
            } catch {
              fail("Sign in failed");
            }
          }}
        >
          <Logo />
          <div className="access-title">
            <h1>Trading terminal</h1>
            <p>
              Sign in with your NEXUS operator password. Keep exchange keys out
              of this form.
            </p>
          </div>
          <label htmlFor="operator-password">Operator password</label>
          <input
            id="operator-password"
            type="password"
            name="password"
            autoComplete="current-password"
            maxLength={256}
            required
            placeholder="Enter password"
          />
          <button className="primary" type="submit">
            <Lock size={15} />
            Sign in
          </button>
          {alert}
        </form>
      </div>
    );
  if (!s || s.mode !== mode)
    return (
      <div className="login">
        <Logo />
        {offline ? "Connection failed · retrying" : "Connecting to terminal…"}
      </div>
    );
  const p = { s, sym, select, go: move, cmd };
  const livePage = page === "Live trading";
  const accountLabel = s.desktop ? "Kraken · read only" : "Live trading";
  function venuePage() {
    switchMode("paper");
    move("Live trading");
  }
  return (
    <>
      <header>
        <button
          className="hamburger icon"
          title="Navigation"
          onClick={() => show(!drawer)}
        >
          <Menu />
        </button>
        <Logo />
        <div className="system">
          <span className={s.fresh && !offline ? "green" : "red"}>
            <i />
            {offline
              ? "Disconnected"
              : s.fresh
                ? "System online"
                : "Awaiting feed"}
          </span>
          <button onClick={() => move("System health")}>
            <Signal size={15} className="green" />
            {mode === "demo" ? "Sample feed" : "Kraken"}{" "}
            {mode === "paper" && s.latency != null && (
              <small>{s.latency} ms</small>
            )}
          </button>
        </div>
        <div className="controls end">
          <label className={"mode " + (livePage && !s.desktop ? "live" : "")}>
            <Boxes />
            {livePage
              ? accountLabel
              : mode === "paper"
                ? "Paper trading"
                : "Demo · sample"}
            <ChevronDown />
            <select
              aria-label="Trading mode"
              value={livePage ? "live" : mode}
              onChange={(e) => {
                if (s.running || Object.keys(s.account.pending).length) {
                  fail("Pause and cancel orders before switching");
                  return;
                }
                if (e.target.value === "live") {
                  venuePage();
                  return;
                }
                switchMode(e.target.value as Mode);
                move("Dashboard");
              }}
            >
              <option value="paper">Paper trading</option>
              <option value="demo">Demo · sample data</option>
              <option value="live">{accountLabel}</option>
            </select>
          </label>
          {!livePage && (
            <button
              className="primary"
              disabled={
                s.live.running ||
                offline ||
                (!s.running && !s.fresh && !s.emergency)
              }
              onClick={() =>
                s.emergency
                  ? confirm("Unlock and remain paused?") && cmd("unlock")
                  : cmd(s.running ? "pause" : "start")
              }
            >
              {s.emergency ? (
                <Lock />
              ) : s.running ? (
                <Pause fill="currentColor" />
              ) : (
                <Play fill="currentColor" />
              )}
              {s.emergency ? "Unlock" : s.running ? "Pause" : "Start bot"}
            </button>
          )}
          <button
            className="danger"
            title="Emergency stop"
            aria-label="Emergency stop"
            onClick={() => cmd("stop")}
          >
            <OctagonX /> <span>Emergency stop</span>
          </button>
        </div>
        <div className="tools">
          <button
            title="Full screen"
            className="icon"
            onClick={() =>
              document.fullscreenElement
                ? document.exitFullscreen()
                : document.documentElement
                    .requestFullscreen()
                    .catch(() => fail("Fullscreen unavailable"))
            }
          >
            {fs ? <Minimize /> : <Maximize />}
          </button>
          <button
            title="Notifications"
            className="icon notifyBell"
            onClick={() => move("Notifications")}
          >
            <Bell />
            {!!s.inbox?.unread && (
              <span
                className="unreadCount"
                aria-label={s.inbox.unread + " unread"}
              >
                {Math.min(99, s.inbox.unread)}
                {s.inbox.unread > 99 ? "+" : ""}
              </span>
            )}
          </button>
          <button
            title="Settings"
            className="icon"
            onClick={() => move("Settings")}
          >
            <Settings />
          </button>
        </div>
      </header>
      <nav className={drawer ? "open" : ""}>
        {Object.entries(nav).map(([name, Icon], i) => (
          <button
            key={name}
            className={
              (page === name ? "current " : "") +
              ([6, 11].includes(i) ? "split " : "") +
              (i >= 13 ? "mobileOnly" : "")
            }
            title={name}
            onClick={() => move(name)}
            aria-label={name}
          >
            <Icon />
            <span>{name}</span>
          </button>
        ))}
      </nav>
      <main>
        {alert}
        {!!s.live.unresolved?.length && !livePage && !s.live.running && (
          <button className="banner" onClick={venuePage}>
            Live order awaiting verification · Review exchange records
          </button>
        )}
        {s.live.running && !livePage && (
          <button className="banner" onClick={venuePage}>
            LIVE SESSION ACTIVE · {s.live.session.venue} ·{" "}
            {s.live.session.symbol}/USD · Manage real orders
          </button>
        )}
        {(s.emergency || offline || s.error || s.otherRunning) && (
          <div className="banner">
            {offline
              ? "Connection lost · trading status unknown"
              : s.emergency
                ? "Emergency stop active · positions retained"
                : s.error || "Other simulation is running"}
          </div>
        )}
        {livePage ? (
          s.desktop ? (
            <KrakenAccount {...p} />
          ) : (
            <Live {...p} />
          )
        ) : page === "Dashboard" ? (
          <Board {...p} />
        ) : (
          <Pages key={page + mode} page={page} {...p} />
        )}
      </main>
    </>
  );
}
async function launch() {
  const root = createRoot(document.getElementById("root")!);
  const loopback = location.hostname === "127.0.0.1";
  if (loopback && /^#desktop=[A-Za-z0-9_-]{43}$/.test(location.hash)) {
    const password = location.hash.slice("#desktop=".length);
    history.replaceState(null, "", "/#account");
    try {
      await api("login", { password });
    } catch {
      root.render(
        <p role="alert">
          Launch expired. Close the NEXUS console and relaunch NEXUS.cmd.
        </p>,
      );
      return;
    }
  }
  root.render(<App desktop={loopback && location.hash === "#account"} />);
}
void launch();
