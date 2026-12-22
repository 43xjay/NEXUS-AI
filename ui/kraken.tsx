import { useEffect, useRef, useState } from "react";
import {
  ShieldCheck,
  KeyRound,
  LockKeyhole,
  Unplug,
  RefreshCw,
  ArrowRight,
  EyeOff,
  Wallet,
  FlaskConical,
} from "lucide-react";
import { stamp, type Props } from "./api";

type Credentials = { key: string; signer: CryptoKey };
type Snapshot = { time: number; balances: { asset: string; amount: string }[] };

async function importKey(key: string, secret: string): Promise<Credentials> {
  if (!/^[a-zA-Z0-9+/]{40,80}={0,2}$/.test(key))
    throw Error(
      "Check the public API key. Use the shorter value in the first field.",
    );
  if (!/^[a-zA-Z0-9+/]{86}==$/.test(secret))
    throw Error(
      "Check the API secret. Copy the full base64 value from Kraken.",
    );
  const bytes = Uint8Array.from(atob(secret), (c) => c.charCodeAt(0));
  try {
    return {
      key,
      signer: await crypto.subtle.importKey(
        "raw",
        bytes,
        { name: "HMAC", hash: "SHA-512" },
        false,
        ["sign"],
      ),
    };
  } finally {
    bytes.fill(0);
  }
}

async function sign(
  signer: CryptoKey,
  action: "GetApiKeyInfo" | "Balance",
  nonce: number,
) {
  const encoder = new TextEncoder();
  const data = encoder.encode(String(nonce) + "nonce=" + nonce);
  const hash = await crypto.subtle.digest("SHA-256", data);
  const path = encoder.encode("/0/private/" + action);
  const message = new Uint8Array(path.length + hash.byteLength);
  message.set(path);
  message.set(new Uint8Array(hash), path.length);
  const mac = await crypto.subtle.sign("HMAC", signer, message);
  return btoa(String.fromCharCode(...new Uint8Array(mac)));
}

export function KrakenAccount({ s, go }: Props) {
  const [result, set] = useState<Snapshot>(),
    [error, show] = useState(""),
    [busy, wait] = useState(false);
  const credentials = useRef<Credentials | undefined>(undefined),
    pending = useRef<AbortController | undefined>(undefined);
  const timer = useRef<number | undefined>(undefined);
  const key = useRef<HTMLInputElement>(null),
    secret = useRef<HTMLInputElement>(null);
  const clear = () => {
    pending.current?.abort();
    credentials.current = undefined;
    window.clearTimeout(timer.current);
    if (key.current) key.current.value = "";
    if (secret.current) secret.current.value = "";
    show("");
    set(undefined);
    wait(false);
  };
  useEffect(() => {
    window.addEventListener("pagehide", clear);
    return () => {
      window.removeEventListener("pagehide", clear);
      clear();
    };
  }, []);
  if (
    !s.desktop ||
    location.hostname !== "127.0.0.1" ||
    !window.isSecureContext ||
    !crypto.subtle
  )
    return (
      <p role="alert">
        Start NEXUS on your own PC using a current version of Edge or Chrome.
      </p>
    );
  async function connect() {
    if (busy) return;
    show("");
    wait(true);
    const controller = new AbortController();
    pending.current = controller;
    try {
      if (!credentials.current) {
        const promise = importKey(
          key.current!.value.trim(),
          secret.current!.value.trim(),
        );
        key.current!.value = secret.current!.value = "";
        const auth = await promise;
        if (controller.signal.aborted) return;
        credentials.current = auth;
        timer.current = window.setTimeout(() => {
          clear();
          show("Session ended after 15 minutes. Connect again to refresh.");
        }, 900000);
      }
      const { key: publicKey, signer } = credentials.current;
      const nonce = Date.now();
      const body = {
        key: publicKey,
        nonce: String(nonce),
        info: await sign(signer, "GetApiKeyInfo", nonce),
        balance: await sign(signer, "Balance", nonce + 1),
      };
      const res = await fetch("/api/desktop/kraken", {
        method: "POST",
        redirect: "error",
        cache: "no-store",
        signal: controller.signal,
        headers: { "X-Nexus": "1", "Content-Type": "application/json" },
        body: JSON.stringify(body),
      });
      if (!res.ok) {
        const data = await res.json().catch(() => ({}));
        throw Error(
          typeof data.detail === "string"
            ? data.detail
            : "Unable to verify Kraken access.",
        );
      }
      const funds = await res.json();
      if (!controller.signal.aborted) set(funds);
    } catch (e) {
      if (controller.signal.aborted) return;
      if (!result) {
        credentials.current = undefined;
        window.clearTimeout(timer.current);
      }
      show(
        e instanceof Error && e.name === "Error"
          ? e.message
          : "Connection failed. Check your network and key format.",
      );
    } finally {
      if (!controller.signal.aborted) wait(false);
    }
  }
  return (
    <section className="kraken">
      <div className="flex wrap accountTitle">
        <div>
          <small className="blue">CONNECTIONS &nbsp; / &nbsp; WINDOWS</small>
          <h1>Kraken account</h1>
        </div>
        <button className="secondary end" onClick={() => go("Dashboard")}>
          Paper dashboard <ArrowRight size={16} />
        </button>
      </div>
      <div className="accountGrid">
        <div className="panel linkBox">
          <div className="flex">
            <span className="exchangeLogo">
              <Wallet size={24} />
            </span>
            <div>
              <h2>Kraken spot</h2>
              <small>
                {result
                  ? "Last checked " + stamp(result.time) + " UTC"
                  : "Private connection on this PC"}
              </small>
            </div>
            <span className="badge green end">
              <ShieldCheck size={14} />
              Read only
            </span>
          </div>
          {result ? (
            <div>
              <div className="flex wrap linkHeading">
                <h2>Account balances</h2>
                <button
                  className="secondary end"
                  disabled={busy}
                  onClick={connect}
                >
                  <RefreshCw size={14} />
                  {busy ? "Checking…" : "Refresh"}
                </button>
              </div>
              {result.balances.length ? (
                <div className="scroll">
                  <table>
                    <thead>
                      <tr>
                        <th>Asset code</th>
                        <th>Units held</th>
                      </tr>
                    </thead>
                    <tbody>
                      {result.balances.map((row) => (
                        <tr key={row.asset}>
                          <td>{row.asset}</td>
                          <td>{row.amount}</td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              ) : (
                <p>Kraken returned no nonzero balances for this account.</p>
              )}
              <p>
                Kraken asset codes and balances may include funds reserved for
                orders. Paper trades use a separate virtual balance.
              </p>
              <button className="secondary" onClick={clear}>
                <Unplug size={16} />
                Disconnect
              </button>
            </div>
          ) : (
            <>
              <h2 className="linkHeading">Connect a read-only API key</h2>
              <p>
                Use a new key created for NEXUS. Never enter your Kraken
                password, recovery phrase or a key shared in chat.
              </p>
              <label>
                <span>
                  <KeyRound size={14} />
                  API key
                </span>
                <input
                  ref={key}
                  autoComplete="off"
                  type="password"
                  spellCheck={false}
                  disabled={busy}
                  maxLength={120}
                  placeholder="Kraken API key"
                />
              </label>
              <label>
                <span>
                  <LockKeyhole size={14} />
                  API secret
                </span>
                <input
                  ref={secret}
                  autoComplete="new-password"
                  type="password"
                  spellCheck={false}
                  disabled={busy}
                  maxLength={128}
                  placeholder="Kraken API secret"
                  onKeyDown={(e) => {
                    if (e.key === "Enter") void connect();
                  }}
                />
              </label>
              <button
                className="primary linkAction"
                onClick={connect}
                disabled={busy}
              >
                <ShieldCheck size={17} />
                {busy ? "Checking permissions…" : "Connect Kraken"}
              </button>
              <button className="secondary linkAction" onClick={clear}>
                {busy ? "Cancel" : "Clear fields"}
              </button>
            </>
          )}
          {error && (
            <p className="amber" role="alert">
              {error}
              {result ? " Showing the previous snapshot." : ""}
            </p>
          )}
          <div className="privacyNote">
            <EyeOff size={17} />
            <small>
              Signing stays in this tab. The local app forwards the public key
              and two signed read requests to Kraken. Leaving this page or
              waiting 15 minutes disconnects the key.
            </small>
          </div>
        </div>
        <div className="accountHelp">
          <section className="panel linkBox">
            <h2>Set up Kraken Pro</h2>
            <ol>
              <li>
                Open Kraken Pro and go to <b>Settings → API</b>. Create a
                dedicated API key.
              </li>
              <li>
                Enable <b>Query Funds</b> only. Keep trading and withdrawals
                disabled.
              </li>
              <li>
                Copy both values into the fields on this PC. Decline browser
                prompts to save them.
              </li>
            </ol>
            <p className="muted">
              This edition cannot send real orders or withdraw money.
            </p>
          </section>
          <section className="panel linkBox">
            <h2 className="flex">
              <FlaskConical className="blue" size={17} />
              Strategy research
            </h2>
            <p>
              Compare the trained model with the original strategies or explore
              paper trading without connecting an account.
            </p>
            <button className="secondary" onClick={() => go("Model lab")}>
              View model results <ArrowRight size={16} />
            </button>
          </section>
        </div>
      </div>
    </section>
  );
}
