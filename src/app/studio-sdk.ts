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
    let stopped = false,
      inFlight = false,
      cursor = 0,
      identity = '';
    const timer = setInterval(async () => {
      const current = project();
      if (stopped || inFlight || paused() || !current) return;
      if (identity !== current.id) {
        identity = current.id;
        cursor = 0;
      }
      inFlight = true;
      try {
        const event = await this.events(current.id, cursor);
        if (stopped || project()?.id !== current.id || paused()) return;
        cursor = event.cursor;
        if (event.revision > (project()?.revision ?? -1)) onChange(event);
      } catch (error) {
        if (!stopped) onError(error);
      } finally {
        inFlight = false;
      }
    }, interval);
    return () => {
      stopped = true;
      clearInterval(timer);
    };
  }
  stale(result: { semantic_hash: string }, current: ProjectRevision) {
    return result.semantic_hash !== current.semantic_hash;
  }
}
