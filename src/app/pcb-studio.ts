import { Component, OnDestroy, effect, input, output, signal, untracked } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ProjectRevision, StudioClient } from './studio-sdk';
type Placement = {
  component: string;
  footprint: string;
  pads: Record<string, string>;
  x_mm: number;
  y_mm: number;
  rotation_deg: number;
};
type Layout = { width_mm: number; height_mm: number; placements: Placement[] };
type Snapshot = ProjectRevision & {
  model: {
    hardware: { components: { id: string; profile: string }[] };
    pcb: Partial<Layout>;
    artifacts?: { kicad_project?: { base_revision: number } };
  };
};
type Issue = { type: string; description: string; severity: string };
type Artifact = { content: string; sha256: string; name: string };
type PcbOperation = 'pcb-export' | 'pcb-drc' | 'pcb-schematic' | 'pcb-fabrication';
type PcbResult = {
  revision: number;
  semantic_hash: string;
  evidence: {
    scope: string;
    manufacturing_ready: boolean;
    artifact: Artifact;
    routing: string;
    erc?: { state: string; report: { sheets: { violations: Issue[] }[] } };
    schematic_artifacts?: Artifact[];
    fabrication_artifacts?: Artifact[];
    drc?: {
      state: string;
      report: { violations: Issue[]; unconnected_items: Issue[]; schematic_parity: Issue[] };
    };
  };
};
@Component({
  selector: 'pa-pcb-studio',
  standalone: true,
  imports: [FormsModule],
  templateUrl: './pcb-studio.html',
  styleUrl: './pcb-studio.css',
})
export class PcbStudio implements OnDestroy {
  readonly projectId = input.required<string>();
  readonly changed = output<string>();
  readonly snapshot = signal<Snapshot | null>(null);
  readonly busy = signal(false);
  readonly error = signal('');
  readonly outdated = signal(false);
  readonly result = signal<PcbResult | null>(null);
  layout: Layout = { width_mm: 40, height_mm: 30, placements: [] };
  private saved = '';
  private generation = 0;
  private readonly client = new StudioClient();
  private stop?: () => void;
  constructor() {
    effect(() => {
      const id = this.projectId();
      untracked(() => void this.load(id));
    });
    this.stop = this.client.watch(
      () => this.snapshot(),
      () => this.busy() || this.outdated(),
      () => void this.refresh(),
    );
  }
  ngOnDestroy() {
    this.generation++;
    this.stop?.();
  }
  get pending() {
    return JSON.stringify(this.layout) !== this.saved;
  }
  get stale() {
    return (
      !!this.result() && !!this.snapshot() && this.client.stale(this.result()!, this.snapshot()!)
    );
  }
  get issues() {
    const report = this.result()?.evidence.drc?.report;
    return report
      ? [...report.violations, ...report.unconnected_items, ...report.schematic_parity]
      : [];
  }
  pins(item: Placement) {
    return Object.keys(item.pads);
  }
  synchronizeWorkspace(next: ProjectRevision) {
    const current = this.snapshot();
    if (
      current &&
      next.id === current.id &&
      next.semantic_hash === current.semantic_hash &&
      next.revision > current.revision
    )
      this.snapshot.set({ ...current, revision: next.revision });
  }
  async refresh() {
    const id = this.projectId();
    try {
      const next = await this.client.snapshot<Snapshot>(id);
      if (id !== this.projectId() || this.busy()) return;
      const current = this.snapshot();
      if (current && next.semantic_hash !== current.semantic_hash && this.pending) {
        this.outdated.set(true);
        this.error.set(
          'Another Studio changed engineering data. PCB edits are preserved; reload to reconcile.',
        );
        return;
      }
      if (current && next.semantic_hash === current.semantic_hash) {
        this.synchronizeWorkspace(next);
        return;
      }
      await this.load(id);
    } catch (error) {
      this.error.set(this.message(error));
    }
  }
  async load(id = this.projectId()) {
    const generation = ++this.generation;
    this.busy.set(true);
    this.error.set('');
    try {
      const [snapshot, registry] = await Promise.all([
        this.client.snapshot<Snapshot>(id),
        this.client.request<{ profiles: Record<string, { pins: Record<string, unknown> }> }>(
          'engineering/registry',
        ),
      ]);
      if (generation !== this.generation || id !== this.projectId()) return;
      if (this.snapshot()?.id !== id) this.result.set(null);
      this.snapshot.set(snapshot);
      const pcb = snapshot.model.pcb;
      this.layout = {
        width_mm: pcb.width_mm ?? 40,
        height_mm: pcb.height_mm ?? 30,
        placements: snapshot.model.hardware.components.map((part, index) => {
          const saved = pcb.placements?.find((item) => item.component === part.id);
          return saved
            ? structuredClone(saved)
            : {
                component: part.id,
                footprint: '',
                pads: Object.fromEntries(
                  Object.keys(registry.profiles[part.profile]?.pins ?? {}).map((pin) => [pin, '']),
                ),
                x_mm: 10 + index * 5,
                y_mm: 10,
                rotation_deg: 0,
              };
        }),
      };
      this.saved = JSON.stringify(this.layout);
      this.outdated.set(false);
    } catch (error) {
      if (generation === this.generation) this.error.set(this.message(error));
    } finally {
      if (generation === this.generation) this.busy.set(false);
    }
  }
  async save() {
    const current = this.snapshot();
    if (!current || this.busy() || this.outdated()) return;
    this.busy.set(true);
    this.error.set('');
    try {
      const next = await this.client.command<Snapshot>(current, 'ReplacePCBLayout', {
        layout: this.layout,
      });
      if (this.projectId() !== current.id) return;
      this.snapshot.set(next);
      this.saved = JSON.stringify(this.layout);
      this.changed.emit(next.id);
    } catch (error) {
      this.error.set(this.message(error));
    } finally {
      if (this.projectId() === current.id) this.busy.set(false);
    }
  }
  async run(operation: PcbOperation) {
    const current = this.snapshot();
    if (!current || this.busy() || this.outdated()) return;
    if (this.pending) {
      this.error.set('Save PCB mappings before running KiCad.');
      return;
    }
    this.busy.set(true);
    this.error.set('');
    try {
      const result = await this.client.request<PcbResult>(
        'engineering/projects/' + current.id + '/' + operation,
        { expected_revision: current.revision, arguments: {} },
      );
      if (this.projectId() === current.id) this.result.set(result);
    } catch (error) {
      this.error.set(this.message(error));
    } finally {
      if (this.projectId() === current.id) this.busy.set(false);
    }
  }
  download(artifact: Artifact) {
    const data = Uint8Array.from(atob(artifact.content), (c) => c.charCodeAt(0));
    const url = URL.createObjectURL(new Blob([data]));
    const link = document.createElement('a');
    link.href = url;
    link.download = artifact.name;
    link.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
  message(error: unknown) {
    return error instanceof Error ? error.message : 'PCB operation failed.';
  }
}
