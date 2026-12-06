/** Native Studio transport. All mutations retain the authoritative PEE revision token. */
export type ProjectRevision = { id: string; revision: number; semantic_hash: string };
export class EngineeringError extends Error {
  constructor(
    message: string,
    readonly status: number,
  ) {
    super(message);
    this.name = 'EngineeringError';
  }
}
export class StudioClient {
  constructor(
    private readonly transport: typeof fetch = (...args) => fetch(...args),
    private readonly base = '/api/',
  ) {}
  async request<T>(path: string, data?: unknown): Promise<T> {
    const response = await this.transport(
      this.base + path,
      data === undefined
        ? {}
        : {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data),
          },
    );
    if (!response.ok) {
      const problem = await response.json().catch(() => ({}));
      throw new EngineeringError(
        typeof problem.error === 'string' ? problem.error : 'The engineering operation failed.',
        response.status,
      );
    }
    return response.json();
  }
  snapshot<T extends ProjectRevision>(id: string) {
    return this.request<T>('engineering/projects/' + encodeURIComponent(id));
  }
  events(id: string, after: number) {
    return this.request<{ revision: number; cursor: number }>(
      'engineering/projects/' + encodeURIComponent(id) + '/events?after=' + after,
    );
  }
  command<T extends ProjectRevision>(current: ProjectRevision, command: string, args: unknown) {
    return this.request<T>('engineering/projects/' + encodeURIComponent(current.id) + '/commands', {
      expected_revision: current.revision,
      command,
      arguments: args,
    });
  }
  /** Each subscription owns its cursor and timer; stopping also discards in-flight responses. */
  watch(
    project: () => ProjectRevision | null,
    paused: () => boolean,
    onChange: (event: { revision: number; cursor: number }) => void,
    onError: (error: unknown) => void = () => {},
    interval = 1500,
  ): () => void {
    type EventBatch = { revision: number; cursor: number };
    let stopped = false;
    let inFlight = false;
    let cursor = 0;
    let identity = '';
    let socket: WebSocket | undefined;
    let retryAt = 0;
    let pending: EventBatch | undefined;

    const deliver = () => {
      if (!pending || paused()) return;
      const current = project();
      if (current?.id === identity && pending.revision > current.revision) onChange(pending);
    };

    const receive = (batch: EventBatch) => {
      cursor = batch.cursor;
      pending = batch;
      deliver();
    };

    const tick = async () => {
      if (stopped) return;
      const id = project()?.id ?? '';
      if (id !== identity) {
        socket?.close();
        socket = undefined;
        identity = id;
        cursor = 0;
        pending = undefined;
        retryAt = 0;
      }
      if (!id || paused()) return;
      if (socket) {
        deliver();
        return;
      }
      if (inFlight) return;
      inFlight = true;
      const route = 'engineering/projects/' + encodeURIComponent(id);
      const active = () => !stopped && identity === id && project()?.id === id;
      try {
        if (Date.now() >= retryAt && typeof WebSocket !== 'undefined') {
          retryAt = Date.now() + 10_000;
          const { ticket } = await this.request<{ ticket: string | null }>(route + '/event-ticket');
          if (!active()) return;
          if (ticket) {
            const url = new URL(this.base + route + '/event-stream', location.href);
            url.protocol = url.protocol === 'https:' ? 'wss:' : 'ws:';
            url.searchParams.set('after', String(cursor));
            const connection = new WebSocket(url, ticket);
            socket = connection;
            connection.onmessage = (message) => {
              if (active() && socket === connection) receive(JSON.parse(message.data));
            };
            connection.onclose = () => {
              if (socket === connection) socket = undefined;
            };
            return;
          }
          retryAt = Infinity;
        }
        const event = await this.events(id, cursor);
        if (active()) receive(event);
      } catch (error) {
        if (active()) onError(error);
      } finally {
        inFlight = false;
      }
    };
    const timer = setInterval(() => void tick(), interval);
    return () => {
      stopped = true;
      clearInterval(timer);
      socket?.close();
    };
  }

  stale(result: { semantic_hash: string }, current: ProjectRevision) {
    return result.semantic_hash !== current.semantic_hash;
  }
}
