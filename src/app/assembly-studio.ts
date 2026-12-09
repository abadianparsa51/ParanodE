import { Component, OnDestroy, computed, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ProjectRevision, StudioClient } from './studio-sdk';

type Terminal = { component: string; pin: string };
type Placement = { hole: string; terminal: Terminal };
type Breadboard = {
  id: string;
  rows: number;
  strips: string[][];
  rails: { id: string; holes: string[] }[];
  placements: Placement[];
};
export type AssemblySnapshot = ProjectRevision & {
  model: {
    hardware: { components: { id: string; profile: string }[] };
    circuit: { nets: unknown[]; breadboards: Breadboard[] };
  };
};
type Evidence = {
  errors: { message: string }[];
  warnings: { message: string }[];
  steps?: { action: 'place' | 'connect'; start: Terminal; end: Terminal }[];
};
type Result = ProjectRevision & { evidence: Evidence };

@Component({
  selector: 'pa-assembly-studio',
  imports: [FormsModule],
  templateUrl: './assembly-studio.html',
})
export class AssemblyStudio implements OnDestroy {
  readonly snapshot = input.required<AssemblySnapshot>();
  readonly mode = input.required<'breadboard' | 'guided'>();
  readonly changed = output<string>();
  readonly busy = signal(false);
  readonly error = signal('');
  readonly result = signal<Result | null>(null);
  readonly selectedBoard = signal('');
  readonly hole = signal('');
  readonly step = signal(0);
  readonly boards = computed(() => this.snapshot().model.circuit.breadboards);
  readonly board = computed(
    () => this.boards().find((board) => board.id === this.selectedBoard()) ?? this.boards()[0],
  );
  readonly rows = computed(() => {
    const board = this.board();
    if (!board) return [];
    return Array.from({ length: board.rows }, (_, index) => {
      const stripHoles = board.strips.map((strip) => strip.map((column) => column + (index + 1)));
      return [...stripHoles, ...board.rails.map((rail) => [rail.holes[index] ?? ''])];
    });
  });
  readonly occupied = computed(
    () =>
      new Map(this.board()?.placements.map((placement) => [placement.hole, placement.terminal])),
  );
  readonly currentResult = computed(() => {
    const result = this.result();
    return result?.semantic_hash === this.snapshot().semantic_hash ? result : null;
  });

  component = '';
  pin = '';
  private readonly client = new StudioClient();
  private alive = true;

  ngOnDestroy() {
    this.alive = false;
  }

  selectHole(hole: string) {
    this.hole.set(hole);
    const terminal = this.occupied().get(hole);
    if (terminal) {
      this.component = terminal.component;
      this.pin = terminal.pin;
    }
  }

  async addBoard() {
    const current = this.snapshot();
    const used = new Set([
      ...current.model.hardware.components.map((component) => component.id),
      ...this.boards().map((board) => board.id),
    ]);
    let suffix = 1;
    while (used.has('breadboard-' + suffix)) suffix++;
    const board: Breadboard = {
      id: 'breadboard-' + suffix,
      rows: 30,
      strips: [
        ['a', 'b', 'c', 'd', 'e'],
        ['f', 'g', 'h', 'i', 'j'],
      ],
      rails: ['lp', 'ln', 'rp', 'rn'].map((id) => ({
        id,
        holes: Array.from({ length: 30 }, (_, index) => id + (index + 1)),
      })),
      placements: [],
    };
    if (await this.save([...this.boards(), board])) {
      this.selectedBoard.set(board.id);
      this.hole.set('');
    }
  }

  async place(remove: boolean) {
    const board = this.board();
    const hole = this.hole();
    if (!board || !hole || (!remove && (!this.component || !this.pin.trim()))) return;
    const placements = board.placements.filter((item) => item.hole !== hole);
    if (!remove)
      placements.push({ hole, terminal: { component: this.component, pin: this.pin.trim() } });
    await this.save(
      this.boards().map((item) => (item.id === board.id ? { ...item, placements } : item)),
    );
  }

  private async save(breadboards: Breadboard[]) {
    if (this.busy()) return false;
    const current = this.snapshot();
    this.busy.set(true);
    this.error.set('');
    try {
      await this.client.command(current, 'ReplaceCircuit', {
        nets: current.model.circuit.nets,
        breadboards,
      });
      if (this.alive && this.snapshot().id === current.id) this.changed.emit(current.id);
      return this.alive && this.snapshot().id === current.id;
    } catch (error) {
      if (this.alive && this.snapshot().id === current.id) this.showError(error);
      return false;
    } finally {
      if (this.alive) this.busy.set(false);
    }
  }

  async check() {
    if (this.busy()) return;
    const current = this.snapshot();
    const operation = this.mode() === 'guided' ? 'guided-build' : 'circuit';
    this.busy.set(true);
    this.error.set('');
    try {
      const result = await this.client.request<Result>(
        'engineering/projects/' + current.id + '/' + operation,
        { expected_revision: current.revision, arguments: {} },
      );
      if (this.alive && this.snapshot().id === current.id) {
        this.step.set(0);
        this.result.set(result);
      }
    } catch (error) {
      if (this.alive && this.snapshot().id === current.id) this.showError(error);
    } finally {
      if (this.alive) this.busy.set(false);
    }
  }

  terminalText(terminal: Terminal | undefined) {
    return terminal ? terminal.component + ':' + terminal.pin : 'Empty';
  }

  private showError(error: unknown) {
    this.error.set(error instanceof Error ? error.message : 'The assembly operation failed.');
  }
}
