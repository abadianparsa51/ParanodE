import { Component, ElementRef, OnDestroy, effect, input, output, signal, untracked, viewChild } from '@angular/core';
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
type NativeCopy = { id: string; project_id: string; source_revision: number; source_semantic_hash: string; running?: boolean };
type CopyReview = {
  source_revision: number;
  current_revision: number;
  source_compatible: boolean;
  files: { name: string; state: 'unchanged' | 'modified' | 'missing' | 'unreadable' | 'added'; blocks_import: boolean }[];
};
type Viewer = EventTarget & { scaleViewport: boolean; resizeSession: boolean; disconnect(): void };
type ViewerConstructor = new (
  element: HTMLElement, endpoint: string, options: { wsProtocols: string[] },
) => Viewer;
type PcbResult = {
  id: string;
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
  readonly nativeCopy = signal<NativeCopy | null>(null);
  readonly copyReview = signal<CopyReview | null>(null);
  readonly viewport = viewChild<ElementRef<HTMLElement>>('nativeViewport');
  readonly connection = signal('');
  private viewer?: Viewer;
  private destroyed = false;
  layout: Layout = { width_mm: 40, height_mm: 30, placements: [] };
  private saved = '';
  private generation = 0;
  private readonly client = new StudioClient();
  private stop?: () => void;
  constructor() {
    effect(() => {
      const id = this.projectId();
      untracked(() => {
        this.nativeCopy.set(null);
        this.copyReview.set(null);
        void this.load(id);
        void this.restoreCopy(id);
      });
    });
    effect((cleanup) => {
      const copy = this.nativeCopy();
      const element = this.viewport()?.nativeElement;
      if (!copy?.running || !element) return;
      let cancelled = false;
      untracked(() => void this.attachViewer(copy, element, () => cancelled));
      cleanup(() => {
        cancelled = true;
        this.viewer?.disconnect();
        this.viewer = undefined;
      });
    });
    this.stop = this.client.watch(
      () => this.snapshot(),
      () => this.busy() || this.outdated(),
      () => void this.refresh(),
    );
  }
  ngOnDestroy() {
    this.destroyed = true;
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
  private copyRoute(project: string, copy?: string) {
    const root = 'engineering/projects/' + project + '/native-working-copies';
    return copy ? root + '/' + copy : root;
  }
  private remember(copy: NativeCopy) {
    sessionStorage.setItem('paos-kicad-' + copy.project_id, copy.id);
    if (!this.destroyed && this.projectId() === copy.project_id) this.nativeCopy.set(copy);
  }
  private async restoreCopy(project: string) {
    const key = 'paos-kicad-' + project;
    const id = sessionStorage.getItem(key);
    if (!id) return;
    try {
      const copy = await this.client.request<NativeCopy>(this.copyRoute(project, id) + '/display-status');
      if (this.projectId() === project) this.remember(copy);
    } catch (error) {
      if (this.projectId() === project) this.error.set(this.message(error));
    }
  }
  async createCopy(startEditor = true) {
    const current = this.snapshot();
    if (!current || this.busy() || this.pending) return;
    this.busy.set(true);
    this.error.set('');
    try {
      const result = await this.client.request<PcbResult>(
        'engineering/projects/' + current.id + '/pcb-schematic',
        { expected_revision: current.revision, arguments: {} },
      );
      const copy = await this.client.request<NativeCopy>(
        this.copyRoute(current.id), { expected_revision: current.revision, result_id: result.id },
      );
      this.remember(copy);
      if (!this.destroyed && this.projectId() === current.id && startEditor) {
        await this.updateCopy('display-start');
      }
    } catch (error) {
      if (this.projectId() === current.id) this.error.set(this.message(error));
    } finally {
      if (this.projectId() === current.id) this.busy.set(false);
    }
  }
  async reviewCopy() {
    const copy = this.nativeCopy();
    if (!copy || this.busy()) return;
    this.busy.set(true);
    this.error.set('');
    this.copyReview.set(null);
    try {
      const review = await this.client.request<CopyReview>(this.copyRoute(copy.project_id, copy.id) + '/review');
      if (this.nativeCopy() === copy) this.copyReview.set(review);
    } catch (error) {
      if (this.nativeCopy() === copy) this.error.set(this.message(error));
    } finally {
      if (this.nativeCopy() === copy) this.busy.set(false);
    }
  }

  async updateCopy(action: 'display-start' | 'display-stop' | 'commit-documents' | 'discard') {
    const copy = this.nativeCopy();
    if (!copy) return;
    const project = copy.project_id;
    const route = this.copyRoute(project, copy.id) + '/' + action;
    if (action !== 'commit-documents') this.copyReview.set(null);
    this.busy.set(true);
    this.error.set('');
    try {
      if (action === 'commit-documents') {
        await this.client.request(route, { expected_revision: this.snapshot()?.revision });
        if (this.projectId() === project) {
          this.copyReview.set(null);
          this.changed.emit(project);
          await this.load(project);
        }
      } else if (action === 'discard') {
        await this.client.request(route, {});
        sessionStorage.removeItem('paos-kicad-' + project);
        if (this.projectId() === project) this.nativeCopy.set(null);
      } else {
        this.remember(await this.client.request<NativeCopy>(route, {}));
      }
    } catch (error) {
      if (this.projectId() === project) this.error.set(this.message(error));
    } finally {
      if (this.projectId() === project) this.busy.set(false);
    }
  }
  private async attachViewer(copy: NativeCopy, element: HTMLElement, cancelled: () => boolean) {
    this.connection.set('Connecting to KiCad');
    try {
      const route = this.copyRoute(copy.project_id, copy.id);
      const { ticket } = await this.client.request<{ ticket: string }>(route + '/display-ticket');
      const moduleUrl = '/native-viewer/core/rfb.js';
      const { default: RFB } : { default: ViewerConstructor } = await import(moduleUrl);
      if (cancelled()) return;
      const url = new URL('/api/' + route + '/display-stream', location.href);
      url.protocol = location.protocol === 'https:' ? 'wss:' : 'ws:';
      const viewer = new RFB(element, url.href, { wsProtocols: [ticket] });
      this.viewer = viewer;
      viewer.scaleViewport = true;
      viewer.resizeSession = true;
      viewer.addEventListener('connect', () => {
        if (!cancelled()) this.connection.set('KiCad connected');
      });
      viewer.addEventListener('disconnect', () => {
        if (!cancelled()) {
          this.connection.set('KiCad disconnected');
          this.viewer = undefined;
        }
      });
    } catch (error) {
      if (!cancelled()) this.connection.set(this.message(error));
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
