import { NativeWorkspace } from './native-workspace';
import { CircuitStudio } from './circuit-studio';
import { defaultPreferences } from './preferences';
import type { WorkspacePreferences } from './preferences';
import { GpsReplay, GpsReplayData } from './gps-replay';
import {
  Component,
  ElementRef,
  HostListener,
  Injector,
  OnDestroy,
  OnInit,
  afterNextRender,
  computed,
  inject,
  signal,
  viewChild,
} from '@angular/core';
import { DatePipe } from '@angular/common';
import { FormsModule } from '@angular/forms';
import { Title } from '@angular/platform-browser';
import {
  CdkDrag,
  CdkDragDrop,
  CdkDragEnd,
  CdkDragHandle,
  CdkDropList,
  moveItemInArray,
} from '@angular/cdk/drag-drop';
import {
  Actuator,
  Block,
  Composer,
  RuleComposer,
  Sensor,
  acceptsStageBlock,
  blockType,
  comparison,
  dragBlock,
  firstComparison,
  readBlock,
  releaseOptions,
} from './rule-composer';
import type { RuleStage, ScenarioStage } from './rule-composer';
import { SystemManager } from './system-manager';
import { CodeWorkbench } from './code-workbench';
import type { SourceJob } from './code-workbench';
import { DisplayDesigner } from './display-designer';
import type { DisplayDesign } from './display-designer';
import {
  Activity,
  ArrowDownToLine,
  ArrowLeft,
  ArrowRight,
  AudioLines,
  BookOpen,
  Cable,
  Camera,
  Check,
  ChevronDown,
  ChevronRight,
  CircleAlert,
  CircuitBoard,
  Cpu,
  Folder,
  FolderOpen,
  GitBranch,
  LayoutGrid,
  Menu,
  Move3d,
  Plus,
  Radar,
  RefreshCw,
  RotateCw,
  ScanLine,
  Search,
  Shield,
  SlidersHorizontal,
  SquareTerminal,
  Trash2,
  Upload,
  Usb,
  Workflow,
  X,
  Zap,
  Rocket,
  Boxes,
  Moon,
  Sun,
  LucideAngularModule,
} from 'lucide-angular';

type Rule = {
  uid?: string;
  enabled?: boolean;
  source: string;
  op: string;
  threshold: number;
  target: string;
  value: number;
  holdMs: number;
  composer?: Composer;
};
type Layout = {
  modules: Record<string, { x: number; y: number; side?: 'left' | 'right' }>;
  boardRotation?: 0 | 180;
};
type PackageLock = {
  board: { id: string; sha256: string };
  modules: Record<string, { version: string; sha256: string }>;
};
type EngineeringComponent = {
  id: string;
  profile: string;
  parameters?: Record<string, unknown>;
};
type Project = {
  schema: number;
  id?: string;
  updated?: number;
  expected_revision?: number;
  name: string;
  board: string;
  modules: string[];

  engineeringComponents?: EngineeringComponent[];

  wiring: Partial<Record<string, number>>;
  confirmations: string[];
  rules: Rule[];
  interval: number;
  disconnected?: string[];
  packageLock?: PackageLock | null;
  powerLimits?: Record<string, number>;
  layout?: Layout;
  calibration?: Record<string, number>;
  hardwareSettings?: Record<string, Record<string, number>>;
  displayDesigns?: Record<string, DisplayDesign>;
};
type Board = {
  id: string;
  name: string;
  description: string;
  chip: string;
  tag: string;
  usb: string;
  flash: string;
  psram: string;
  pins: Record<string, string | string[]>;
  camera?: boolean;
  native?: boolean;
  pinout?: { left: string[]; right: string[]; aliases: Record<string, number> } | null;
};
type Capability = { label: string; unit: string; range: [number, number]; initial?: number };
type HardwareSetting = {
  label: string;
  default: number;
  min: number;
  max: number;
  choices?: number[];
};
type Hardware = {
  id: string;
  name: string;
  description: string;
  icon: string;
  category: string;
  interface: string;
  voltage: number;
  notes: string;
  version: string;
  board: string | null;
  metric: Capability | null;
  action: Capability | null;
  settings?: Record<string, HardwareSetting>;
  metrics?: Record<string, Capability>;
  actions?: Record<string, Capability & { requiresDesign?: boolean; integer?: boolean }>;
};
type Template = {
  id: string;
  name: string;
  description: string;
  icon: string;
  board: string;
  modules: string[];
  rules: Rule[];
  projectName?: string;
};
type Catalog = { boards: Board[]; modules: Hardware[]; templates: Template[] };
type Connection = {
  module: string;
  key?: string;
  name: string;
  mode: string;
  gpio?: number | null;
  options?: number[];
  rail?: string;
  adapter?: string | null;
};
type PhysicalPin = {
  id: string;
  label: string;
  gpio?: number;
  rail?: string;
  x: number;
  y: number;
  left: boolean;
  state: string;
  description: string;
};
type Validation = {
  errors: string[];
  notices: string[];
  confirmations: { key: string; text: string; confirmed: boolean }[];
  connections: Connection[];
  current: number;
  budget: number;
  deployable: boolean;
  bom: { name: string; quantity: number }[];
  packageLock: PackageLock | null;
  rails: { name: string; current: number; limit: number | null }[];
  i2c: { module: string; address: string }[];
  revisions: { layout: string; topology?: string; scenario?: string };
};
type Stimulus = { at: number; sensor: string; value: number | null };
type Simulation = {
  mode: 'logical-simulation';
  duration_ms: number;
  unsampled_inputs: number;
  trace: {
    at: number;
    inputs: Record<string, number | null>;
    outputs: Record<string, number | null>;
    active_rules: number[];
  }[];
};
type ProjectRevision = { revision: number; saved: number; project: Project };
const wiringModuleType = 'application/x-paos-wiring-module';
type Port = { path: string; description: string };
type Job = {
  id: string;
  action: string;
  state: string;
  stage: string;
  log: string[];
  artifact?: string;
  manifest?: boolean;
  imageRevision?: { topology: string; scenario: string; sha256: string };
};
type Monitor = {
  port: string | null;
  lines: { id: number; text: string }[];
  values: Record<string, number>;
  image: string | null;
  device: { id?: string; topology: string; revision: string } | null;
};
type Deployment = {
  id: string;
  project_id?: string;
  topology?: string;
  desired: string;
  board: string;
  port: string;
  action: string;
  state: string;
  started: number;
  detail?: string;
};
type DeviceInventory = {
  devices: {
    id: string;
    port: string;
    topology: string;
    reported: string;
    seen: number;
    attempts: Deployment[];
  }[];
  unlinked: Deployment[];
};
type WorkspaceStatus = {
  connection: string;
  samples: Record<string, { value: number | null; at: number; age: number; state: string }>;
  bench: { state: string; at: number } | null;
  canTestLed: boolean;
  canReset: boolean;
  deploymentDiagnostic: { code: string; action: string } | null;
};
type Page =
  | 'overview'
  | 'boards'
  | 'modules'
  | 'wiring'
  | 'scenario'
  | 'simulation'
  | 'parameters'
  | 'deploy'
  | 'monitor'
  | 'devices'
  | 'commission'
  | 'system'
  | 'ide'
  | 'gps'
  | 'display'
  | 'circuit'
  | 'breadboard'
  | 'guided'
  | 'workspace';
type Action = 'compile' | 'clean' | 'apply' | 'flash' | 'rollback' | 'reset';

const activeProjectKey = 'paos-active-project';

const emptyProject: Project = {
  schema: 1,
  name: 'Untitled Project',
  board: 'esp32-devkit',
  modules: [],
  rules: [],
  wiring: {},
  confirmations: [],
  interval: 200,
};

@Component({
  selector: 'app-root',
  imports: [
    NativeWorkspace,
    CircuitStudio,
    GpsReplay,
    DatePipe,
    FormsModule,
    LucideAngularModule,
    CdkDrag,
    CdkDragHandle,
    CdkDropList,
    RuleComposer,
    SystemManager,
    CodeWorkbench,
    DisplayDesigner,
  ],
  templateUrl: './app.html',
})
export class App implements OnInit, OnDestroy {
  readonly Math = Math;
  private readonly title = inject(Title);
  private readonly injector = inject(Injector);
  readonly icons = {
    Activity,
    ArrowDownToLine,
    ArrowLeft,
    ArrowRight,
    AudioLines,
    BookOpen,
    Cable,
    Camera,
    Check,
    ChevronDown,
    ChevronRight,
    CircleAlert,
    CircuitBoard,
    Cpu,
    Folder,
    FolderOpen,
    GitBranch,
    LayoutGrid,
    Menu,
    Move3d,
    Plus,
    Radar,
    RefreshCw,
    RotateCw,
    ScanLine,
    Search,
    Shield,
    SlidersHorizontal,
    SquareTerminal,
    Trash2,
    Upload,
    Usb,
    Workflow,
    X,
    Zap,
    Rocket,
    Boxes,
    Moon,
    Sun,
  };
  readonly catalogIcons: Record<string, typeof Radar> = {
    activity: Activity,
    'audio-lines': AudioLines,
    camera: Camera,
    'move-3d': Move3d,
    radar: Radar,
    'rotate-cw': RotateCw,
    'scan-line': ScanLine,
    shield: Shield,
    zap: Zap,
  };
  readonly navigation: { id: Page; name: string; icon: typeof Cpu; description: string }[] = [
    { id: 'overview', name: 'Project Manager', icon: Folder, description: '' },
    {
      id: 'boards',
      name: 'Board Manager',
      icon: Cpu,
      description: 'Choose the board profile and serial connection for your project.',
    },
    {
      id: 'gps',
      name: 'GPS Studio',
      icon: Radar,
      description: 'Inspect UART receiver status and measured NMEA telemetry.',
    },
    {
      id: 'display',
      name: 'Display Designer',
      icon: LayoutGrid,
      description: 'Compose display text and sensor bindings.',
    },
    {
      id: 'modules',
      name: 'Module Store',
      icon: Boxes,
      description: 'Add sensors, actuators, and cameras from the local hardware catalog.',
    },
    {
      id: 'workspace',
      name: 'ParanodE Workspace',
      icon: LayoutGrid,
      description: 'Native shared engineering windows.',
    },
    {
      id: 'circuit',
      name: 'Circuit Studio',
      icon: CircuitBoard,
      description: 'Shared electrical nets and real circuit analysis.',
    },
    {
      id: 'breadboard',
      name: 'Breadboard Studio',
      icon: CircuitBoard,
      description: 'Place components on registered conductor strips.',
    },
    {
      id: 'guided',
      name: 'Guided Build',
      icon: Check,
      description: 'Inspect assembly steps from the current circuit.',
    },
    {
      id: 'wiring',
      name: 'Wiring Studio',
      icon: Cable,
      description:
        'Review suggested GPIOs and confirm the electrical requirements before deployment.',
    },
    {
      id: 'scenario',
      name: 'Scenario Studio',
      icon: Workflow,
      description: 'Build rules from sensor readings and actuator capabilities.',
    },
    {
      id: 'simulation',
      name: 'Simulation Studio',
      icon: GitBranch,
      description: 'Test rules with sensor inputs on a virtual clock.',
    },
    {
      id: 'parameters',
      name: 'Parameters',
      icon: SlidersHorizontal,
      description: 'Set how frequently the runtime reads sensors and evaluates rules.',
    },
    {
      id: 'commission',
      name: 'Commissioning',
      icon: Check,
      description: 'Follow the physical board checks and inspect reported hardware evidence.',
    },
    {
      id: 'deploy',
      name: 'Deploy Center',
      icon: Rocket,
      description: 'Generate firmware, program the board, and verify its runtime over serial.',
    },
    {
      id: 'monitor',
      name: 'Live Monitor',
      icon: Activity,
      description: 'Read sensor values, camera frames, and logs from a connected board.',
    },
    {
      id: 'devices',
      name: 'Device History',
      icon: Cpu,
      description: 'Compare requested revisions with the last state reported by each device.',
    },
    { id: 'ide', name: 'Expert IDE', icon: SquareTerminal, description: '' },
    { id: 'system', name: 'System Manager', icon: SquareTerminal, description: '' },
  ];
  readonly page = signal<Page>('overview');
  readonly project = signal<Project>(emptyProject);
  readonly catalog = signal<Catalog>({ boards: [], modules: [], templates: [] });
  readonly board = computed(() =>
    this.catalog().boards.find((item) => item.id === this.project().board),
  );
  readonly recent = signal<Project[]>([]);
  readonly validation = signal<Validation | null>(null);
  readonly simulation = signal<Simulation | null>(null);
  readonly stimuli = signal<Stimulus[]>([]);
  readonly simulationBusy = signal(false);
  readonly traceCursor = signal<number | null>(null);
  readonly traceTableOpen = signal(false);
  readonly traceSample = computed(() => {
    const trace = this.simulation()?.trace;
    return trace ? trace[this.traceCursor() ?? trace.length - 1] : undefined;
  });
  readonly history = signal<ProjectRevision[] | null>(null);
  duration = 3600;
  readonly gps = signal<Record<string, any>>({ state: 'Module Missing' });
  readonly gpsReplay = signal<GpsReplayData | null>(null);
  async loadGpsReplay() {
    try {
      const project = this.project();
      const replay = await this.post<GpsReplayData>('gps/replay', project);
      if (this.project() === project) this.gpsReplay.set(replay);
    } catch (error) {
      this.error(error);
    }
  }
  readonly gpsFields = [
    'latitude',
    'longitude',
    'altitude',
    'speed',
    'heading',
    'utc',
    'satellites',
    'hdop',
    'quality',
  ];
  readonly selectedDisplay = signal('st7735r-adafruit-358');
  readonly displayPreview = signal<{ matched: boolean; values: Record<string, number | null> }>({
    matched: false,
    values: {},
  });
  get displayPanels() {
    return this.installed.filter((item) =>
      ['st7735r-adafruit-358', 'ssd1306-adafruit-326'].includes(item.id),
    );
  }
  get displayPanel() {
    return (
      this.displayPanels.find((item) => item.id === this.selectedDisplay())?.id ??
      this.displayPanels[0]?.id ??
      ''
    );
  }
  readonly readDisplayDesign = (panel: string) => this.project().displayDesigns?.[panel];

  changeDisplay(design: DisplayDesign) {
    this.edit(
      { displayDesigns: { ...this.project().displayDesigns, [this.displayPanel]: design } },
      true,
    );
  }
  async exportGpsHistory() {
    try {
      const response = await this.request('gps/history', this.project());
      this.download(await response.blob(), 'pa-os-gps-history.json');
    } catch (error) {
      this.error(error);
    }
  }
  readonly ports = signal<Port[]>([]);
  readonly port = signal('');
  readonly job = signal<Job | null>(null);
  readonly monitor = signal<Monitor | null>(null);
  readonly deviceInventory = signal<DeviceInventory | null>(null);
  private readonly workspaceDesk = viewChild(NativeWorkspace);
  private readonly graphComposer = viewChild<RuleComposer>('graphComposer');
  readonly wiringSvg = viewChild<ElementRef<SVGSVGElement>>('wiringSvg');
  readonly ready = signal(false);
  readonly saving = signal(false);
  readonly dirty = signal(false);
  readonly loading = signal(false);
  readonly preferences = signal<WorkspacePreferences>(defaultPreferences);
  readonly modal = signal<'new' | 'help' | null>(null);
  readonly banner = signal('');
  readonly toast = signal('');
  readonly pickedTemplate = signal<Template | null>(null);
  readonly dark = signal(localStorage.getItem('paos-theme') !== 'light');
  readonly graphView = signal(false);
  readonly graphZoom = signal(100);
  readonly scenarioSelection = signal<{ ruleId: string; stage: ScenarioStage } | null>(null);
  readonly selectedScenarioRule = computed(() => {
    const selection = this.scenarioSelection();
    if (!selection) return null;
    const rules = this.project().rules;
    const index = rules.findIndex((rule) => rule.uid === selection.ruleId);
    return index < 0 ? null : { rule: rules[index], index, stage: selection.stage };
  });
  readonly boardSearch = signal('');
  readonly boardBack = signal(false);
  readonly comparisonBoardId = signal('');
  readonly comparisonBoards = computed(() =>
    this.catalog().boards.filter((board) => board.id !== this.project().board),
  );
  readonly comparisonBoard = computed(() =>
    this.comparisonBoards().find((board) => board.id === this.comparisonBoardId()),
  );
  readonly selectedBoardPin = signal<number | null>(null);
  readonly visibleBoards = computed(() => {
    const term = this.boardSearch().trim().toLowerCase();
    return this.catalog().boards.filter((board) =>
      [board.name, board.chip, board.tag].some((value) => value.toLowerCase().includes(term)),
    );
  });

  readonly draggingBlock = signal<Block | null>(null);
  readonly toolboxSearch = signal('');
  readonly commissioning = signal<WorkspaceStatus | null>(null);
  readonly wireSelection = signal<string | null>(null);
  readonly zoom = signal(1);
  readonly fitDiagram = signal(false);
  readonly draggedModule = signal<string | null>(null);
  readonly undoStack = signal<Project[]>([]);
  readonly redoStack = signal<Project[]>([]);
  private autosaveTimer?: ReturnType<typeof setTimeout>;
  private wiringBusy = false;
  readonly diagnostics: Record<string, string> = {
    'no-usb-serial':
      'No supported USB serial interface was discovered. Check the data cable and USB driver, then scan again.',
    'port-unavailable': 'The selected port is unavailable. Select a port from the scan results.',
    'monitor-disconnected': 'Connect the serial monitor to this port to inspect the runtime.',
    'awaiting-handshake': 'The port is open. No PA OS runtime handshake has been reported yet.',
    'source-mismatch':
      'The connected runtime uses Hybrid or Expert source. Use its IDE source revision for deployment and reset.',
    'topology-mismatch':
      'The board reports a different hardware topology. Verify the board selection before flashing.',
    'revision-mismatch':
      'The board reports a different scenario. Review the desired revision before applying.',
    'reported-match': 'The connected runtime reports the current topology and scenario revisions.',
  };
  readonly search = signal('');
  readonly category = signal('All modules');
  readonly moduleInterface = signal('');
  readonly moduleInterfaces = computed(() =>
    [...new Set(this.catalog().modules.map((item) => this.moduleProtocol(item)).filter(Boolean))].sort(),
  );
  readonly wiringSearch = signal('');
  readonly inspectedModule = signal<string | null>(null);
  newName = '';
  private validationId = 0;
  private pollId?: ReturnType<typeof setInterval>;
  private toastId?: ReturnType<typeof setTimeout>;

  async ngOnInit() {
    document.documentElement.dataset['theme'] = this.dark() ? 'dark' : 'light';
    this.readHash();
    await this.initialize();
    this.pollId = setInterval(() => void this.poll(), 1200);
  }

  ngOnDestroy() {
    clearInterval(this.pollId);
    clearTimeout(this.toastId);
    clearTimeout(this.autosaveTimer);
  }

  syncWorkspaceRevision(next: { id: string; fromRevision: number; revision: number }) {
    const current = this.project();
    if (current.id !== next.id || (current.expected_revision ?? 0) >= next.revision) return;
    if (current.expected_revision === next.fromRevision) {
      this.project.set({ ...current, expected_revision: next.revision });
    } else {
      void this.syncCircuitProject(next.id);
    }
  }

  async syncCircuitProject(identifier: string) {
    try {
      const projects = await this.get<Project[]>('projects');
      this.recent.set(projects);
      const current = this.project();
      const saved = projects.find((project) => project.id === identifier);
      if (
        current.id !== identifier ||
        !saved ||
        (saved.expected_revision ?? 0) <= (current.expected_revision ?? 0)
      )
        return;
      if (this.dirty() || this.saving()) {
        this.banner.set(
          'Engineering changes are saved. Preserve your local edits and reload the project before saving.',
        );
        return;
      }
      this.replaceProject(saved);
      void this.check();
    } catch (error) {
      if (this.project().id === identifier) this.error(error);
    }
  }

  async initialize() {
    try {
      const [catalog, recent, preferences] = await Promise.all([
        this.get<Catalog>('catalog'),
        this.get<Project[]>('projects'),
        this.get<WorkspacePreferences>('system/preferences').catch(() => null),
      ]);
      if (preferences) this.applyPreferences(preferences);
      if (!location.hash && preferences) {
        if (!preferences.firstBootComplete && !recent.length) this.go('system');
        else if (preferences.experience === 'expert') this.go('ide');
        else if (preferences.experience === 'guided') this.go('commission');
      }
      this.catalog.set(catalog);
      this.recent.set(recent);
      const activeId = localStorage.getItem(activeProjectKey);
      let active = recent.find((project) => project.id === activeId) ?? recent[0];
      if (!active) {
        const draft = await this.post<Project>('projects/new', { template: 'proximity-led' });
        active = await this.post<Project>('projects/save', draft);
        this.recent.set([active]);
      }
      this.replaceProject(active);
      this.ready.set(true);
      if (this.page() === 'simulation') this.exampleInputs();
      if (this.page() === 'devices') void this.refreshDevices();
      this.banner.set('');
      await Promise.all([this.check(), this.refreshPorts(false), this.poll()]);
    } catch (error) {
      this.error(error);
    }
  }

  applyPreferences(preferences: WorkspacePreferences) {
    this.preferences.set(preferences);
    document.documentElement.lang = preferences.locale;
    document.documentElement.dir = preferences.locale === 'fa' ? 'rtl' : 'ltr';
    document.documentElement.dataset['experience'] = preferences.experience;
  }

  @HostListener('window:hashchange')
  readHash() {
    const id = location.hash.slice(1);
    this.page.set(this.navigation.find((item) => item.id === id)?.id ?? 'overview');
    this.title.setTitle(`${this.heading.name} · ParanodE OS`);
    if (this.page() === 'simulation' && this.ready() && !this.stimuli().length)
      this.exampleInputs();
  }

  @HostListener('window:keydown', ['$event'])
  keyboard(event: KeyboardEvent) {
    if (event.key === 'Escape') {
      this.modal.set(null);
    }
    if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') {
      event.preventDefault();
      if (this.ready()) void this.save();
    }
  }

  @HostListener('window:beforeunload', ['$event'])
  checkExit(event: BeforeUnloadEvent) {
    if (this.dirty()) event.preventDefault();
  }

  get heading() {
    return this.studioLabel(this.page());
  }

  studioLabel(id: string) {
    return this.navigation.find((item) => item.id === id) ?? this.navigation[0];
  }

  openStudio(id: string) {
    const studio = this.navigation.find((item) => item.id === id);
    if (studio && this.page() !== studio.id) this.go(studio.id);
  }
  get installed() {
    const modules = this.catalog().modules;
    return this.project()
      .modules.map((id) => modules.find((item) => item.id === id))
      .filter((item) => !!item);
  }
  get sensors() {
    return this.installed.filter((item) => item.metric);
  }
  get actuators() {
    return this.installed.filter((item) => item.action);
  }
  get composerSensors(): Sensor[] {
    return this.installed.flatMap((item) => [
      ...(item.metric ? [{ id: item.id, name: item.name, metric: item.metric }] : []),
      ...Object.entries(item.metrics ?? {}).map(([key, metric]) => ({
        id: item.id + '.' + key,
        name: metric.label,
        metric,
      })),
    ]);
  }
  get composerActuators(): Actuator[] {
    return this.installed.flatMap((item) => [
      ...(item.action ? [{ id: item.id, name: item.name, action: item.action }] : []),
      ...Object.entries(item.actions ?? {})
        .filter(([, action]) => !action.requiresDesign || this.project().displayDesigns?.[item.id])
        .map(([key, action]) => ({
          id: item.id + '.' + key,
          name: action.label,
          action: {
            ...action,
            range: action.requiresDesign
              ? ([
                  0,
                  Math.max(0, (this.project().displayDesigns?.[item.id]?.screens.length ?? 1) - 1),
                ] as [number, number])
              : action.range,
            ...(action.requiresDesign
              ? {
                  selectOptions: this.project().displayDesigns![item.id].screens.map(
                    (screen, index) => ({ value: index, label: screen.name }),
                  ),
                }
              : {}),
          },
        })),
    ]);
  }
  get toolbox(): { label: string; block: Block }[] {
    const items: { label: string; block: Block }[] = [
      ...this.composerSensors.map((item): { label: string; block: Block } => ({
        label: item.name,
        block: { kind: 'sensor', id: item.id },
      })),
      { label: 'Less than', block: { kind: 'operator', op: 'lt' } },
      { label: 'At least', block: { kind: 'operator', op: 'gte' } },
      { label: 'Threshold', block: { kind: 'threshold' } },
      { label: 'AND', block: { kind: 'boolean', op: 'and' } },
      { label: 'OR', block: { kind: 'boolean', op: 'or' } },
      { label: 'NOT', block: { kind: 'boolean', op: 'not' } },
      ...this.composerActuators.map((item): { label: string; block: Block } => ({
        label: item.action.label,
        block: { kind: 'actuator', id: item.id },
      })),
      { label: 'Delay', block: { kind: 'delay' } },
      ...releaseOptions.map((item): { label: string; block: Block } => ({
        label: item.label,
        block: { kind: 'release', mode: item.mode },
      })),
    ];
    const query = this.toolboxSearch().trim().toLowerCase();
    return items.filter((item) => item.label.toLowerCase().includes(query));
  }
  readonly filteredModules = computed(() => {
    const terms = this.search().toLowerCase().trim().split(/\s+/);
    const category = this.category();
    const hardwareInterface = this.moduleInterface();
    return this.catalog().modules.filter(
      (item) => (category === 'All modules' || item.category === category) &&
        (!hardwareInterface || this.moduleProtocol(item) === hardwareInterface) && this.matchesModule(item, terms),
    );
  });

  private matchesModule(item: Hardware, terms: string[]) {
    const label = `${item.id} ${item.name} ${item.category} ${item.description} ${item.interface}`.toLowerCase();
    return terms.every((term) => label.includes(term));
  }

  private moduleProtocol(item: Hardware) {
    return item.interface.split(' · ', 1)[0].trim();
  }

  readonly diagramNodes = computed(() => {
    let y = 26;
    return this.installed
      .filter((item) => !item.board)
      .map((item) => {
        const wires = this.connections(item.id);
        const height = 41 + wires.length * 24;
        const offset = this.project().layout?.modules?.[item.id];
        const left = !!this.board()?.pinout && offset?.side === 'left';
        const bodyX = (this.board()?.pinout ? (left ? 62 : 797) : 412) + (offset?.x ?? 0);
        const node = {
          item,
          wires,
          y: y + (offset?.y ?? 0),
          baseY: y,
          x: offset?.x ?? 0,
          height,
          left,
          bodyX,
          terminalX: left ? bodyX + 188 : bodyX - 7,
        };
        y += height + 16;
        return node;
      });
  });
  get diagramHeight() {
    return Math.max(
      this.board()?.pinout ? 545 : 265,
      ...this.diagramNodes().map((node) => node.y + node.height + 26),
    );
  }
  get diagramWidth() {
    return this.board()?.pinout ? 1100 : 700;
  }

  readonly availableWiringModules = computed(() => {
    const project = this.project();
    const installed = new Set(project.modules);
    return this.catalog().modules.filter(
      (item) => !installed.has(item.id) && (!item.board || item.board === project.board),
    );
  });

  readonly filteredWiringModules = computed(() => {
    const terms = this.wiringSearch().toLowerCase().trim().split(/\s+/);
    return this.availableWiringModules().filter((item) => this.matchesModule(item, terms));
  });

  startModuleDrag(event: DragEvent, module: string) {
    this.draggedModule.set(module);
    event.dataTransfer?.setData(wiringModuleType, module);
    if (event.dataTransfer) event.dataTransfer.effectAllowed = 'copy';
  }

  overWiring(event: DragEvent) {
    if (this.draggedModule() && event.dataTransfer?.types.includes(wiringModuleType))
      event.preventDefault();
  }

  dropWiringModule(event: DragEvent) {
    const module = this.draggedModule();
    if (!module || event.dataTransfer?.getData(wiringModuleType) !== module) return;
    event.preventDefault();
    this.draggedModule.set(null);
    const matrix = this.wiringSvg()?.nativeElement.getScreenCTM();
    const point =
      matrix && new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
    this.placeWiringModule(module, point || undefined);
  }

  placeWiringModule(module: string, point?: DOMPoint) {
    const item = this.availableWiringModules().find((candidate) => candidate.id === module);
    if (!item) return;
    const current = this.project();
    const layout = current.layout ?? { modules: {} };
    const baseY = 26 + this.diagramNodes().reduce((height, node) => height + node.height + 16, 0);
    const position =
      point && !item.board
        ? {
            x: 0,
            y: Math.max(20, Math.round(point.y / 5) * 5) - baseY,
            side: (this.board()?.pinout && point.x < this.diagramWidth / 2 ? 'left' : 'right') as
              | 'left'
              | 'right',
          }
        : undefined;
    this.edit(
      {
        modules: [...current.modules, module],
        confirmations: [],
        ...(position
          ? { layout: { ...layout, modules: { ...layout.modules, [module]: position } } }
          : {}),
      },
      true,
    );
  }

  readonly physicalPins = computed<PhysicalPin[]>(() => {
    const board = this.board();
    if (!board?.pinout) return [];
    const flipped = this.project().layout?.boardRotation === 180;
    return [board.pinout.left, board.pinout.right].flatMap((pins, side) =>
      pins.map((label, index) => {
        const pin = this.headerGpio(label);
        const capabilities = pin === undefined ? undefined : board.pins[String(pin)];
        const rail =
          label === 'VIN' || label === '5V'
            ? '5V'
            : ['GND', '3V3'].includes(label)
              ? label
              : undefined;
        const description = rail
          ? rail === 'GND'
            ? 'Ground'
            : `${rail} power header`
          : pin === undefined
            ? 'Board enable and reset'
            : Array.isArray(capabilities)
              ? `GPIO ${pin} · ${capabilities.join(', ')}`
              : `GPIO ${pin} · ${capabilities ?? 'Unavailable'}`;
        const state = rail
          ? rail === 'GND'
            ? 'ground'
            : 'power'
          : typeof capabilities === 'string'
            ? /boot|strapp/i.test(capabilities)
              ? 'boot'
              : 'reserved'
            : !capabilities
              ? 'reserved'
              : !capabilities.includes('out')
                ? 'input-only'
                : 'available';
        const left = (side === 0) !== flipped;
        return {
          id: `${side}-${index}`,
          label,
          gpio: pin,
          rail,
          left,
          x: left ? 433 : 669,

          y:
            84 + (flipped ? pins.length - 1 - index : index) * (350 / Math.max(1, pins.length - 1)),
          state,
          description,
        };
      }),
    );
  });

  boardRotation() {
    return this.project().layout?.boardRotation === 180 ? 'rotate(180 551 259)' : null;
  }

  rotateBoard() {
    const layout = this.project().layout ?? { modules: {} };
    this.edit(
      { layout: { ...layout, boardRotation: layout.boardRotation === 180 ? 0 : 180 } },
      true,
    );
  }
  get boardNets() {
    const nets = new Map<string, string>();
    for (const node of this.diagramNodes()) {
      for (const wire of node.wires) {
        if (wire.rail === 'External 5V' || (wire.gpio == null && !wire.rail)) continue;
        const net = this.net(wire);
        nets.set(net, wire.mode);
      }
    }
    return [...nets].map(([name, mode], index) => ({ name, mode, y: this.netY(index) }));
  }
  get externalPower() {
    return this.diagramNodes().some((node) => node.wires.some((wire) => wire.rail === 'External 5V'));
  }
  get externalY() {
    return this.netY(this.boardNets.length) + 20;
  }

  hardware(id: string): Hardware | undefined {
    const direct = this.catalog().modules.find((item) => item.id === id);
    if (direct) return direct;
    const [parent, key] = id.split('.');
    const owner = this.catalog().modules.find((item) => item.id === parent);
    const metric = owner?.metrics?.[key];
    if (owner && metric) return { ...owner, id, name: metric.label, metric, action: null };
    const actuator = this.composerActuators.find((item) => item.id === id);
    return owner && actuator
      ? { ...owner, id, name: actuator.name, metric: null, action: actuator.action }
      : undefined;
  }
  boardName(id: string) {
    return this.catalog().boards.find((item) => item.id === id)?.name ?? id;
  }
  installedModule(id: string) {
    return this.project().modules.includes(id);
  }
  connections(id: string) {
    return (this.validation()?.connections ?? []).filter((item) => item.module === id);
  }
  net(wire: Connection) {
    return wire.rail ?? (wire.gpio == null ? 'Unassigned' : `GPIO ${wire.gpio}`);
  }
  netY(index: number) {
    return 96 + index * 23;
  }
  activeHeaderPin(label: string) {
    const match = /^D(\d+)$/.exec(label);
    const pin = match ? Number(match[1]) : this.board()?.pinout?.aliases[label];
    return (
      this.validation()?.connections.some((wire) =>
        pin === undefined
          ? wire.rail === label || (label === 'VIN' && wire.rail === '5V')
          : wire.gpio === pin,
      ) ?? false
    );
  }

  setRailLimit(rail: string, limit: number | null) {
    const powerLimits = { ...this.project().powerLimits };
    if (limit === null) delete powerLimits[rail];
    else powerLimits[rail] = limit;
    this.edit({ powerLimits });
  }
  wirePath(wire: Connection, target: number, column: number, terminalX: number, left: boolean) {
    if (this.board()?.pinout) {
      const pin = this.physicalPins()
        .filter((point) =>
          wire.rail
            ? point.rail === wire.rail
            : point.gpio === wire.gpio && point.gpio !== undefined,
        )
        .sort((first, second) => Number(second.left === left) - Number(first.left === left))[0];
      const source = wire.rail === 'External 5V' ? { x: 551, y: 515, left } : pin;
      if (!source) return null;
      const start = source.x + (source.left ? -1 : 1) * (36 + column * 8);
      const end = terminalX + (left ? 23 : -23);
      if (source.left === left)
        return `M${source.x},${source.y} H${start} V${target} H${terminalX}`;
      const lane = 22 - column * 3;
      return `M${source.x},${source.y} H${start} V${lane} H${end} V${target} H${terminalX}`;
    }
    const source =
      wire.rail === 'External 5V'
        ? this.externalY
        : (this.boardNets.find((net) => net.name === this.net(wire))?.y ?? target);
    const turn = 238 + (column % 8) * 15;
    return `M195,${source} H${turn} C${turn + 24},${source} ${turn + 24},${target} ${turn + 45},${target} H${terminalX}`;
  }

  go(page: Page) {
    this.page.set(page);
    this.title.setTitle(`${this.heading.name} · ParanodE OS`);
    if (location.hash !== `#${page}`) location.hash = page;
    this.banner.set('');
    window.scrollTo({ top: 0 });
    if (page === 'boards' || page === 'deploy' || page === 'monitor' || page === 'commission')
      void this.refreshPorts(false);
    if (page === 'devices' || page === 'deploy') void this.refreshDevices();
    if (page === 'simulation' && !this.stimuli().length) this.exampleInputs();
  }

  private replaceProject(project: Project) {
    if (project.id) localStorage.setItem(activeProjectKey, project.id);
    this.gpsReplay.set(null);
    this.displayPreview.set({ matched: false, values: {} });
    const seen = new Set<string>();
    const rules = project.rules.map((rule, index) => {
      let uid = typeof rule.uid === 'string' && rule.uid ? rule.uid : `legacy-${index}`;
      if (seen.has(uid)) uid = crypto.randomUUID();
      seen.add(uid);
      return { ...rule, uid };
    });
    this.project.set({ ...project, rules });
    this.scenarioSelection.set(null);
    this.selectedBoardPin.set(null);
    this.undoStack.set([]);
    this.redoStack.set([]);
    this.wireSelection.set(null);
    this.commissioning.set(null);
    this.resetConfirmed = false;
  }

  edit(patch: Partial<Project>, autosave = false) {
    this.gpsReplay.set(null);
    this.displayPreview.set({ matched: false, values: {} });
    this.undoStack.update((entries) => [...entries.slice(-29), this.project()]);
    this.redoStack.set([]);
    this.project.update((current) => ({
      ...current,
      ...(patch.board || patch.modules ? { packageLock: null } : {}),
      ...patch,
    }));
    if (!patch.layout || patch.board || patch.modules) this.simulation.set(null);
    if (patch.board || patch.modules) this.stimuli.set([]);
    this.dirty.set(true);
    void this.check();
    if (autosave) this.queueWorkspaceSave();
  }

  private queueWorkspaceSave() {
    clearTimeout(this.autosaveTimer);
    this.autosaveTimer = setTimeout(() => {
      if (this.saving()) this.queueWorkspaceSave();
      else if (this.dirty()) void this.save(false);
    }, 450);
  }

  restoreEdit(redo: boolean) {
    const source = redo ? this.redoStack : this.undoStack;
    const destination = redo ? this.undoStack : this.redoStack;
    const snapshot = source().at(-1);
    if (!snapshot) return;
    const current = this.project();
    const changedWiring =
      snapshot.wiring !== current.wiring ||
      snapshot.disconnected !== current.disconnected ||
      snapshot.board !== current.board ||
      snapshot.modules !== current.modules ||
      snapshot.hardwareSettings !== current.hardwareSettings;
    destination.update((items) => [...items.slice(-29), current]);
    source.update((items) => items.slice(0, -1));
    this.project.set({
      ...snapshot,
      id: current.id,
      updated: current.updated,
      confirmations: changedWiring ? [] : snapshot.confirmations,
    });
    this.dirty.set(true);
    this.simulation.set(null);
    this.wireSelection.set(null);
    void this.check();
    this.queueWorkspaceSave();
  }

  // setBoard(board: string) {
  //   if (this.project().board === board) return;
  //   this.edit({ board, wiring: {}, disconnected: [], confirmations: [] });
  // }
  // setBoard(board: string) {
  //   console.log('Requested:', board);
  //   console.log('Before:', this.project().board);

  //   if (this.project().board === board) return;

  //   this.edit({
  //     board,
  //     wiring: {},
  //     disconnected: [],
  //     confirmations: [],
  //   });

  //   console.log('After:', this.project().board);
  //   console.log('Resolved board:', this.board());

  //   setTimeout(() => {
  //     console.log('After 1 second:', this.project().board);
  //     console.log('Resolved board:', this.board());
  //   }, 1000);
  // }
  async setBoard(board: string): Promise<void> {
    if (this.project().board === board || this.saving()) {
      return;
    }

    clearTimeout(this.autosaveTimer);

    try {
      // Save pending local changes first.
      if (this.dirty() || !this.project().id) {
        const saved = await this.save(false);

        if (!saved) {
          return;
        }
      }

      const current = this.project();

      if (!current.id || !current.expected_revision) {
        throw new Error('Project ID or revision is missing.');
      }

      this.saving.set(true);

      // Execute authoritative PEE command.
      const result = await this.post<{
        id: string;
        revision: number;
        semantic_hash: string;
        validation: Validation;
      }>(`engineering/projects/${current.id}/commands`, {
        expected_revision: current.expected_revision,
        command: 'ReplaceBoard',
        arguments: {
          board: board,
        },
      });

      // Reload authoritative project projection.
      const projects = await this.get<Project[]>('projects');

      this.recent.set(projects);

      const updated = projects.find((item) => item.id === current.id);

      if (!updated) {
        throw new Error('Updated project could not be loaded.');
      }

      // Do not overwrite another active project.
      if (this.project().id !== current.id) {
        return;
      }

      if (this.project() !== current) {
        this.banner.set(
          'Board changed on the server. ' + 'Reload the project to reconcile local changes.',
        );
        return;
      }

      this.replaceProject(updated);

      this.dirty.set(false);
      this.simulation.set(null);
      this.stimuli.set([]);
      this.wireSelection.set(null);
      this.selectedBoardPin.set(null);
      this.commissioning.set(null);

      this.validation.set(result.validation);

      await this.check();

      await this.workspaceDesk()?.refresh();

      this.notify('Board changed successfully');
    } catch (error) {
      this.error(error);
    } finally {
      this.saving.set(false);
    }
  }
  async toggleModule(item: Hardware): Promise<void> {
    if (this.saving()) {
      return;
    }

    clearTimeout(this.autosaveTimer);

    try {
      // Save pending local changes.
      if (this.dirty() || !this.project().id) {
        const saved = await this.save(false);

        if (!saved) {
          return;
        }
      }

      const current = this.project();

      if (!current.id || !current.expected_revision) {
        throw new Error('Project ID or revision is missing.');
      }

      const installed = current.modules.includes(item.id);

      const component = current.engineeringComponents?.find(
        (component) => component.profile === item.id,
      );

      if (installed && !component) {
        throw new Error('Installed component identity could not be resolved.');
      }

      this.saving.set(true);

      const result = await this.post<{
        id: string;
        revision: number;
        semantic_hash: string;
        validation: Validation;
      }>(`engineering/projects/${current.id}/commands`, {
        expected_revision: current.expected_revision,

        command: installed ? 'RemoveComponent' : 'AddComponent',

        arguments: installed
          ? {
              component_id: component!.id,
            }
          : {
              profile: item.id,
            },
      });

      // Reload authoritative project projection.
      const projects = await this.get<Project[]>('projects');

      this.recent.set(projects);

      const updated = projects.find((project) => project.id === current.id);

      if (!updated) {
        throw new Error('Updated project could not be loaded.');
      }

      // Prevent overwriting another active project.
      if (this.project().id !== current.id) {
        return;
      }

      if (this.project() !== current) {
        this.banner.set(
          'Components changed on the server. ' + 'Reload the project to reconcile local changes.',
        );

        return;
      }

      // Synchronize local workspace.
      this.replaceProject(updated);

      this.dirty.set(false);
      this.simulation.set(null);
      this.stimuli.set([]);
      this.wireSelection.set(null);
      this.selectedBoardPin.set(null);
      this.commissioning.set(null);

      this.validation.set(result.validation);

      await this.check();

      await this.workspaceDesk()?.refresh();

      this.notify(installed ? 'Component removed successfully' : 'Component added successfully');

      if (!installed && item.id === 'neo-6m') {
        this.go('gps');
      }
    } catch (error) {
      this.error(error);
    } finally {
      this.saving.set(false);
    }
  }

  moduleSettings(item: Hardware) {
    return Object.entries(item.settings ?? {});
  }

  changeHardwareSetting(module: string, key: string, value: number | null) {
    if (value === null || !Number.isInteger(value)) return;
    const hardwareSettings = this.project().hardwareSettings ?? {};
    this.edit(
      {
        hardwareSettings: {
          ...hardwareSettings,
          [module]: { ...hardwareSettings[module], [key]: value },
        },
        confirmations: [],
      },
      true,
    );
  }

  async setPin(key: string, value: string | number | null) {
    if (this.wiringBusy) return;
    this.wiringBusy = true;
    const snapshot = this.project();
    try {
      const disconnect = value === 'disconnected';
      const result = await this.post<{
        wiring: Project['wiring'];
        confirmations: string[];
        disconnected: string[];
      }>('wiring/reconnect', {
        project: snapshot,
        key,
        disconnect,
        gpio: value === '' || value === null || disconnect ? null : Number(value),
      });
      if (snapshot !== this.project())
        throw new Error('The project changed. Try reconnecting the signal again.');
      this.edit(
        {
          wiring: result.wiring,
          disconnected: result.disconnected,
          confirmations: result.confirmations,
        },
        true,
      );
      this.wireSelection.set(null);
      this.banner.set('');
    } catch (error) {
      this.error(error);
    } finally {
      this.wiringBusy = false;
    }
  }

  headerGpio(label: string) {
    const match = /^D(\d+)$/.exec(label);
    return match ? Number(match[1]) : this.board()?.pinout?.aliases[label];
  }

  canConnect(label: string) {
    const pin = this.headerGpio(label);
    const connections = this.validation()?.connections ?? [];
    const selected = connections.find((wire) => wire.key && wire.key === this.wireSelection());
    if (pin === undefined || !selected?.options?.includes(pin)) return false;
    return !connections.some(
      (wire) =>
        wire.gpio === pin &&
        wire.key !== selected.key &&
        !(wire.mode === 'i2c' && selected.mode === 'i2c' && wire.name === selected.name),
    );
  }

  connectHeader(label: string) {
    const key = this.wireSelection();
    if (key && this.canConnect(label)) void this.setPin(key, this.headerGpio(label)!);
  }

  startWire(event: DragEvent, key: string) {
    this.wireSelection.set(key);
    event.dataTransfer?.setData('text/plain', key);
  }

  dropWire(event: DragEvent, label: string) {
    event.preventDefault();
    const key = this.wireSelection();
    if (!key || event.dataTransfer?.getData('text/plain') !== key) return;
    if (this.canConnect(label)) this.connectHeader(label);
    else this.banner.set(`${label} cannot accept this signal. Check its pin capabilities.`);
  }

  moveModuleSide(module: string) {
    const layout = this.project().layout ?? { modules: {} };
    const position = layout.modules[module] ?? { x: 0, y: 0 };
    this.edit(
      {
        layout: {
          ...layout,
          modules: {
            ...layout.modules,
            [module]: { ...position, side: position.side === 'left' ? 'right' : 'left' },
          },
        },
      },
      true,
    );
  }

  moveModule(event: CdkDragEnd, module: string, baseY: number) {
    const matrix = this.wiringSvg()?.nativeElement.getScreenCTM();
    event.source.reset();
    if (!matrix || (!event.distance.x && !event.distance.y)) return;
    const factor = Math.hypot(matrix.a, matrix.b);
    const layout = this.project().layout ?? { modules: {} };
    const modules = { ...layout.modules };
    const before = modules[module] ?? { x: 0, y: 0 };
    modules[module] = {
      ...before,
      x: Math.max(-55, Math.min(75, Math.round((before.x + event.distance.x / factor) / 5) * 5)),
      y: Math.max(
        18 - baseY,
        Math.min(650, Math.round((before.y + event.distance.y / factor) / 5) * 5),
      ),
    };
    this.edit({ layout: { ...layout, modules } }, true);
  }

  confirm(key: string, active: boolean) {
    const confirmations = this.project().confirmations.filter((item) => item !== key);
    this.edit({ confirmations: active ? [...confirmations, key] : confirmations });
  }

  addRule() {
    const sensor = this.sensors[0];
    const actuator = this.actuators[0];
    if (!sensor?.metric || !actuator?.action || this.project().rules.length >= 16) return;
    const rule: Rule = {
      uid: crypto.randomUUID(),
      source: sensor.id,
      op: 'gte',
      threshold: sensor.metric.range[1],
      target: actuator.id,
      value: actuator.action.initial ?? 1,
      holdMs: 1000,
    };
    this.edit({ rules: [...this.project().rules, rule] });
    if (this.graphView()) this.selectScenarioStage(rule, 'where');
  }

  updateRule(index: number, patch: Partial<Rule>) {
    this.edit({
      rules: this.project().rules.map((rule, item) =>
        item === index ? { ...rule, ...patch } : rule,
      ),
    });
  }

  removeRule(index: number) {
    this.edit({ rules: this.project().rules.filter((_, item) => item !== index) });
  }

  moveRule(index: number, offset: number) {
    const rules = [...this.project().rules];
    const destination = index + offset;
    if (!offset || destination < 0 || destination >= rules.length) return;
    const rerun = !!this.simulation();
    moveItemInArray(rules, index, destination);
    this.edit({ rules }, true);
    if (rerun) void this.runSimulation();
  }

  dropRule(event: CdkDragDrop<Rule[]>) {
    if (event.previousContainer === event.container)
      this.moveRule(event.previousIndex, event.currentIndex - event.previousIndex);
  }

  duplicateRule(index: number) {
    const rules = [...this.project().rules];
    if (rules.length >= 16 || !rules[index]) return;
    rules.splice(index + 1, 0, { ...structuredClone(rules[index]), uid: crypto.randomUUID() });
    this.edit({ rules }, true);
  }

  readonly copiedRule = signal<Rule | null>(null);

  copyRule(rule: Rule) {
    this.copiedRule.set(structuredClone(rule));
  }

  pasteRule() {
    const copied = this.copiedRule();
    if (!copied || this.project().rules.length >= 16) return;
    this.edit(
      {
        rules: [...this.project().rules, { ...structuredClone(copied), uid: crypto.randomUUID() }],
      },
      true,
    );
  }

  composerFor(rule: Rule): Composer {
    return (
      rule.composer ?? {
        where: {
          id: `${rule.uid}-condition`,
          kind: 'comparison',
          source: rule.source,
          op: rule.op === 'gte' ? 'gte' : 'lt',
          threshold: rule.threshold,
        },
        actions: [{ id: `${rule.uid}-action`, target: rule.target, value: rule.value, delayMs: 0 }],
        actionMode: 'parallel',
        release: { mode: 'inactivity', ms: rule.holdMs },
      }
    );
  }

  readonly readComposer = (ruleId: string) => {
    const rule = this.project().rules.find((item) => item.uid === ruleId);
    return rule && this.composerFor(rule);
  };

  updateComposer(ruleId: string, composer: Composer) {
    const rules = this.project().rules;
    if (!rules.some((item) => item.uid === ruleId)) return;
    this.edit(
      {
        rules: rules.map((item) => (item.uid === ruleId ? { ...item, composer } : item)),
      },
      true,
    );
  }

  startBlock(event: DragEvent, block: Block) {
    dragBlock(event, block);
    this.draggingBlock.set(block);
  }

  overBlock(event: DragEvent) {
    if (event.dataTransfer?.types.includes(blockType)) event.preventDefault();
  }

  createRuleFromBlock(event: DragEvent) {
    event.preventDefault();
    const block = readBlock(event);
    this.draggingBlock.set(null);
    this.addRuleFromCapability(block);
  }

  addRuleFromCapability(block: Block | null) {
    const sensor =
      block?.kind === 'sensor'
        ? this.composerSensors.find((item) => item.id === block.id)
        : this.composerSensors[0];
    const actuator =
      block?.kind === 'actuator'
        ? this.composerActuators.find((item) => item.id === block.id)
        : this.composerActuators[0];
    if (
      !block ||
      !['sensor', 'actuator'].includes(block.kind) ||
      !sensor ||
      !actuator ||
      this.project().rules.length >= 16
    ) {
      this.banner.set(
        'Choose an installed sensor or actuator. A new rule requires both capabilities.',
      );
      return;
    }
    const where = comparison(sensor);
    const value = actuator.action.initial ?? 1;
    const composer: Composer = {
      where,
      actions: [{ id: crypto.randomUUID(), target: actuator.id, value, delayMs: 0 }],
      actionMode: 'parallel',
      release: { mode: 'inactivity', ms: 1000 },
    };
    const rules = this.project().rules;
    const rule: Rule = {
      uid: crypto.randomUUID(),
      source: sensor.id,
      target: actuator.id,
      op: where.op,
      threshold: where.threshold,
      value,
      holdMs: 1000,
      composer,
    };
    this.edit({ rules: [...rules, rule] }, true);
    if (this.graphView()) this.selectScenarioStage(rule, block.kind === 'actuator' ? 'then' : 'where');
    else this.openRule(rules.length);
  }

  ruleComparison(rule: Rule) {
    return firstComparison(this.composerFor(rule).where);
  }

  releaseLabel(mode: Composer['release']['mode']) {
    return releaseOptions.find((option) => option.mode === mode)?.label ?? mode;
  }

  selectScenarioStage(rule: Rule, stage: ScenarioStage) {
    if (rule.uid) this.scenarioSelection.set({ ruleId: rule.uid, stage });
  }

  canDropOnStage(stage: RuleStage, composer: Composer) {
    const block = this.draggingBlock();
    return !!block && acceptsStageBlock(stage, composer, block);
  }

  overScenarioStage(event: DragEvent, stage: RuleStage, composer: Composer) {
    if (this.canDropOnStage(stage, composer)) this.overBlock(event);
  }

  dropOnScenarioStage(event: DragEvent, stage: RuleStage, rule: Rule) {
    const block = this.draggingBlock();
    if (
      !rule.uid || !block || !event.dataTransfer?.types.includes(blockType) ||
      !acceptsStageBlock(stage, this.composerFor(rule), block)
    ) return;
    event.preventDefault();
    this.draggingBlock.set(null);
    this.selectScenarioStage(rule, stage);

    const projectId = this.project().id;
    afterNextRender(() => {
      const inspector = this.graphComposer();
      const selection = this.scenarioSelection();
      if (
        inspector && this.project().id === projectId && inspector.ruleId() === rule.uid &&
        selection?.ruleId === rule.uid && selection?.stage === stage
      ) {
        inspector.applyStageBlock(stage, block);
      }
    }, { injector: this.injector });
  }

  startScenarioPan(event: PointerEvent, viewport: HTMLElement) {
    if (
      event.pointerType === 'touch' || event.button > 1 ||
      (event.target instanceof Element && event.target.closest('button'))
    ) return;
    if (viewport.scrollWidth <= viewport.clientWidth && viewport.scrollHeight <= viewport.clientHeight)
      return;
    event.preventDefault();
    viewport.setPointerCapture(event.pointerId);
  }

  panScenario(event: PointerEvent, viewport: HTMLElement) {
    if (!viewport.hasPointerCapture(event.pointerId)) return;
    viewport.scrollBy(-event.movementX, -event.movementY);
  }

  openRule(index: number) {
    const identity = this.project().rules[index]?.uid;
    if (!identity) return;
    this.graphView.set(false);
    requestAnimationFrame(() => {
      const rule = document.getElementById(`scenario-rule-${identity}`);
      rule?.focus({ preventScroll: true });
      rule?.scrollIntoView({ block: 'nearest' });
    });
  }

  toggleTheme() {
    this.dark.update((value) => !value);
    const theme = this.dark() ? 'dark' : 'light';
    document.documentElement.dataset['theme'] = theme;
    localStorage.setItem('paos-theme', theme);
  }

  async check() {
    const index = ++this.validationId;
    try {
      const result = await this.post<Validation>('validate', this.project());
      if (index === this.validationId) this.validation.set(result);
    } catch (error) {
      if (index === this.validationId) this.error(error);
    }
  }

  async save(showToast = true) {
    if (this.saving()) return false;
    this.saving.set(true);
    const snapshot = this.project();
    try {
      if (!snapshot.name.trim()) throw new Error('Enter a project name before saving.');
      const saved = await this.post<Project>('projects/save', snapshot);
      const unchanged = this.project() === snapshot;
      this.project.update((current) =>
        unchanged
          ? saved
          : {
              ...current,
              id: saved.id,
              updated: saved.updated,
              expected_revision: saved.expected_revision,
            },
      );
      this.dirty.set(!unchanged);
      this.recent.update((items) => [saved, ...items.filter((item) => item.id !== saved.id)]);
      if (this.history()) void this.loadHistory();
      if (saved.id && this.project().id === saved.id) await this.workspaceDesk()?.refresh();
      if (showToast) this.notify('Project saved');
      return true;
    } catch (error) {
      this.error(error);
      return false;
    } finally {
      this.saving.set(false);
    }
  }

  showNew(template: Template | null = null) {
    this.pickedTemplate.set(template);
    this.newName = template?.projectName ?? template?.name ?? '';
    this.modal.set('new');
  }

  async create() {
    const name = this.newName.trim();
    if (!name || this.loading()) return;
    this.loading.set(true);
    try {
      if (this.dirty() && !(await this.save(false))) return;
      const fresh = await this.post<Project>('projects/new', {
        template: this.pickedTemplate()?.id,
      });
      this.replaceProject({ ...fresh, name });
      this.resetViews();
      this.dirty.set(true);
      await this.save(false);
      this.modal.set(null);
      this.go(this.pickedTemplate() ? 'scenario' : 'boards');
      await this.check();
    } catch (error) {
      this.error(error);
    } finally {
      this.loading.set(false);
    }
  }

  async open(project: Project) {
    if (this.dirty() && !(await this.save(false))) return;
    this.replaceProject(this.recent().find((item) => item.id === project.id) ?? project);
    this.resetViews();
    this.dirty.set(false);
    this.go('boards');
    await this.check();
  }

  async importProject(event: Event) {
    const target = event.target as HTMLInputElement;
    const file = target.files?.[0];
    target.value = '';
    if (!file) return;
    try {
      if (file.size > 100_000) throw new Error('Choose a project JSON under 100 KB.');
      const document = JSON.parse(await file.text()) as Project;
      const imported: Project = {
        ...document,
        id: undefined,
        updated: undefined,
        expected_revision: undefined,
        confirmations: [],
      };
      const result = await this.post<Validation>('validate', imported);
      if (result.errors.length) throw new Error(result.errors.join(' '));
      if (this.dirty() && !(await this.save(false))) return;
      this.replaceProject(imported);
      this.resetViews();
      this.validation.set(result);
      this.dirty.set(true);
      await this.save(false);
      this.go('wiring');
      this.notify('Project imported');
    } catch (error) {
      this.error(error);
    }
  }

  exportProject() {
    const { id, updated, ...current } = this.project();
    this.download(
      new Blob([JSON.stringify(current, null, 2)], { type: 'application/json' }),
      'pa-os-project.json',
    );
  }

  async installScenario(event: Event) {
    const target = event.target as HTMLInputElement;
    const file = target.files?.[0];
    target.value = '';
    if (!file) return;
    try {
      if (file.size > 100_000) throw new Error('Choose a signed scenario package under 100 KB.');
      await this.post('packages/scenario', JSON.parse(await file.text()));
      this.catalog.set(await this.get<Catalog>('catalog'));
      this.notify('Signed scenario installed');
    } catch (error) {
      this.error(error);
    }
  }

  private resetViews() {
    this.history.set(null);
    this.gpsReplay.set(null);
    this.displayPreview.set({ matched: false, values: {} });
    this.stimuli.set([]);
    this.simulation.set(null);
  }

  async loadHistory() {
    const id = this.project().id;
    if (!id) return;
    try {
      const revisions = await this.get<ProjectRevision[]>(`projects/${id}/history`);
      if (this.project().id === id) this.history.set(revisions);
    } catch (error) {
      this.error(error);
    }
  }

  async restore(item: ProjectRevision) {
    if (item.project.id !== this.project().id || this.saving()) return;
    if (this.dirty() && !(await this.save(false))) return;
    this.replaceProject({
      ...item.project,
      confirmations: [],
      expected_revision: this.project().expected_revision,
    });
    this.stimuli.set([]);
    this.simulation.set(null);
    this.dirty.set(true);
    if (await this.save(false)) this.notify('Saved revision restored');
    await this.check();
  }

  async exportReport() {
    try {
      const response = await this.request('report', this.project());
      this.download(await response.blob(), 'pa-os-engineering-report.json');
    } catch (error) {
      this.error(error);
    }
  }

  exportWiring() {
    const source = this.wiringSvg()?.nativeElement;
    if (!source) return;
    const svg = source.cloneNode(true) as SVGSVGElement;
    const properties = [
      'fill',
      'stroke',
      'stroke-width',
      'font-family',
      'font-size',
      'font-weight',
    ];
    const originals = source.querySelectorAll('path, rect, circle, text');
    svg.querySelectorAll<SVGElement>('path, rect, circle, text').forEach((element, index) => {
      const style = getComputedStyle(originals[index]);
      for (const property of properties)
        element.style.setProperty(property, style.getPropertyValue(property));
    });
    const xml = new XMLSerializer().serializeToString(svg);
    this.download(new Blob([xml], { type: 'image/svg+xml;charset=utf-8' }), 'pa-os-wiring.svg');
  }

  printWiring() {
    window.print();
  }

  async refreshDevices() {
    try {
      this.deviceInventory.set(await this.get<DeviceInventory>('devices'));
    } catch (error) {
      this.error(error);
    }
  }

  get canRollback() {
    return (
      this.deviceInventory()?.devices.some(
        (device) =>
          device.port === this.port() &&
          device.attempts.some(
            (attempt) =>
              attempt.project_id === this.project().id &&
              attempt.state === 'verified' &&
              attempt.topology === device.topology &&
              attempt.desired !== device.reported,
          ),
      ) ?? false
    );
  }

  exampleInputs() {
    this.simulation.set(null);
    const rule = this.project().rules[0];
    const condition = rule ? this.ruleComparison(rule) : undefined;
    const sensor = this.hardware(condition?.source ?? '') ?? this.sensors[0];
    if (!sensor?.metric) {
      this.stimuli.set([]);
      return;
    }
    const [low, high] = sensor.metric.range;
    const sample = this.project().interval || 200;
    const loss = 6 * sample;
    this.duration = Math.min(600000, loss + (rule?.holdMs || 1000) + 3 * sample);
    const [before, inside] = condition?.op === 'lt' ? [high, low] : [low, high];
    this.stimuli.set([
      { at: 0, sensor: sensor.id, value: before },
      { at: 3 * sample, sensor: sensor.id, value: inside },
      { at: loss, sensor: sensor.id, value: null },
    ]);
  }

  addInput() {
    const sensor = this.sensors[0];
    if (!sensor?.metric) return;
    this.stimuli.update((rows) => [
      ...rows,
      { at: 0, sensor: sensor.id, value: sensor.metric!.range[0] },
    ]);
    this.simulation.set(null);
  }

  updateInput(index: number, patch: Partial<Stimulus>) {
    this.stimuli.update((rows) =>
      rows.map((item, row) => (row === index ? { ...item, ...patch } : item)),
    );
    this.simulation.set(null);
  }

  deleteInput(index: number) {
    this.stimuli.update((rows) => rows.filter((_, row) => row !== index));
    this.simulation.set(null);
  }

  async runSimulation() {
    if (this.simulationBusy()) return;
    this.simulationBusy.set(true);
    this.simulation.set(null);
    this.traceCursor.set(null);
    this.banner.set('');
    const project = this.project();
    const inputs = this.stimuli();
    const duration = this.duration;
    try {
      const result = await this.post<Simulation>('simulate', { project, inputs, duration });
      if (project === this.project() && inputs === this.stimuli() && duration === this.duration)
        this.simulation.set(result);
    } catch (error) {
      if (project === this.project() && inputs === this.stimuli() && duration === this.duration)
        this.error(error);
    } finally {
      this.simulationBusy.set(false);
    }
  }

  showValues(values: Record<string, number | null>, inactive: string) {
    return (
      Object.entries(values)
        .map(([id, value]) => {
          const module = this.hardware(id);
          const unit = module?.metric?.unit || module?.action?.unit;
          const reading = value === null ? inactive : `${value}${unit ? ' ' + unit : ''}`;
          return `${module?.name ?? id} · ${reading}`;
        })
        .join(' / ') || '—'
    );
  }

  async exportSource() {
    try {
      const response = await this.request('source', this.project());
      this.download(await response.blob(), 'pa-os-firmware.zip');
    } catch (error) {
      this.error(error);
    }
  }

  async refreshPorts(showFeedback = true) {
    try {
      const ports = await this.get<Port[]>('ports');
      this.ports.set(ports);
      if (!ports.some((item) => item.path === this.port())) {
        this.port.set(ports.length === 1 ? ports[0].path : '');
      }
      if (showFeedback)
        this.notify(
          ports.length ? `${ports.length} serial port(s) detected` : 'No serial ports detected',
        );
    } catch (error) {
      if (showFeedback) this.error(error);
    }
  }

  async runSourceJob(request: SourceJob) {
    if (this.loading()) return;
    this.loading.set(true);
    try {
      if (!(await this.save(false))) return;
      this.job.set(
        await this.post<Job>('job', {
          ...request,
          project: this.project(),
          port: this.port() || this.monitor()?.port,
          device_id: this.monitor()?.device?.id,
        }),
      );
    } catch (error) {
      this.error(error);
    } finally {
      this.loading.set(false);
    }
  }
  resetConfirmed = false;
  async run(action: Action) {
    if (this.loading()) return;
    if (action === 'reset' && !this.resetConfirmed) return;
    this.loading.set(true);
    this.banner.set('');
    try {
      if (!(await this.save(false))) return;
      this.job.set(
        await this.post<Job>('job', {
          action,
          project: this.project(),
          port: this.port(),
          ...(action === 'reset'
            ? { confirmed: this.resetConfirmed, device_id: this.monitor()?.device?.id }
            : {}),
        }),
      );
    } catch (error) {
      this.error(error);
    } finally {
      this.loading.set(false);
      this.resetConfirmed = false;
    }
  }

  async serial(connect: boolean) {
    try {
      await this.post('monitor', { port: connect ? this.port() : null });
      this.monitor.set(await this.get<Monitor>('monitor'));
    } catch (error) {
      this.error(error);
    }
  }

  private async refreshCommissioning() {
    const project = this.project();
    const port = this.port();
    try {
      const result = await this.post<WorkspaceStatus>('commissioning', { project, port });
      if (this.project() === project && this.port() === port) this.commissioning.set(result);
    } catch (error) {
      this.error(error);
    }
  }

  async pulseLed() {
    try {
      await this.post('commissioning/led', { project: this.project(), port: this.port() });
      await this.refreshCommissioning();
    } catch (error) {
      this.error(error);
    }
  }

  calibrationLimit(metric: Capability) {
    return Math.min(100, (metric.range[1] - metric.range[0]) / 4);
  }

  setCalibration(sensor: string, offset: number | null) {
    const calibration = { ...this.project().calibration };
    if (offset === null || offset === 0) delete calibration[sensor];
    else calibration[sensor] = offset;
    this.edit({ calibration });
  }

  exportCommissioning() {
    const snapshot = {
      project: this.project().name,
      board: this.project().board,
      collectedAt: new Date().toISOString(),
      revisions: this.validation()?.revisions,
      image: this.job()?.imageRevision ?? null,
      serialObservation: this.commissioning(),
      runtime: this.monitor()?.device ?? null,
      serialLog: this.monitor()?.lines ?? [],
    };
    this.download(
      new Blob([JSON.stringify(snapshot, null, 2)], { type: 'application/json' }),
      'pa-os-commissioning-evidence.json',
    );
  }

  private async poll() {
    try {
      if (this.page() === 'display') {
        const project = this.project();
        const preview = await this.post<{
          matched: boolean;
          values: Record<string, number | null>;
        }>('display/preview', project);
        if (this.project() === project) this.displayPreview.set(preview);
      }
      if (this.page() === 'gps')
        this.gps.set(await this.post<Record<string, any>>('gps', this.project()));
      if (this.page() === 'commission') {
        await Promise.all([this.refreshPorts(false), this.refreshCommissioning()]);
      }
      if (
        this.page() === 'monitor' ||
        this.page() === 'deploy' ||
        this.page() === 'commission' ||
        this.page() === 'ide'
      ) {
        const [job, monitor] = await Promise.all([
          this.get<Job | null>('job'),
          this.get<Monitor>('monitor'),
        ]);
        if (
          this.page() === 'deploy' &&
          (job?.state !== this.job()?.state || !this.deviceInventory())
        ) {
          void this.refreshDevices();
        }
        this.job.set(job);
        this.monitor.set(monitor);
      }
    } catch {
      if (this.page() === 'display') this.displayPreview.set({ matched: false, values: {} });
    }
  }

  private async request(endpoint: string, data?: unknown) {
    const response = await fetch(
      `/api/${endpoint}`,
      data === undefined
        ? undefined
        : {
            method: 'POST',
            headers: { 'Content-Type': 'application/json' },
            body: JSON.stringify(data),
          },
    );
    if (!response.ok) {
      const payload = await response.json().catch(() => null);
      throw new Error(payload?.error ?? 'The local PA-OS service is unavailable.');
    }
    return response;
  }
  private async get<T>(endpoint: string): Promise<T> {
    return (await this.request(endpoint)).json();
  }
  private async post<T = unknown>(endpoint: string, data: unknown): Promise<T> {
    return (await this.request(endpoint, data)).json();
  }
  private error(error: unknown) {
    this.banner.set(
      error instanceof Error ? error.message : 'Something went wrong with the local service.',
    );
  }
  private notify(message: string) {
    this.toast.set(message);
    clearTimeout(this.toastId);
    this.toastId = setTimeout(() => this.toast.set(''), 3400);
  }
  private download(blob: Blob, filename: string) {
    const url = URL.createObjectURL(blob);
    const anchor = document.createElement('a');
    anchor.href = url;
    anchor.download = filename;
    anchor.click();
    setTimeout(() => URL.revokeObjectURL(url), 1000);
  }
}
