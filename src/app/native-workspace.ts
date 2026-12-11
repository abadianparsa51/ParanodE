import { AssemblySnapshot, AssemblyStudio } from './assembly-studio';
import { CircuitBoard, Folder, LucideAngularModule, Cpu } from 'lucide-angular';
import { PcbStudio } from './pcb-studio';
import {
  Component,
  ElementRef,
  Injector,
  afterNextRender,
  inject,
  computed,
  OnDestroy,
  TemplateRef,
  effect,
  input,
  output,
  signal,
  viewChild,
  untracked,
} from '@angular/core';
import { DatePipe, NgTemplateOutlet } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { CdkDrag, CdkDragHandle, CdkDragEnd } from '@angular/cdk/drag-drop';
import { CircuitStudio } from './circuit-studio';
import { ProjectRevision, StudioClient } from './studio-sdk';
type Studio = { id: string; name: string; icon: typeof Cpu; description: string };
type WorkspaceNotice = {
  id: number;
  projectId: string;
  revision: number | null;
  message: string;
  kind: 'Error' | 'Status';
  at: number;
};
type WindowMode = 'cascade' | 'minimize' | 'restore' | 'tile' | 'close';
type Tile = { column: number; row: number; columns: number; rows: number };
type WindowState = {
  x: number;
  y: number;
  minimized: boolean;
  maximized: boolean;
  closed: boolean;
  z: number;
  width?: number;
  height?: number;
  tile?: Tile;
};
type Snapshot = AssemblySnapshot & {
  model: {
    metadata: { name?: string };
    hardware: { board: string; components: { id: string; profile: string }[] };
  };
  workspace: Record<string, unknown>;
};
@Component({
  selector: 'pa-native-workspace',
  standalone: true,
  imports: [AssemblyStudio, PcbStudio, NgTemplateOutlet, DatePipe, FormsModule, CdkDrag, CdkDragHandle, CircuitStudio, LucideAngularModule],
  templateUrl: './native-workspace.html',
  styleUrl: './native-workspace.css',
})
export class NativeWorkspace implements OnDestroy {
  readonly projectId = input.required<string>();
  readonly changed = output<string>();
  readonly layoutChanged = output<{ id: string; fromRevision: number; revision: number }>();
  readonly studioTemplate = input<TemplateRef<unknown>>();
  readonly actionsTemplate = input<TemplateRef<unknown>>();
  readonly studios = input<Studio[]>([]);
  readonly projectName = input('');
  readonly connectionError = input('');
  readonly operationError = input('');
  readonly operationStatus = input('');
  readonly noticesOpen = signal(false);
  readonly noticeButton = viewChild<ElementRef<HTMLButtonElement>>('noticeButton');
  readonly noticeClose = viewChild<ElementRef<HTMLButtonElement>>('noticeClose');
  private readonly notices = signal<WorkspaceNotice[]>([]);
  readonly visibleNotices = computed(() => {
    const id = this.projectId();
    return this.notices().filter((notice) => !notice.projectId || notice.projectId === id);
  });
  private noticeSequence = 0;
  readonly studioOpened = output<string>();
  readonly reconnect = output<void>();
  readonly launcherOpen = signal(false);
  readonly launcherSearch = signal('');
  readonly launcherInput = viewChild<ElementRef<HTMLInputElement>>('launcherInput');
  readonly launcherButton = viewChild<ElementRef<HTMLButtonElement>>('launcherButton');
  readonly matchingStudios = computed(() => {
    const terms = this.launcherSearch().toLowerCase().trim().split(/\s+/);
    return this.definitions().filter((studio) => {
      const label = `${studio.name} ${studio.description}`.toLowerCase();
      return terms.every((term) => label.includes(term));
    });
  });
  private readonly injector = inject(Injector);
  private readonly host = inject<ElementRef<HTMLElement>>(ElementRef);
  private launcherTrigger?: HTMLElement;
  readonly definitions = computed<Studio[]>(() => [
    ...this.studios().filter((studio) => studio.id !== 'workspace'),
    { id: 'pcb', name: 'PCB Studio', icon: CircuitBoard, description: 'Edit the native KiCad board.' },
    { id: 'project', name: 'Project model', icon: Folder, description: 'Inspect the canonical UPM project.' },
  ]);
  readonly rail = computed(() =>
    this.definitions().filter((studio) =>
      ['boards', 'wiring', 'scenario', 'display', 'gps', 'modules', 'breadboard', 'circuit', 'pcb', 'project'].includes(studio.id),
    ),
  );
  private readonly compactViewport = matchMedia('(max-width: 650px)');
  readonly compact = signal(this.compactViewport.matches);
  private readonly syncCompact = (event: MediaQueryListEvent) => this.compact.set(event.matches);
  readonly activeStudio = input('workspace');
  readonly localEdits = input(false);
  readonly snapshot = signal<Snapshot | null>(null);
  readonly error = signal('');
  readonly busy = signal(false);
  readonly windows = signal<Record<string, WindowState>>({});
  readonly foreground = computed(() => {
    let top: [string, WindowState] | undefined;
    for (const entry of Object.entries(this.windows())) {
      const [, state] = entry;
      if (!state.closed && !state.minimized && (!top || state.z > top[1].z)) top = entry;
    }
    return top?.[0];
  });
  readonly pcb = viewChild(PcbStudio);
  readonly circuit = viewChild(CircuitStudio);

  private defaultWindow(id: string): WindowState {
    const visible = Object.values(this.windows()).filter((window) => !window.closed && !window.minimized);
    const offset = (visible.length % 6) * 24;
    return {
      x: id === 'project' ? 95 : 12 + offset,
      y: id === 'project' ? 80 : 14 + offset,
      minimized: false,
      maximized: false,
      closed: true,
      z: 0,
    };
  }
  name = '';
  private resizing?: {
    id: string;
    start: { x: number; y: number; width: number; height: number };
    bounds: { width: number; height: number };
    previous: Record<string, WindowState>;
  };
  private lastStudio = '';
  private readonly client = new StudioClient();
  private generation = 0;
  private stop?: () => void;
  constructor() {
    this.compactViewport.addEventListener('change', this.syncCompact);
    effect(() => {
      const id = this.projectId();
      untracked(() => void this.load(id));
    });
    effect(() => {
      const studio = this.activeStudio();
      const snapshot = this.snapshot();
      untracked(() => {
        if (!snapshot || snapshot.id !== this.projectId() || studio === this.lastStudio) return;
        this.lastStudio = studio;
        const id = studio === 'workspace' ? 'circuit' : studio;
        if (!this.windows()[id] || studio !== 'workspace') this.showWindow(id);
      });
    });
    effect(() => this.recordNotice(this.operationError(), 'Error'));
    effect(() => this.recordNotice(this.operationStatus(), 'Status'));
    effect(() => this.recordNotice(this.error(), 'Error'));
    this.stop = this.client.watch(
      () => this.snapshot(),
      () => this.busy(),
      () => void this.refresh(),
      (error) => this.error.set(this.message(error)),
    );
  }
  ngOnDestroy() {
    this.compactViewport.removeEventListener('change', this.syncCompact);
    this.generation++;
    this.stop?.();
  }
  async load(id: string) {
    const generation = ++this.generation;
    if (this.snapshot()?.id !== id) {
      this.lastStudio = '';
      this.snapshot.set(null);
      this.windows.set({});
    }
    this.busy.set(!!id);
    this.error.set('');
    this.resizing = undefined;
    if (!id) return;
    try {
      const next = await this.client.snapshot<Snapshot>(id);
      if (generation !== this.generation) return;
      this.accept(next, true);
    } catch (error) {
      if (generation === this.generation) this.error.set(this.message(error));
    } finally {
      if (generation === this.generation) this.busy.set(false);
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
      for (const { id } of this.definitions()) {
        const item = stored?.[id];
        if (!item) continue;
        const initial = windows[id] ?? this.defaultWindow(id);
        windows[id] = {
          ...initial,
          tile: this.validTile(item.tile) ? item.tile : undefined,
          width: Number.isSafeInteger(item.width) && item.width! > 0 ? item.width : undefined,
          height: Number.isSafeInteger(item.height) && item.height! > 0 ? item.height : undefined,
          x: Number.isFinite(item.x) ? Math.max(0, item.x!) : initial.x,
          y: Number.isFinite(item.y) ? Math.max(0, item.y!) : initial.y,
          z: Number.isFinite(item.z) ? item.z! : initial.z,
          minimized: item.minimized === true,
          maximized: item.maximized === true,
          closed:
            item.closed === true &&
            !(id === 'circuit' && this.circuit()?.pendingParameters) &&
            !(this.isAngularStudio(id) && this.localEdits()) &&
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
  private validTile(tile: Tile | undefined): tile is Tile {
    return !!tile &&
      [tile.columns, tile.rows, tile.column, tile.row].every(Number.isInteger) &&
      tile.column >= 0 && tile.column < tile.columns && tile.row >= 0 && tile.row < tile.rows;
  }

  private isAngularStudio(id: string) {
    return id !== 'pcb' && id !== 'circuit' && id !== 'project';
  }

  private showWindow(id: string) {
    const current = this.windows();
    const previous = current[id] ?? this.defaultWindow(id);
    this.windows.set({
      ...current,
      [id]: { ...previous, closed: false, minimized: false, z: this.nextZ(current) },
    });
  }

  private recordNotice(message: string, kind: WorkspaceNotice['kind']) {
    if (!message) return;
    untracked(() => {
      const projectId = this.projectId();
      const last = this.notices()[0];
      if (last?.projectId === projectId && last.kind === kind && last.message === message) return;
      const snapshot = this.snapshot();
      const revision = snapshot?.id === projectId ? snapshot.revision : null;
      const notice = { id: ++this.noticeSequence, projectId, revision, message, kind, at: Date.now() };
      this.notices.update((items) => [notice, ...items.slice(0, 99)]);
    });
  }

  toggleNotices() {
    if (this.noticesOpen()) {
      this.closeNotices();
      return;
    }
    this.closeLauncher();
    this.noticesOpen.set(true);
    afterNextRender(() => this.noticeClose()?.nativeElement.focus(), { injector: this.injector });
  }

  closeNotices() {
    this.noticesOpen.set(false);
    this.noticeButton()?.nativeElement.focus();
  }

  clearNotices() {
    this.noticeClose()?.nativeElement.focus();
    const id = this.projectId();
    this.notices.update((items) => items.filter((notice) => notice.projectId && notice.projectId !== id));
  }

  toggleLauncher(trigger?: HTMLElement) {
    if (this.launcherOpen()) {
      this.closeLauncher();
      return;
    }
    this.noticesOpen.set(false);
    this.launcherTrigger = trigger ?? this.launcherButton()?.nativeElement;
    this.launcherSearch.set('');
    this.launcherOpen.set(true);
    afterNextRender(() => this.launcherInput()?.nativeElement.focus(), { injector: this.injector });
  }

  closeLauncher() {
    this.launcherOpen.set(false);
    this.launcherTrigger?.focus();
    this.launcherTrigger = undefined;
  }

  launchFirst(event: Event) {
    event.preventDefault();
    const [studio] = this.matchingStudios();
    if (studio && this.snapshot() && !this.busy()) void this.open(studio.id);
  }

  keyboard(event: KeyboardEvent) {
    const target = event.target as HTMLElement | null;
    if (event.defaultPrevented || target?.closest('[contenteditable], .native-viewport')) return;
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 'k') {
      event.preventDefault();
      this.toggleLauncher(target ?? undefined);
      return;
    }
    if (!this.compact() && (event.ctrlKey || event.metaKey) && event.key === '1' && target) {
      const active = target.closest<HTMLElement>('.studio-window');
      const id = active?.querySelector<HTMLElement>('[data-window-title]')?.dataset['windowTitle'];
      if (id && this.windows()[id] && !this.windows()[id].closed && !this.windows()[id].minimized) {
        event.preventDefault();
        void this.update(id, { maximized: !this.windows()[id].maximized, tile: undefined });
      }
      return;
    }
    if (event.key === 'Escape' && this.launcherOpen()) {
      event.preventDefault();
      this.closeLauncher();
      return;
    }
    if (!event.altKey || !event.shiftKey || this.launcherOpen() || this.busy()) return;
    if (event.key !== 'PageUp' && event.key !== 'PageDown') return;
    const windows = this.windows();
    const visible = this.definitions().filter(({ id }) => windows[id] && !windows[id].closed && !windows[id].minimized);
    if (!visible.length) return;
    const activeIndex = visible.findIndex(({ id }) => id === this.foreground());
    const step = event.key === 'PageDown' ? 1 : -1;
    const next = visible[(activeIndex + step + visible.length) % visible.length];
    event.preventDefault();
    this.focus(next.id);
    this.focusTitle(next.id);
  }

  private focusTitle(id: string) {
    afterNextRender(() => {
      const titles = this.host.nativeElement.querySelectorAll<HTMLElement>('[data-window-title]');
      Array.from(titles).find((title) => title.dataset['windowTitle'] === id)?.focus();
    }, { injector: this.injector });
  }

  async open(id: string) {
    if (this.busy() || !this.snapshot()) return;
    const trigger = this.launcherTrigger;
    this.launcherOpen.set(false);
    this.launcherTrigger = undefined;
    this.studioOpened.emit(id);
    await this.update(id, { closed: false, minimized: false });
    if (this.foreground() === id) this.focusTitle(id);
    else trigger?.focus();
    if (this.activeStudio() === id) this.lastStudio = id;
  }

  private nextZ(windows: Record<string, WindowState>) {
    return Math.max(0, ...Object.values(windows).map((window) => window.z)) + 1;
  }

  focus(id: string) {
    const windows = this.windows();
    if (!windows[id] || this.foreground() === id) return;
    const z = this.nextZ(windows);
    this.windows.set({ ...windows, [id]: { ...windows[id], z } });
  }

  private closeError(id: string) {
    if (id === 'pcb' && this.pcb()?.pending) return 'Save PCB mapping edits before closing.';
    if (id === 'circuit' && this.circuit()?.pendingParameters)
      return 'Apply Circuit Studio parameter edits before closing.';
    if (this.isAngularStudio(id) && this.localEdits())
      return 'Save pending Studio edits before closing.';
    return '';
  }

  async update(id: string, patch: Partial<WindowState>) {
    if (this.busy()) return;
    const error = patch.closed && this.closeError(id);
    if (error) {
      this.error.set(error);
      return;
    }
    const previous = this.windows();
    const next = {
      ...previous,
      [id]: { ...(previous[id] ?? this.defaultWindow(id)), ...patch, z: this.nextZ(previous) },
    };
    await this.persistWindows(previous, next);
    const current = this.windows()[id];
    if ((patch.closed && current?.closed) || (patch.minimized && current?.minimized)) {
      const foreground = this.foreground();
      if (foreground) this.focusTitle(foreground);
      else this.launcherButton()?.nativeElement.focus();
    }
  }

  async arrange(mode: WindowMode) {
    if (this.busy()) return;
    const previous = this.windows();
    const ids = Object.keys(previous).filter((id) => !previous[id].closed);
    const error = mode === 'close' && ids.map((id) => this.closeError(id)).find(Boolean);
    if (error) {
      this.error.set(error);
      return;
    }
    const next = { ...previous };
    const visible = ids.filter((id) => !previous[id].minimized);
    const arranged = mode === 'tile' || mode === 'cascade' ? visible : ids;
    const columns = Math.ceil(Math.sqrt(visible.length));
    const rows = Math.ceil(visible.length / columns);
    arranged.forEach((id, index) => {
      const state = previous[id];
      if (mode === 'tile')
        next[id] = { ...state, maximized: false, tile: { column: index % columns, row: Math.floor(index / columns), columns, rows } };
      else if (mode === 'cascade')
        next[id] = { ...state, x: 12 + index * 32, y: 14 + index * 32, maximized: false, tile: undefined, width: undefined, height: undefined };
      else if (mode === 'close') next[id] = { ...state, closed: true };
      else next[id] = { ...state, minimized: mode === 'minimize' };
    });
    if (arranged.length) await this.persistWindows(previous, next);
  }

  private async persistWindows(previous: Record<string, WindowState>, next: Record<string, WindowState>) {
    this.error.set('');
    this.windows.set(next);
    if (this.localEdits() || !this.snapshot()) return;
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

  startResize(event: PointerEvent, id: string) {
    if (this.busy() || event.button !== 0 || !event.isPrimary) return;
    const handle = event.currentTarget as HTMLElement;
    const panel = handle.parentElement!;
    const desktop = panel.parentElement!.getBoundingClientRect();
    const viewport = panel.getBoundingClientRect();
    handle.setPointerCapture(event.pointerId);
    this.resizing = {
      id,
      start: { x: event.clientX, y: event.clientY, width: viewport.width, height: viewport.height },
      bounds: { width: desktop.right - viewport.left, height: desktop.bottom - viewport.top },
      previous: this.windows(),
    };
  }

  resize(event: PointerEvent) {
    const operation = this.resizing;
    if (!operation || !event.isPrimary) return;
    const { id, start, bounds } = operation;
    const width = Math.round(Math.min(bounds.width, Math.max(320, start.width + event.clientX - start.x)));
    const height = Math.round(Math.min(bounds.height, Math.max(190, start.height + event.clientY - start.y)));
    const state = this.windows()[id];
    if ((state.width ?? start.width) === width && (state.height ?? start.height) === height) return;
    this.windows.update((current) => ({ ...current, [id]: { ...current[id], width, height } }));
  }

  finishResize(event: PointerEvent) {
    const operation = this.resizing;
    if (!operation || !event.isPrimary) return;
    this.resizing = undefined;
    if (event.type !== 'pointerup') {
      this.windows.set(operation.previous);
    } else if (this.windows() !== operation.previous) {
      void this.persistWindows(operation.previous, this.windows());
    }
  }

  async move(event: CdkDragEnd, id: string) {
    const element = event.source.element.nativeElement;
    event.source.reset();
    await this.update(id, {
      x: Math.max(0, element.offsetLeft + event.distance.x),
      y: Math.max(0, element.offsetTop + event.distance.y),
    });
  }
  message(error: unknown) {
    return error instanceof Error ? error.message : 'Workspace operation failed.';
  }
}
