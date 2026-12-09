import { DatePipe } from '@angular/common';
import {
  AfterViewInit,
  Component,
  ElementRef,
  HostListener,
  OnDestroy,
  effect,
  input,
  output,
  signal,
  untracked,
  viewChild,
} from '@angular/core';
import { FormsModule } from '@angular/forms';
import { basicSetup, EditorView } from 'codemirror';
import { completeFromList } from '@codemirror/autocomplete';
import { redo, undo } from '@codemirror/commands';
import { cpp, cppLanguage } from '@codemirror/lang-cpp';
import { json, jsonParseLinter } from '@codemirror/lang-json';
import { StreamLanguage } from '@codemirror/language';
import { properties } from '@codemirror/legacy-modes/mode/properties';
import { linter } from '@codemirror/lint';
import { openSearchPanel } from '@codemirror/search';
import { EditorState, type Extension } from '@codemirror/state';
import { oneDark } from '@codemirror/theme-one-dark';

type SourceFile = { path: string; content: string };
type Generated = {
  source_mode?: string;
  source_identity?: string;
  revision: string;
  topology: string;
  scenario: string;
  files: SourceFile[];
};
type History = { revision: number; saved_ms: number };
type Draft = { revision: number; saved_ms: number | null; files: SourceFile[]; history: History[] };
type LocalDraft = { revision: number; files: SourceFile[] };
type RevisionDiff = {
  base_revision: number;
  revision: number;
  files: { path: string; patch: string; change: string }[];
};
type FileAction = 'new' | 'rename' | 'delete';
type SourceMode = 'no-code' | 'hybrid' | 'expert';
export type SourceJob = {
  action: 'compile' | 'clean' | 'flash' | 'reset';
  source_mode: SourceMode;
  source_revision: number;
  confirmed: boolean;
};
type Diagnostic = {
  path: string;
  line: number;
  column: number | null;
  severity: string;
  message: string;
};
type BuildJob = {
  state: string;
  stage: string;
  log: string[];
  source_mode?: string;
  source_identity?: string;
  diagnostics?: Diagnostic[];
};

class IdeError extends Error {
  constructor(
    readonly status: number,
    message: string,
  ) {
    super(message);
  }
}

const firstSource = 'src/main.cpp';
const cppCompletions = completeFromList([
  'bool',
  'char',
  'class',
  'const',
  'constexpr',
  'double',
  'enum',
  'float',
  'inline',
  'int',
  'namespace',
  'nullptr',
  'private',
  'public',
  'return',
  'size_t',
  'static',
  'struct',
  'uint8_t',
  'uint16_t',
  'uint32_t',
  'void',
]);
const editorLayout = EditorView.theme({
  '&': { height: '100%' },
  '.cm-scroller': { overflow: 'auto' },
  '.cm-content': { fontFamily: 'var(--mono)', fontSize: '13px' },
});

@Component({
  selector: 'pa-code-workbench',
  imports: [DatePipe, FormsModule],
  templateUrl: './code-workbench.html',
  styleUrl: './code-workbench.css',
})
export class CodeWorkbench implements AfterViewInit, OnDestroy {
  readonly project = input.required<{ id?: string; name: string }>();
  readonly active = input.required<boolean>();
  readonly dark = input.required<boolean>();
  readonly compileAvailable = input.required<boolean>();
  readonly job = input.required<BuildJob | null>();
  readonly port = input.required<string | null>();
  readonly deviceId = input<string | null>(null);
  readonly sourceJob = output<SourceJob>();
  readonly sourceMode = signal<SourceMode>('no-code');
  sourceConfirmed = false;
  libraryName = '';
  libraryVersion = '';
  readonly saveProject = output<void>();
  readonly compile = output<void>();
  readonly clean = output<void>();
  readonly exportGenerated = output<void>();
  readonly openDeploy = output<void>();
  readonly openMonitor = output<void>();
  readonly editor = viewChild.required<ElementRef<HTMLElement>>('sourceEditor');
  readonly generated = signal<Generated | null>(null);
  readonly draft = signal<Draft | null>(null);
  readonly files = signal<SourceFile[]>([]);
  readonly tabs = signal<string[]>([]);
  readonly current = signal('');
  readonly dirty = signal(false);
  readonly saving = signal(false);
  readonly loading = signal(false);
  readonly generatedError = signal('');
  readonly draftError = signal('');
  readonly notice = signal('');
  readonly conflict = signal<Draft | null>(null);
  readonly fileAction = signal<FileAction | null>(null);
  readonly diff = signal<RevisionDiff | null>(null);
  filename = '';
  private readonly states = new Map<string, EditorState>();
  private backendProjectId: string | undefined;
  private generatedProject?: { id?: string; name: string };
  private generatedRequest = 0;
  private baseRevision = 0;
  private timer?: ReturnType<typeof setTimeout>;
  private view?: EditorView;
  private theme = false;

  constructor() {
    effect(() => {
      if (!this.active()) return;
      const project = this.project();
      const dark = this.dark();
      untracked(() => {
        if (this.generatedProject !== project) void this.refreshGenerated();
        if (project.id !== this.backendProjectId) void this.loadDraft(project.id);
        if (dark !== this.theme) {
          this.theme = dark;
          this.states.clear();
          this.showCurrent();
        }
      });
    });
  }

  ngAfterViewInit() {
    this.view = new EditorView({ parent: this.editor().nativeElement });
    this.showCurrent();
  }

  ngOnDestroy() {
    clearTimeout(this.timer);
    this.view?.destroy();
  }

  @HostListener('window:beforeunload', ['$event'])
  beforeUnload(event: BeforeUnloadEvent) {
    if (this.dirty()) event.preventDefault();
  }

  @HostListener('keydown', ['$event'])
  fileShortcut(event: KeyboardEvent) {
    if (this.writable && (event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
      event.preventDefault();
      event.stopPropagation();
      void this.saveDraft();
    }
  }

  get writable() {
    return this.current().startsWith('user/');
  }
  get displayName() {
    return this.current().split('/').at(-1) || 'Source editor';
  }
  get extensionExport() {
    return '/api/ide/draft/' + this.backendProjectId + '/export';
  }

  // async refreshGenerated() {
  //   const request = ++this.generatedRequest;
  //   const project = this.project();
  //   this.generatedProject = project;
  //   this.loading.set(true);
  //   this.generatedError.set('');
  //   try {
  //     const mode = this.sourceMode();
  //     const source =
  //       mode === 'no-code'
  //         ? await this.request<Generated>('generated', project)
  //         : await this.request<Generated>('source', {
  //             project,
  //             source_mode: mode,
  //             source_revision: this.draft()?.revision,
  //           });
  //     if (request !== this.generatedRequest) return;
  //     this.generated.set(source);
  //     if (!this.current() && source.files.length)
  //       this.openFile(
  //         source.files.find((file) => file.path === firstSource)?.path ?? source.files[0].path,
  //       );
  //     else if (!this.writable) this.showCurrent();
  //   } catch (error) {
  //     if (request !== this.generatedRequest) return;
  //     this.generated.set(null);
  //     if (!this.writable) {
  //       this.tabs.update((paths) => paths.filter((path) => path.startsWith('user/')));
  //       this.current.set(this.tabs()[0] ?? '');
  //       this.showCurrent();
  //     }
  //     this.generatedError.set(this.message(error));
  //   } finally {
  //     if (request === this.generatedRequest) this.loading.set(false);
  //   }
  // }

  async refreshGenerated() {
    const request = ++this.generatedRequest;
    const project = this.project();
  
    this.generatedProject = project;
    this.loading.set(true);
    this.generatedError.set('');
  
    try {
      // Validate the current project before generating firmware.
      const response = await fetch('/api/validate', {
        method: 'POST',
        headers: {
          'Content-Type': 'application/json',
        },
        body: JSON.stringify(project),
      });
  
      if (request !== this.generatedRequest) return;
  
      if (!response.ok) {
        throw new Error('Project validation request failed.');
      }
  
      const validation = await response.json();
  
      if (request !== this.generatedRequest) return;
  
      // An incomplete circuit is a valid editing state.
      if (validation.errors.length > 0) {
        this.generated.set(null);
  
        this.tabs.update((paths) =>
          paths.filter((path) => path.startsWith('user/')),
        );
  
        if (!this.writable) {
          this.current.set(this.tabs()[0] ?? '');
          this.showCurrent();
        }
  
        this.generatedError.set(
          'Firmware generation is unavailable until circuit validation passes.',
        );
  
        return;
      }
  
      const mode = this.sourceMode();
  
      const source =
        mode === 'no-code'
          ? await this.request<Generated>('generated', project)
          : await this.request<Generated>('source', {
              project,
              source_mode: mode,
              source_revision: this.draft()?.revision,
            });
  
      if (request !== this.generatedRequest) return;
  
      this.generated.set(source);
  
      if (!this.current() && source.files.length) {
        this.openFile(
          source.files.find((file) => file.path === firstSource)?.path
            ?? source.files[0].path,
        );
      } else if (!this.writable) {
        this.showCurrent();
      }
  
    } catch (error) {
      if (request !== this.generatedRequest) return;
  
      this.generated.set(null);
  
      if (!this.writable) {
        this.tabs.update((paths) =>
          paths.filter((path) => path.startsWith('user/')),
        );
  
        this.current.set(this.tabs()[0] ?? '');
        this.showCurrent();
      }
  
      this.generatedError.set(this.message(error));
  
    } finally {
      if (request === this.generatedRequest) {
        this.loading.set(false);
      }
    }
  }

  private async loadDraft(id: string | undefined) {
    if (this.dirty() && !this.saving() && !this.conflict()) void this.saveDraft();
    clearTimeout(this.timer);
    this.backendProjectId = id;
    const savedMode = id ? localStorage.getItem('paos-source-mode-' + id) : null;
    this.sourceMode.set(savedMode === 'hybrid' || savedMode === 'expert' ? savedMode : 'no-code');
    this.sourceConfirmed = false;
    this.fileAction.set(null);
    this.diff.set(null);
    this.draft.set(null);
    this.files.set([]);
    this.dirty.set(false);
    this.conflict.set(null);
    this.notice.set('');
    this.draftError.set('');
    this.saving.set(false);
    this.clearUserTabs();
    this.showCurrent();
    if (!id) return;
    try {
      const server = await this.request<Draft>('draft/' + id);
      if (this.backendProjectId !== id) return;
      this.draft.set(server);
      if (this.sourceMode() !== 'no-code') void this.refreshGenerated();
      this.baseRevision = server.revision;
      const local = this.readCache(id);
      if (local && JSON.stringify(local.files) !== JSON.stringify(server.files)) {
        this.files.set(local.files);
        this.dirty.set(true);
        this.baseRevision = local.revision;
        if (local.revision !== server.revision) this.conflict.set(server);
        else this.scheduleSave();
      } else {
        this.files.set(server.files);
        this.removeCache(id);
      }
    } catch (error) {
      if (this.backendProjectId === id) this.draftError.set(this.message(error));
    }
  }

  openFile(path: string) {
    if (!this.tabs().includes(path)) this.tabs.update((tabs) => [...tabs, path]);
    this.current.set(path);
    this.fileAction.set(null);
    this.showCurrent();
  }

  closeFile(path: string) {
    const index = this.tabs().indexOf(path);
    this.tabs.update((tabs) => tabs.filter((tab) => tab !== path));
    if (path !== this.current()) return;
    this.current.set(this.tabs()[Math.min(index, this.tabs().length - 1)] ?? '');
    this.fileAction.set(null);
    this.showCurrent();
  }

  private showCurrent() {
    if (!this.view) return;
    const path = this.current();
    const file = (this.writable ? this.files() : this.generated()?.files)?.find(
      (candidate) => candidate.path === path,
    );
    const previous = this.states.get(path);
    if (file && previous?.doc.toString() === file.content) {
      this.view.setState(previous);
      return;
    }
    const extension: Extension = this.language(path);
    const readOnly = !this.writable;
    const state = EditorState.create({
      doc: file?.content ?? '',
      extensions: [
        basicSetup,
        editorLayout,
        extension,
        this.theme ? oneDark : [],
        EditorState.readOnly.of(readOnly),
        EditorView.contentAttributes.of({
          'aria-label': path || 'Source editor',
          'aria-readonly': String(readOnly),
        }),
        EditorView.updateListener.of((update) => {
          if (!update.docChanged || readOnly) return;
          this.states.set(path, update.state);
          const content = update.state.doc.toString();
          this.editFiles(
            this.files().map((item) => (item.path === path ? { ...item, content } : item)),
          );
        }),
      ],
    });
    if (file) this.states.set(path, state);
    this.view.setState(state);
  }

  private language(path: string): Extension {
    if (path.endsWith('.json')) return [json(), linter(jsonParseLinter())];
    if (path.endsWith('.ini')) return StreamLanguage.define(properties);
    return [cpp(), cppLanguage.data.of({ autocomplete: cppCompletions })];
  }

  findText() {
    if (this.view) openSearchPanel(this.view);
  }
  undoEdit() {
    if (this.view && this.writable) undo(this.view);
  }
  redoEdit() {
    if (this.view && this.writable) redo(this.view);
  }

  startFileAction(action: FileAction) {
    this.filename = action === 'new' ? '' : this.displayName;
    this.draftError.set('');
    this.fileAction.set(action);
  }

  finishFileAction() {
    const action = this.fileAction();
    if (!action) return;
    const previous = this.current();
    if (action === 'delete') {
      this.closeFile(previous);
      this.states.delete(previous);
      this.editFiles(this.files().filter((file) => file.path !== previous));
    } else {
      const name = this.filename.trim();
      if (!/^[A-Za-z0-9][A-Za-z0-9_.-]{0,63}\.(?:c|cc|cpp|h|hpp|ini|json)$/.test(name)) {
        this.draftError.set('Enter a file name ending in .c, .cc, .cpp, .h, .hpp, .ini or .json.');
        return;
      }
      const next = 'user/' + name;
      if (this.files().some((file) => file.path.toLowerCase() === next.toLowerCase())) {
        this.draftError.set('That file name already exists.');
        return;
      }
      if (action === 'new') this.editFiles([...this.files(), { path: next, content: '' }]);
      else {
        this.states.delete(previous);
        this.tabs.update((paths) => paths.map((path) => (path === previous ? next : path)));
        this.editFiles(
          this.files().map((file) => (file.path === previous ? { ...file, path: next } : file)),
        );
      }
      this.openFile(next);
    }
    this.fileAction.set(null);
  }

  setSourceMode(mode: SourceMode) {
    this.sourceMode.set(mode);
    this.sourceConfirmed = false;
    if (this.backendProjectId)
      localStorage.setItem('paos-source-mode-' + this.backendProjectId, mode);
    void this.refreshGenerated();
  }
  async addScaffold() {
    if (this.sourceMode() === 'no-code') return;
    try {
      const file = await this.request<SourceFile>('scaffold', { mode: this.sourceMode() });
      if (this.files().some((existing) => existing.path === file.path)) {
        this.openFile(file.path);
        return;
      }
      this.editFiles([...this.files(), file]);
      this.openFile(file.path);
      await this.saveDraft();
      await this.refreshGenerated();
    } catch (error) {
      this.draftError.set(this.message(error));
    }
  }
  get libraries(): { name: string; version: string }[] {
    try {
      const raw = JSON.parse(
        this.files().find((f) => f.path === 'user/dependencies.json')?.content ??
          '{"libraries":[]}',
      ).libraries;
      return Array.isArray(raw)
        ? raw.filter((item) => typeof item?.name === 'string' && typeof item?.version === 'string')
        : [];
    } catch {
      return [];
    }
  }
  setLibrary(remove?: string) {
    const libraries = this.libraries.filter(
      (item) => item.name !== (remove ?? this.libraryName.trim()),
    );
    if (!remove) {
      if (
        !/^[A-Za-z0-9_-]+\/[A-Za-z0-9_][A-Za-z0-9_. -]{0,79}$/.test(this.libraryName.trim()) ||
        !/^\d+\.\d+\.\d+(?:-[A-Za-z0-9.-]+)?$/.test(this.libraryVersion.trim())
      ) {
        this.draftError.set('Enter owner/library and an exact semantic version.');
        return;
      }
      libraries.push({ name: this.libraryName.trim(), version: this.libraryVersion.trim() });
    }
    const file = {
      path: 'user/dependencies.json',
      content: JSON.stringify({ libraries }, null, 2) + '\n',
    };
    this.editFiles([...this.files().filter((f) => f.path !== file.path), file]);
    this.sourceConfirmed = false;
    if (this.current() === file.path) {
      this.states.delete(file.path);
      this.showCurrent();
    }
    this.libraryName = '';
    this.libraryVersion = '';
  }
  async runSource(action: SourceJob['action']) {
    if (this.sourceMode() === 'no-code') return;
    if (this.dirty()) await this.saveDraft();
    if (this.dirty() || this.saving() || this.conflict() || !this.draft()?.revision) return;
    this.sourceJob.emit({
      action,
      source_mode: this.sourceMode(),
      source_revision: this.draft()!.revision,
      confirmed: this.sourceConfirmed,
    });
    this.sourceConfirmed = false;
  }
  async exportSourceBuild() {
    if (this.sourceMode() === 'no-code') {
      this.exportGenerated.emit();
      return;
    }
    try {
      const response = await fetch('/api/ide/source/export', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          project: this.project(),
          source_mode: this.sourceMode(),
          source_revision: this.draft()?.revision,
        }),
      });
      if (!response.ok) throw new Error((await response.json()).error);
      const url = URL.createObjectURL(await response.blob());
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = 'pa-os-user-firmware.zip';
      anchor.click();
      setTimeout(() => URL.revokeObjectURL(url), 1000);
    } catch (error) {
      this.draftError.set(this.message(error));
    }
  }
  openDiagnostic(item: Diagnostic) {
    let path = item.path.replace(/^.*?(src\/)/, '$1');
    if (path.startsWith('src/user/')) path = path.slice(4);
    if (path === 'src/main.cpp' && this.sourceMode() === 'expert') path = 'user/main.cpp';
    if (![...this.files(), ...(this.generated()?.files ?? [])].some((file) => file.path === path))
      return;
    this.openFile(path);
    if (this.view) {
      const line = this.view.state.doc.line(
        Math.min(this.view.state.doc.lines, Math.max(1, item.line)),
      );
      const position = Math.min(line.to, line.from + Math.max(0, (item.column ?? 1) - 1));
      this.view.dispatch({
        selection: { anchor: position },
        effects: EditorView.scrollIntoView(position, { y: 'center' }),
      });
      this.view.focus();
    }
  }
  private editFiles(files: SourceFile[]) {
    this.files.set(files);
    this.dirty.set(true);
    this.sourceConfirmed = false;
    this.notice.set('');
    if (this.backendProjectId) this.cache(this.backendProjectId, this.baseRevision, files);
    this.scheduleSave();
  }

  private scheduleSave() {
    clearTimeout(this.timer);
    if (!this.conflict()) this.timer = setTimeout(() => void this.saveDraft(), 850);
  }

  async saveDraft() {
    const id = this.backendProjectId;
    if (!id || !this.dirty() || this.saving() || this.conflict()) return;
    clearTimeout(this.timer);
    this.saving.set(true);
    this.draftError.set('');
    const revision = this.baseRevision;
    const files = this.files();
    try {
      const saved = await this.request<Draft>('draft/' + id, {
        expected_revision: revision,
        files,
      });
      const cache = this.readCache(id);
      if (cache?.revision === revision) {
        if (JSON.stringify(cache.files) === JSON.stringify(files)) this.removeCache(id);
        else this.cache(id, saved.revision, cache.files);
      }
      if (this.backendProjectId !== id) return;
      this.draft.set(saved);
      this.baseRevision = saved.revision;
      this.dirty.set(this.files() !== files);
      if (this.dirty()) this.scheduleSave();
    } catch (error) {
      if (this.backendProjectId !== id) return;
      this.draftError.set(this.message(error));
      if (error instanceof IdeError && error.status === 409) {
        try {
          const latest = await this.request<Draft>('draft/' + id);
          if (this.backendProjectId === id) this.conflict.set(latest);
        } catch {
          /* Keep the local files and allow a retry. */
        }
      }
    } finally {
      if (this.backendProjectId === id) this.saving.set(false);
    }
  }

  resolveConflict(keepLocal: boolean) {
    const latest = this.conflict();
    const id = this.backendProjectId;
    if (!latest || !id) return;
    this.conflict.set(null);
    this.draft.set(latest);
    this.baseRevision = latest.revision;
    this.draftError.set('');
    if (keepLocal) {
      this.cache(id, latest.revision, this.files());
      void this.saveDraft();
    } else {
      this.files.set(latest.files);
      this.dirty.set(false);
      this.removeCache(id);
      this.clearUserTabs();
      this.showCurrent();
    }
  }

  async previewRevision(revision: number) {
    const id = this.backendProjectId;
    if (!id || this.dirty() || this.saving()) return;
    try {
      const snapshot = await this.request<Draft>('draft/' + id + '/' + revision);
      if (this.backendProjectId !== id || this.dirty()) return;
      this.files.set(snapshot.files);
      this.dirty.set(true);
      this.diff.set(null);
      this.cache(id, this.baseRevision, snapshot.files);
      this.clearUserTabs();
      this.showCurrent();
      this.notice.set(
        `Revision ${revision} is loaded. Save extensions to make it the current draft.`,
      );
    } catch (error) {
      this.draftError.set(this.message(error));
    }
  }

  async inspectRevision(revision: number) {
    const id = this.backendProjectId;
    if (!id || this.dirty() || this.saving()) return;
    try {
      const diff = await this.request<RevisionDiff>('draft/' + id + '/' + revision + '/diff');
      if (this.backendProjectId === id && !this.dirty()) this.diff.set(diff);
    } catch (error) {
      this.draftError.set(this.message(error));
    }
  }

  private clearUserTabs() {
    for (const path of this.states.keys()) if (path.startsWith('user/')) this.states.delete(path);
    this.tabs.update((paths) => paths.filter((path) => !path.startsWith('user/')));
    if (this.writable) this.current.set(this.tabs()[0] ?? '');
  }

  private readCache(id: string): LocalDraft | null {
    try {
      return JSON.parse(sessionStorage.getItem('paos-ide-' + id) ?? 'null');
    } catch {
      return null;
    }
  }

  private cache(id: string, revision: number, files: SourceFile[]) {
    try {
      sessionStorage.setItem('paos-ide-' + id, JSON.stringify({ revision, files }));
    } catch {
      this.notice.set(
        'Browser draft recovery is unavailable. Save extensions before leaving this page.',
      );
    }
  }

  private removeCache(id: string) {
    try {
      sessionStorage.removeItem('paos-ide-' + id);
    } catch {
      /* The saved workspace revision persists on disk. */
    }
  }

  private async request<T>(path: string, data?: unknown): Promise<T> {
    const response = await fetch(
      '/api/ide/' + path,
      data === undefined
        ? undefined
        : {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data),
          },
    );
    if (!response.ok) {
      const result = await response.json().catch(() => null);
      throw new IdeError(response.status, result?.error || 'The local IDE request failed.');
    }
    return response.json();
  }

  private message(error: unknown) {
    return error instanceof Error ? error.message : 'The local IDE request failed.';
  }
}
