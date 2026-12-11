import { StudioClient } from './studio-sdk';
import { Component, OnDestroy, computed, effect, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CdkDrag, CdkDragEnd } from '@angular/cdk/drag-drop';

type Terminal = { component: string; pin: string };
type Part = { id: string; profile: string; parameters?: Record<string, number> };
type Net = { id: string; name?: string; terminals: Terminal[] };
type Profile = {
  name: string;
  pins: Record<string, unknown>;
  electrical_model: string;
  parameters?: Record<
    string,
    { unit: string; minimum: number; maximum: number; required: boolean }
  >;
};
type Snapshot = {
  id: string;
  revision: number;
  semantic_hash: string;
  model: {
    hardware: { board: string; components: Part[] };
    circuit: { nets: Net[]; breadboards: unknown[] };
  };
  workspace: Record<string, unknown>;
};
type Vector = {
  name: string;
  unit: string;
  values: (number | { real: number; imaginary: number })[];
};
type Evidence = {
  scope: string;
  netlist?: string;
  nodes?: Record<string, Terminal[]>;
  result?: { plot: string; point_count: number; vectors: Vector[] };
  errors?: { code: string; message: string }[];
  warnings?: { code: string; message: string }[];
  tool?: { name: string; version: string };
  log?: string;
};
type Result = {
  id: string;
  revision: number;
  semantic_hash: string;
  stale: boolean;
  evidence: Evidence;
};

@Component({
  selector: 'pa-circuit-studio',
  standalone: true,
  imports: [FormsModule, CdkDrag],
  templateUrl: './circuit-studio.html',
  styleUrl: './circuit-studio.css',
})
export class CircuitStudio implements OnDestroy {
  readonly Math = Math;
  readonly projectId = input.required<string>();
  readonly analysisOnly = input(false);
  readonly changed = output<string>();
  readonly snapshot = signal<Snapshot | null>(null);
  readonly registry = signal<Record<string, Profile>>({});
  readonly busy = signal(false);
  readonly outdated = signal(false);
  readonly error = signal('');
  readonly result = signal<Result | null>(null);
  readonly tool = signal<{ state: string; version?: string; reason?: string } | null>(null);
  readonly selectedNet = signal<string | null>(null);
  private requestId = 0;
  private syncing = false;
  private stopEvents?: () => void;
  partId = 'r1';
  profileId = 'ideal-resistor';
  partValue = 1000;
  sourceAc = 0;
  first = '';
  second = '';
  netName = '';
  reference = '';
  analysis: 'op' | 'dc' | 'ac' | 'tran' = 'op';
  source = '';
  sweepStart = 0;
  sweepStop = 5;
  sweepStep = 1;
  frequencyStart = 10;
  frequencyStop = 1000;
  frequencyPoints = 100;
  timeStep = 0.00001;
  timeStop = 0.005;
  initialTerminal = '';
  initialVoltage = 0;
  readonly selectedVector = signal('');
  newName = 'Electrical project';
  parameterDraft: Record<string, Record<string, number>> = {};
  constructor() {
    effect(() => {
      const id = this.projectId();
      void this.load(id);
    });
    this.stopEvents = this.client.watch(
      () => this.snapshot(),
      () => this.busy() || this.outdated() || this.syncing,
      () => void this.syncEvents(),
    );
  }
  ngOnDestroy() {
    this.stopEvents?.();
    this.requestId++;
  }
  get pendingParameters() {
    return this.parts.some(
      (part) =>
        JSON.stringify(this.parameterDraft[part.id] ?? {}) !==
        JSON.stringify(part.parameters ?? {}),
    );
  }
  /** Visual-only commits may advance the token without replacing pending semantic edits. */
  synchronizeWorkspace(next: {
    id: string;
    revision: number;
    semantic_hash: string;
    workspace: Record<string, unknown>;
  }) {
    const current = this.snapshot();
    if (
      current &&
      !this.busy() &&
      current.id === next.id &&
      current.semantic_hash === next.semantic_hash &&
      next.revision > current.revision
    ) {
      this.snapshot.set({ ...current, revision: next.revision, workspace: next.workspace });
    }
  }
  private async syncEvents() {
    const current = this.snapshot();
    if (!current || this.busy() || this.outdated() || this.syncing) return;
    this.syncing = true;
    try {
      if (this.projectId() !== current.id || this.busy()) return;
      {
        const next = await this.client.snapshot<Snapshot>(current.id);
        if (this.projectId() !== current.id || this.busy()) return;
        if (next.semantic_hash === current.semantic_hash) {
          this.synchronizeWorkspace(next);
          return;
        }
        if (this.pendingParameters) {
          this.outdated.set(true);
          this.error.set(
            'Another Studio changed this project. Parameter edits are preserved; reload to reconcile.',
          );
          return;
        }
        if (
          this.projectId() === current.id &&
          !this.busy() &&
          next.revision > this.snapshot()!.revision
        ) {
          this.snapshot.set(next);
          this.refreshFields();
          this.changed.emit(next.id);
        }
      }
    } catch {
      /* Keep the last known state; all writes still require its revision token. */
    } finally {
      this.syncing = false;
    }
  }
  private readonly client = new StudioClient();
  private request<T>(path: string, data?: unknown): Promise<T> {
    return this.client.request<T>(path, data);
  }
  async load(id = this.projectId()) {
    const index = ++this.requestId;
    this.busy.set(true);
    this.outdated.set(false);
    this.error.set('');
    try {
      const [snapshot, registry, tools] = await Promise.all([
        this.client.snapshot<Snapshot>(id),
        this.request<{ profiles: Record<string, Profile> }>('engineering/registry'),
        this.request<{ ngspice: { state: string; version?: string; reason?: string } }>(
          'engineering/tools',
        ),
      ]);
      if (index !== this.requestId || id !== this.projectId()) return;
      if (this.snapshot()?.id !== snapshot.id) {
        this.result.set(null);
        this.selectedNet.set(null);
      }
      this.snapshot.set(snapshot);
      this.registry.set(registry.profiles);
      this.tool.set(tools.ngspice);
      this.refreshFields();
    } catch (error) {
      if (index === this.requestId) this.error.set(this.message(error));
    } finally {
      if (index === this.requestId) this.busy.set(false);
    }
  }
  get profiles() {
    return Object.entries(this.registry()).filter(
      ([, p]) => p.electrical_model === 'ideal-primitive',
    );
  }
  get parts() {
    return this.snapshot()?.model.hardware.components ?? [];
  }
  get boardPart(): Part | null {
    const board = this.snapshot()?.model.hardware.board;

    if (!board || !this.registry()[board]) {
      return null;
    }

    return {
      id: '$board',
      profile: board,
    };
  }

  readonly circuitParts = computed<Part[]>(() => {
    const board = this.boardPart;
    return board ? [...this.parts, board] : this.parts;
  });

  readonly circuitWidth = computed(() => Math.max(
    730,
    ...this.circuitParts().map((part, index) => this.position(part, index).x + 255),
  ));

  readonly circuitHeight = computed(() => Math.max(
    300,
    ...this.circuitParts().map((part, index) =>
      this.position(part, index).y + Math.max(78, this.pins(part).length * 16 + 40) + 35,
    ),
  ));

  get sources() {
    return this.parts.filter((p) => p.profile === 'ideal-dc-source');
  }
  get parameter() {
    return Object.entries(this.registry()[this.profileId]?.parameters ?? {}).find(
      ([key]) => key !== 'ac_voltage',
    );
  }
  get nodeMapping() {
    return JSON.stringify(this.result()?.evidence.nodes, null, 2);
  }
  pins(part: Part) {
    return Object.keys(this.registry()[part.profile]?.pins ?? {});
  }
  fields(part: Part) {
    return Object.entries(this.registry()[part.profile]?.parameters ?? {});
  }
  get terminals() {
    return this.circuitParts().flatMap((part) =>
      this.pins(part).map((pin) => ({
        value: this.terminalValue({ component: part.id, pin }),

        label:
          part.id === '$board'
            ? `${this.registry()[part.profile]?.name ?? part.profile} · ${
                /^\d+$/.test(pin) ? `GPIO ${pin}` : pin
              }`
            : `${part.id} · ${pin}`,
      })),
    );
  }
  private terminalValue(terminal: Terminal) {
    return JSON.stringify({ component: terminal.component, pin: terminal.pin });
  }
  private refreshFields() {
    this.parameterDraft = Object.fromEntries(this.parts.map((p) => [p.id, { ...p.parameters }]));
    const choices = this.terminals;
    if (!choices.some((t) => t.value === this.first)) this.first = choices[0]?.value ?? '';
    if (!choices.some((t) => t.value === this.second)) this.second = choices[1]?.value ?? '';
    if (!choices.some((t) => t.value === this.reference))
      this.reference =
        choices.find((t) => t.label.endsWith('negative'))?.value ?? choices[0]?.value ?? '';
    if (!this.sources.some((p) => p.id === this.source)) this.source = this.sources[0]?.id ?? '';
  }
  chooseProfile(value: string) {
    this.profileId = value;
    this.partValue =
      value === 'ideal-capacitor'
        ? 1e-6
        : value === 'ideal-dc-source'
          ? 5
          : value === 'ideal-inductor'
            ? 1
            : 1000;
  }
  private async command(name: string, args: unknown) {
    const current = this.snapshot();
    if (!current || this.busy() || this.outdated()) return;
    if (this.pendingParameters && name !== 'SetCircuitComponentParameters') {
      this.error.set('Apply parameter edits before changing circuit structure or placement.');
      return;
    }
    const drafts = this.parameterDraft;
    const edited = this.parts
      .filter(
        (part) => JSON.stringify(drafts[part.id] ?? {}) !== JSON.stringify(part.parameters ?? {}),
      )
      .map((part) => part.id);
    this.busy.set(true);
    this.error.set('');
    try {
      const next = await this.client.command<Snapshot>(current, name, args);
      if (this.projectId() !== current.id) return;
      this.snapshot.set(next);
      this.refreshFields();
      for (const identity of edited)
        if (
          identity !== (args as { id?: string }).id &&
          this.parts.some((part) => part.id === identity)
        )
          this.parameterDraft[identity] = drafts[identity];
      this.changed.emit(next.id);
    } catch (error) {
      if (this.projectId() === current.id) this.error.set(this.message(error));
    } finally {
      if (this.projectId() === current.id) this.busy.set(false);
    }
  }
  async addPart() {
    const parameter = this.parameter;
    if (!parameter) return;
    const parameters: Record<string, number> = { [parameter[0]]: this.partValue };
    if (this.profileId === 'ideal-dc-source' && this.sourceAc)
      parameters['ac_voltage'] = this.sourceAc;
    await this.command('AddCircuitComponent', {
      id: this.partId,
      profile: this.profileId,
      parameters,
    });
  }
  async editPart(part: Part) {
    await this.command('SetCircuitComponentParameters', {
      id: part.id,
      parameters: this.parameterDraft[part.id],
    });
  }
  async removePart(part: Part) {
    await this.command(
      part.profile.startsWith('ideal-') ? 'RemoveCircuitComponent' : 'RemoveComponent',
      part.profile.startsWith('ideal-') ? { id: part.id } : { component_id: part.id },
    );
  }
  async addNet() {
    if (!this.first || !this.second || this.first === this.second) return;
    await this.command('ReplaceCircuit', {
      nets: [
        ...(this.snapshot()?.model.circuit.nets ?? []),
        {
          id: crypto.randomUUID(),
          name: this.netName,
          terminals: [JSON.parse(this.first), JSON.parse(this.second)],
        },
      ],
      breadboards: this.snapshot()?.model.circuit.breadboards ?? [],
    });
  }
  async removeNet(id: string) {
    await this.command('ReplaceCircuit', {
      nets: this.snapshot()?.model.circuit.nets.filter((n) => n.id !== id),
      breadboards: this.snapshot()?.model.circuit.breadboards ?? [],
    });
  }
  terminalInNet(net: Net, value: string) {
    return net.terminals.some((terminal) => this.terminalValue(terminal) === value);
  }

  async reconnect(netId: string, previous: Terminal, value: string) {
    const circuit = this.snapshot()?.model.circuit;
    const net = circuit?.nets.find((item) => item.id === netId);
    const before = this.terminalValue(previous);
    if (
      !circuit || !net || !this.terminalInNet(net, before) || this.terminalInNet(net, value) ||
      !this.terminals.some((terminal) => terminal.value === value)
    ) return;
    const replacement: Terminal = JSON.parse(value);
    const updated: Net = {
      ...net,
      terminals: net.terminals.map((terminal) =>
        this.terminalValue(terminal) === before ? replacement : terminal,
      ),
    };
    await this.command('ReplaceCircuit', {
      nets: circuit.nets.map((item) => item.id === netId ? updated : item),
      breadboards: circuit.breadboards,
    });
  }
  private configuration() {
    const base = { type: this.analysis, reference: JSON.parse(this.reference) };
    if (this.analysis === 'dc')
      return {
        ...base,
        source: this.source,
        start: this.sweepStart,
        stop: this.sweepStop,
        step: this.sweepStep,
      };
    if (this.analysis === 'ac')
      return {
        ...base,
        start: this.frequencyStart,
        stop: this.frequencyStop,
        points: this.frequencyPoints,
        spacing: 'lin',
      };
    if (this.analysis === 'tran')
      return {
        ...base,
        step: this.timeStep,
        stop: this.timeStop,
        initial_conditions: this.initialTerminal
          ? [{ terminal: JSON.parse(this.initialTerminal), voltage: this.initialVoltage }]
          : [],
      };
    return base;
  }
  async analyze(operation: 'circuit' | 'spice-netlist' | 'spice') {
    const current = this.snapshot();
    if (!current || this.busy() || this.outdated()) return;
    if (this.pendingParameters) {
      this.error.set(
        'Apply parameter edits before analysis; results use saved engineering values.',
      );
      return;
    }
    this.busy.set(true);
    this.error.set('');
    try {
      const result = await this.request<Result>(
        'engineering/projects/' + current.id + '/' + operation,
        {
          expected_revision: current.revision,
          arguments: operation === 'circuit' ? {} : { analysis: this.configuration() },
        },
      );
      if (this.projectId() === current.id) {
        this.result.set(result);
        const vectors = result.evidence.result?.vectors ?? [];
        this.selectedVector.set(
          vectors.find((vector) => vector.unit === 'voltage')?.name ?? vectors[0]?.name ?? '',
        );
      }
    } catch (error) {
      if (this.projectId() === current.id) this.error.set(this.message(error));
    } finally {
      if (this.projectId() === current.id) this.busy.set(false);
    }
  }
  get stale() {
    return (
      !!this.result() && !!this.snapshot() && this.client.stale(this.result()!, this.snapshot()!)
    );
  }
  readonly vector = computed(() =>
    this.result()?.evidence.result?.vectors.find((vector) => vector.name === this.selectedVector()),
  );
  scalar(value: number | { real: number; imaginary: number }) {
    return typeof value === 'number' ? value : Math.hypot(value.real, value.imaginary);
  }
  format(value: number | { real: number; imaginary: number } | undefined) {
    return value === undefined
      ? '—'
      : typeof value === 'number'
        ? value.toPrecision(7)
        : value.real.toPrecision(7) + ' + j' + value.imaginary.toPrecision(7);
  }
  readonly waveform = computed(() => {
    const samples = this.vector()?.values;
    if (!samples?.length) return null;
    const values = samples.map((value) => this.scalar(value));
    let low = values[0];
    let high = values[0];
    for (const value of values) {
      low = Math.min(low, value);
      high = Math.max(high, value);
    }
    const stride = values.length <= 1500 ? 1 : Math.ceil((values.length - 2) / 749);
    const formatPoint = (index: number) => {
      const ratio = high === low ? 0.5 : (values[index] - low) / (high - low);
      return {
        x: 20 + (560 * index) / Math.max(1, values.length - 1),
        y: 280 - 250 * ratio,
      };
    };
    const points: string[] = [];
    const appendPoint = (index: number) => {
      const { x, y } = formatPoint(index);
      points.push(`${x},${y}`);
    };
    appendPoint(0);
    for (let start = 1; start < values.length - 1; start += stride) {
      let minimum = start;
      let maximum = start;
      const end = Math.min(start + stride, values.length - 1);
      for (let index = start + 1; index < end; index++) {
        if (values[index] < values[minimum]) minimum = index;
        if (values[index] > values[maximum]) maximum = index;
      }
      // Retain peaks between plotted samples and keep them in their source order.
      appendPoint(Math.min(minimum, maximum));
      if (minimum !== maximum) appendPoint(Math.max(minimum, maximum));
    }
    const last = formatPoint(values.length - 1);
    if (values.length > 1) points.push(`${last.x},${last.y}`);
    return { points: points.join(' '), last, low, high, complex: typeof samples[0] !== 'number' };
  });
  terminalAnchor(position: { x: number; y: number }, pinIndex: number) {
    return { x: position.x + 180, y: position.y + 32 + pinIndex * 16 };
  }
  get positions(): Record<string, { x: number; y: number }> {
    return (
      (this.snapshot()?.workspace['circuitPositions'] as Record<
        string,
        { x: number; y: number }
      >) ?? {}
    );
  }
  position(part: Part, index: number) {
    return (
      this.positions[part.id] ?? { x: 30 + (index % 3) * 230, y: 35 + Math.floor(index / 3) * 130 }
    );
  }
  endpoint(terminal: Terminal) {
    const index = this.circuitParts().findIndex((part) => part.id === terminal.component);

    if (index < 0) {
      return null;
    }

    const part = this.circuitParts()[index];
    const position = this.position(part, index);
    const pins = this.pins(part);
    const pinIndex = pins.indexOf(terminal.pin);

    if (pinIndex < 0) {
      return null;
    }

    return this.terminalAnchor(position, pinIndex);
  }
  path(net: Net, index: number) {
    const points = net.terminals.map((t) => this.endpoint(t)).filter((p) => p !== null);
    if (points.length < 2) return '';
    const trunk = Math.max(...points.map((point) => point.x)) + 12 + (index % 12) * 5;
    const levels = points.map((point) => point.y);
    const branches = points.map(({ x, y }) => `M${x},${y}H${trunk}`);
    return `M${trunk},${Math.min(...levels)}V${Math.max(...levels)} ${branches.join(' ')}`;
  }
  move(event: CdkDragEnd, part: Part, index: number) {
    const svg = event.source.element.nativeElement.closest('svg') as SVGSVGElement | null;
    const matrix = svg?.getScreenCTM()?.inverse();
    const dx = matrix
      ? matrix.a * event.distance.x + matrix.c * event.distance.y
      : event.distance.x;
    const dy = matrix
      ? matrix.b * event.distance.x + matrix.d * event.distance.y
      : event.distance.y;
    event.source.reset();
    void this.movePart(part, index, dx, dy);
  }

  moveWithKeys(event: KeyboardEvent, part: Part, index: number) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    const step = event.shiftKey ? 20 : 5;
    let dx = 0;
    let dy = 0;
    switch (event.key) {
      case 'ArrowLeft': dx = -step; break;
      case 'ArrowRight': dx = step; break;
      case 'ArrowUp': dy = -step; break;
      case 'ArrowDown': dy = step; break;
      default: return;
    }
    event.preventDefault();
    if (!event.repeat) void this.movePart(part, index, dx, dy);
  }

  private async movePart(part: Part, index: number, dx: number, dy: number) {
    if (this.busy() || this.outdated()) return;
    const position = this.position(part, index);
    const x = Math.max(0, position.x + dx);
    const y = Math.max(0, position.y + dy);
    if (position.x === x && position.y === y) return;
    await this.command('SetWorkspace', {
      workspace: {
        ...this.snapshot()?.workspace,
        circuitPositions: {
          ...this.positions,
          [part.id]: { x, y },
        },
      },
    });
  }
  download(kind: 'netlist' | 'result') {
    const result = this.result();
    if (!result) return;
    const content = kind === 'netlist' ? result.evidence.netlist : JSON.stringify(result, null, 2);
    if (!content) return;
    const url = URL.createObjectURL(
      new Blob([content], { type: kind === 'netlist' ? 'text/plain' : 'application/json' }),
    );
    const link = document.createElement('a');
    link.href = url;
    link.download = kind === 'netlist' ? 'paranode-circuit.cir' : 'paranode-electrical-result.json';
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  async create() {
    if (this.busy()) return;
    if (this.pendingParameters) {
      this.error.set('Apply parameter edits before creating another project.');
      return;
    }
    this.busy.set(true);
    this.error.set('');
    try {
      const empty = await this.request<Record<string, unknown>>('projects/new', {});
      const saved = await this.request<{ id: string }>('projects/save', {
        ...empty,
        name: this.newName,
      });
      this.changed.emit(saved.id);
    } catch (error) {
      this.error.set(this.message(error));
    } finally {
      this.busy.set(false);
    }
  }
  private message(error: unknown) {
    return error instanceof Error ? error.message : 'The engineering operation failed.';
  }
}
