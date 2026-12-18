/**
 * One WebSocket to FastAPI's /ws, kept open for as long as someone is signed in.
 *
 * It only delivers hints ("task X changed") and says whether it is live. What to do with a hint
 * is refresh.ts; how often to poll without one is status.ts. No React in here, so it is easy to
 * test. The protocol and close codes are described in docs/api.md ("Live updates").
 */

export type Topic = "task" | "comment" | "event" | "team" | "notification" | "job";

export type Change = {
  topic: Topic;
  team_id?: string;
  event_id?: string;
  task_id?: string;
  job_id?: string;
};

type ServerMessage =
  | { type: "ready" }
  | { type: "ping" }
  | { type: "bye"; code: number }
  | ({ type: "change" } & Change);

export type LiveOptions = {
  url: string;
  /** The access token. `fresh`: the last one was refused, get a new one. null = signed out. */
  getToken: (fresh: boolean) => Promise<string | null>;
  onChange: (change: Change) => void;
  /** Called with true each time the server says "ready", i.e. also after every reconnect. */
  onLive: (live: boolean) => void;
};

export const CLOSE_UNAUTHENTICATED = 4401;
export const CLOSE_TOO_MANY = 4429;

const FIRST_RETRY = 1_000;
const MAX_RETRY = 30_000;
const TOO_MANY_RETRY = 5 * 60_000;
/** The server pings after 25 s of quiet, so this much silence means the connection is dead. */
export const MAX_SILENCE = 60_000;

export class LiveConnection {
  private socket: WebSocket | null = null;
  private stopped = true;
  private connecting = false;
  private live = false;
  private needsFreshToken = false;
  private failures = 0;
  private lastHeard = 0;
  private retryTimer: ReturnType<typeof setTimeout> | undefined;
  private silenceTimer: ReturnType<typeof setTimeout> | undefined;

  constructor(private readonly options: LiveOptions) {}

  start(): void {
    this.stopped = false;
    window.addEventListener("online", this.wake);
    document.addEventListener("visibilitychange", this.wake);
    void this.connect();
  }

  stop(): void {
    this.stopped = true;
    window.removeEventListener("online", this.wake);
    document.removeEventListener("visibilitychange", this.wake);
    clearTimeout(this.retryTimer);
    this.drop();
  }

  /** Back online, or the phone was unlocked: don't wait for the retry timer. */
  private readonly wake = () => {
    if (document.visibilityState === "hidden") return;
    if (this.socket) {
      // Timers stand still while a phone sleeps, so check the clock instead.
      if (Date.now() - this.lastHeard > MAX_SILENCE) this.reconnectIn(0);
    } else {
      this.reconnectIn(0);
    }
  };

  private async connect(): Promise<void> {
    if (this.stopped || this.connecting || this.socket) return;
    this.connecting = true;
    let token: string | null;
    try {
      token = await this.options.getToken(this.needsFreshToken);
    } catch {
      this.connecting = false;
      this.retryLater(); // the server can't be reached
      return;
    }
    this.connecting = false;
    if (this.stopped) return;
    if (token === null) return; // signed out: AuthProvider takes over and stops us
    this.needsFreshToken = false;

    const socket = new WebSocket(this.options.url);
    this.socket = socket;
    this.heard();
    socket.onopen = () => socket.send(JSON.stringify({ type: "auth", token }));
    socket.onmessage = (event) => this.receive(String(event.data));
    socket.onclose = (event) => {
      if (this.socket !== socket) return; // one we already gave up on
      this.drop();
      this.handleClose(event.code);
    };
  }

  private receive(data: string): void {
    this.heard();
    const message = JSON.parse(data) as ServerMessage;
    if (message.type === "ready") {
      this.failures = 0;
      this.live = true;
      this.options.onLive(true);
    } else if (message.type === "change") {
      this.options.onChange(message);
    } else if (message.type === "bye") {
      // The server is closing, and says why here too: the host's proxy can lose the close code.
      // Don't wait for the close itself (drop() makes onclose ignore this socket).
      this.drop();
      this.handleClose(message.code);
    }
  }

  private handleClose(code: number): void {
    if (code === CLOSE_UNAUTHENTICATED) {
      this.needsFreshToken = true;
      // Normal every 15 minutes, when the token expires: come straight back. If a brand-new
      // token is refused too, something is wrong, so slow down.
      if (this.failures === 0) {
        this.failures = 1;
        this.reconnectIn(0);
        return;
      }
    }
    if (code === CLOSE_TOO_MANY) this.reconnectIn(TOO_MANY_RETRY);
    else this.retryLater();
  }

  /** 1 s, 2 s, 4 s ... 30 s, each cut by up to half at random: when a server restarts, its
   * clients shouldn't all come back in the same instant. */
  private retryLater(): void {
    const delay = Math.min(FIRST_RETRY * 2 ** this.failures, MAX_RETRY);
    this.failures += 1;
    this.reconnectIn(delay * (0.5 + Math.random() / 2));
  }

  private reconnectIn(delay: number): void {
    this.drop();
    clearTimeout(this.retryTimer);
    if (this.stopped) return;
    if (delay === 0) void this.connect();
    else this.retryTimer = setTimeout(() => void this.connect(), delay);
  }

  private heard(): void {
    this.lastHeard = Date.now();
    clearTimeout(this.silenceTimer);
    this.silenceTimer = setTimeout(() => {
      this.drop();
      this.retryLater();
    }, MAX_SILENCE);
  }

  private drop(): void {
    clearTimeout(this.silenceTimer);
    const socket = this.socket;
    this.socket = null;
    socket?.close();
    if (this.live) {
      this.live = false;
      this.options.onLive(false);
    }
  }
}
