import { PcbStudio } from './pcb-studio';
import {
  Component,
  OnDestroy,
  TemplateRef,
  effect,
  input,
  output,
  signal,
  viewChild,
  untracked,
} from '@angular/core';
import { NgTemplateOutlet } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { CdkDrag, CdkDragHandle, CdkDragEnd } from '@angular/cdk/drag-drop';
import { CircuitStudio } from './circuit-studio';
import { ProjectRevision, StudioClient } from './studio-sdk';
type WindowId = 'circuit' | 'project' | 'tools' | 'pcb';
type WindowState = {
  x: number;
  y: number;
  minimized: boolean;
  maximized: boolean;
  closed: boolean;
  z: number;
};
type Snapshot = ProjectRevision & {
  model: {
    metadata: { name?: string };
    hardware: { board: string; components: { id: string; profile: string }[] };
  };
  workspace: Record<string, unknown>;
};
@Component({
  selector: 'pa-native-workspace',
  standalone: true,
  imports: [PcbStudio, NgTemplateOutlet, FormsModule, CdkDrag, CdkDragHandle, CircuitStudio],
  templateUrl: './native-workspace.html',
  styleUrl: './native-workspace.css',
})
export class NativeWorkspace implements OnDestroy {
  readonly projectId = input.required<string>();
  readonly changed = output<string>();
  readonly layoutChanged = output<{ id: string; fromRevision: number; revision: number }>();
  readonly studioTemplate = input<TemplateRef<unknown>>();
  readonly studioTitle = input('Engineering tools');
  readonly activeStudio = input('workspace');
  readonly localEdits = input(false);
  readonly snapshot = signal<Snapshot | null>(null);
  readonly error = signal('');
  readonly busy = signal(false);
  private defaults(): Record<WindowId, WindowState> {
    return {
      pcb: { x: 40, y: 40, minimized: false, maximized: false, closed: true, z: 4 },
      circuit: { x: 12, y: 14, minimized: false, maximized: false, closed: false, z: 1 },
      project: { x: 95, y: 80, minimized: false, maximized: false, closed: true, z: 2 },
      tools: { x: 0, y: 0, minimized: false, maximized: true, closed: true, z: 3 },
    };
  }
  readonly windows = signal<Record<WindowId, WindowState>>(this.defaults());
  readonly pcb = viewChild(PcbStudio);
  readonly circuit = viewChild(CircuitStudio);
  readonly ids: WindowId[] = ['circuit', 'project', 'tools', 'pcb'];
  name = '';
  private lastStudio = '';
  private readonly client = new StudioClient();
  private generation = 0;
  private stop?: () => void;
  constructor() {
    effect(() => {
      const id = this.projectId();
      untracked(() => void this.load(id));
    });
    effect(() => {
      const studio = this.activeStudio();
      const busy = this.busy();
      const snapshot = this.snapshot();
      untracked(() => {
        if (!snapshot) {
          this.lastStudio = studio;
          return;
        }
        if (studio === this.lastStudio || busy) return;
        this.lastStudio = studio;
        if (studio !== 'workspace') void this.update('tools', { closed: false, minimized: false });
      });
    });
    this.stop = this.client.watch(
      () => this.snapshot(),
      () => this.busy(),
      () => void this.refresh(),
      (error) => this.error.set(this.message(error)),
    );
  }
  ngOnDestroy() {
    this.generation++;
    this.stop?.();
  }
  async load(id: string) {
    const generation = ++this.generation;
    this.busy.set(true);
    this.error.set('');
    try {
      const next = await this.client.snapshot<Snapshot>(id);
      if (generation !== this.generation) return;
      const defaults = this.defaults();
      defaults.circuit.closed = this.activeStudio() !== 'workspace';
      this.windows.set(defaults);
      this.accept(next, true);
    } catch (error) {
      if (generation === this.generation) this.error.set(this.message(error));
    } finally {
      if (generation === this.generation) {
        this.busy.set(false);
        if (this.activeStudio() !== 'workspace' && !this.snapshot()?.workspace['nativeWindows'])
          void this.update('tools', { closed: false, minimized: false });
      }
    }
  }
  private accept(next: Snapshot, layout = false) {
    const edited = this.name !== this.snapshot()?.model.metadata?.name;
    this.snapshot.set(next);
    this.circuit()?.synchronizeWorkspace(next);
    this.pcb()?.synchronizeWorkspace(next);
    {
      const stored = next.workspace['nativeWindows'] as
        | Record<string, Partial<WindowState>>
        | undefined;
      const windows = { ...this.windows() };
      for (const id of this.ids) {
        const item = stored?.[id];
        if (!item) continue;
        windows[id] = {
          ...item,
          x: Number.isFinite(item.x) ? Math.max(0, Math.min(800, item.x!)) : windows[id].x,
          y: Number.isFinite(item.y) ? Math.max(0, Math.min(600, item.y!)) : windows[id].y,
          z: Number.isFinite(item.z) ? item.z! : windows[id].z,
          minimized: item.minimized === true,
          maximized: item.maximized === true,
          closed:
            item.closed === true &&
            !(id === 'circuit' && this.circuit()?.pendingParameters) &&
            !(id === 'tools' && this.localEdits()) &&
            !(id === 'pcb' && this.pcb()?.pending),
        };
      }
      this.windows.set(windows);
    }
    if (layout || !edited) this.name = next.model.metadata?.name ?? '';
  }
  async refresh() {
    const id = this.projectId();
    try {
      const next = await this.client.snapshot<Snapshot>(id);
      if (
        id === this.projectId() &&
        !this.busy() &&
        next.revision > (this.snapshot()?.revision ?? -1)
      ) {
        const previous = this.snapshot();
        this.accept(next);
        if (previous?.semantic_hash === next.semantic_hash)
          this.layoutChanged.emit({
            id: next.id,
            fromRevision: previous.revision,
            revision: next.revision,
          });
        else this.changed.emit(next.id);
      }
    } catch (error) {
      this.error.set(this.message(error));
    }
  }
  async projectChanged(id: string) {
    if (id !== this.projectId()) {
      this.changed.emit(id);
      return;
    }
    await this.refresh();
  }
  async rename() {
    await this.mutate('RenameProject', { name: this.name });
  }
  private async mutate(command: string, args: unknown) {
    const current = this.snapshot();
    if (!current || this.busy()) return false;
    if (this.localEdits()) {
      this.error.set('Save pending Studio edits before changing Workspace state.');
      return false;
    }
    if (command !== 'SetWorkspace' && (this.circuit()?.pendingParameters || this.pcb()?.pending)) {
      this.error.set('Apply Circuit Studio parameter edits before changing project metadata.');
      return false;
    }
    this.busy.set(true);
    this.error.set('');
    try {
      const next = await this.client.command<Snapshot>(current, command, args);
      if (this.projectId() !== current.id) return false;
      this.accept(next);
      if (command !== 'SetWorkspace') {
        await this.circuit()?.load(next.id);
        this.changed.emit(next.id);
      } else {
        this.layoutChanged.emit({
          id: next.id,
          fromRevision: current.revision,
          revision: next.revision,
        });
      }
      return true;
    } catch (error) {
      this.error.set(this.message(error));
      return false;
    } finally {
      if (this.projectId() === current.id) this.busy.set(false);
    }
  }
  async update(id: WindowId, patch: Partial<WindowState>) {
    if (this.busy()) return;
    if (patch.closed && id === 'pcb' && this.pcb()?.pending) {
      this.error.set('Save PCB mapping edits before closing.');
      return;
    }
    if (patch.closed && id === 'tools' && this.localEdits()) {
      this.error.set('Save pending Studio edits before closing.');
      return;
    }
    if (patch.closed && id === 'circuit' && this.circuit()?.pendingParameters) {
      this.error.set('Apply Circuit Studio parameter edits before closing.');
      return;
    }
    const previous = this.windows();
    const next = {
      ...previous,
      [id]: {
        ...previous[id],
        ...patch,
        z: Math.max(...Object.values(previous).map((w) => w.z)) + 1,
      },
    };
    this.windows.set(next);
    const project = this.projectId();
    if (
      !(await this.mutate('SetWorkspace', {
        workspace: {
          ...this.snapshot()?.workspace,
          nativeWindows: {
            ...((this.snapshot()?.workspace['nativeWindows'] as Record<string, unknown>) ?? {}),
            ...next,
          },
        },
      })) &&
      project === this.projectId()
    )
      this.windows.set(previous);
  }

  async arrange(mode: 'cascade' | 'minimize' | 'restore') {
    if (this.busy()) return;
    const previous = this.windows();
    const next = { ...previous };
    this.ids.forEach((id, index) => {
      next[id] = {
        ...previous[id],
        ...(mode === 'cascade'
          ? { x: 12 + index * 32, y: 14 + index * 32, maximized: false, minimized: false }
          : { minimized: mode === 'minimize' }),
      };
    });
    this.windows.set(next);
    const project = this.projectId();
    if (
      !(await this.mutate('SetWorkspace', {
        workspace: {
          ...this.snapshot()?.workspace,
          nativeWindows: {
            ...((this.snapshot()?.workspace['nativeWindows'] as Record<string, unknown>) ?? {}),
            ...next,
          },
        },
      })) &&
      project === this.projectId()
    )
      this.windows.set(previous);
  }
  async move(event: CdkDragEnd, id: WindowId) {
    const position = this.windows()[id];
    event.source.reset();
    await this.update(id, {
      x: Math.max(0, position.x + event.distance.x),
      y: Math.max(0, position.y + event.distance.y),
    });
  }
  message(error: unknown) {
    return error instanceof Error ? error.message : 'Workspace operation failed.';
  }
}
