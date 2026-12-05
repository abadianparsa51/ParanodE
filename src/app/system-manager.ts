import { FormsModule } from '@angular/forms';
import type { WorkspacePreferences } from './preferences';
import { Component, OnInit, OnDestroy, input, output, signal } from '@angular/core';
import { DatePipe, DecimalPipe } from '@angular/common';
import {
  Archive,
  HardDrive,
  LucideAngularModule,
  Network,
  RefreshCw,
  SquareTerminal,
  Usb,
} from 'lucide-angular';

type SystemStatus = {
  environment: 'live' | 'host';
  distribution: string;
  kernel: string;
  architecture: string;
  logical_cpus: number | null;
  service_uptime_seconds: number;
  memory: { total_bytes: number; available_bytes: number } | null;
  interfaces:
    | { name: string; state: string; carrier: boolean | null; default_routes: string[] }[]
    | null;
  core_log: { state: 'available' | 'unavailable'; lines: string[] };
};
type DisplayMode = {
  width: number;
  height: number;
  refresh: number;
  current: boolean;
  preferred: boolean;
};
type HostControls = {
  available: boolean;
  reason?: string;
  errors?: Record<string, string>;
  devices: { interface: string; type: string; state: string; connection: string }[];
  connections: { uuid: string; name: string; type: string; interface: string }[];
  displays: {
    name: string;
    description: string;
    enabled: boolean;
    scale: number;
    transform: string;
    modes: DisplayMode[];
  }[];
  pending_display: { token: string; seconds: number } | null;
};
type Backup = { name: string; bytes: number; created_ms: number };
type StorageStatus = {
  total_bytes: number;
  used_bytes: number;
  free_bytes: number;
  database: 'ok' | 'check-failed' | 'unavailable' | 'not-created';
  backups: Backup[];
};

@Component({
  selector: 'pa-system-manager',
  imports: [DatePipe, DecimalPipe, LucideAngularModule, FormsModule],
  templateUrl: './system-manager.html',
  styleUrl: './system-manager.css',
})
export class SystemManager implements OnInit, OnDestroy {
  readonly initialPreferences = input<WorkspacePreferences | null>(null);
  readonly preferenceChange = output<WorkspacePreferences>();
  readonly preferences = signal<WorkspacePreferences | null>(null);
  readonly controls = signal<HostControls | null>(null);
  readonly controlBusy = signal(false);
  readonly controlError = signal('');
  readonly controlMessage = signal('');
  readonly remaining = signal(0);
  locale: 'en' | 'fa' = 'en';
  experience: 'guided' | 'standard' | 'expert' = 'standard';
  connectionUuid = '';
  ipMethod: 'auto' | 'manual' = 'auto';
  ipAddress = '';
  ipGateway = '';
  ipDns = '';
  wifiInterface = '';
  wifiSsid = '';
  wifiSecurity: 'open' | 'wpa-psk' | 'sae' = 'wpa-psk';
  wifiPassword = '';
  readonly accessPoints = signal<
    { ssid: string; signal: number; security: string; current: boolean }[]
  >([]);
  displayOutput = '';
  displayMode = '';
  displayScale = 1;
  displayTransform = 'normal';
  powerConfirmed = false;
  private countdown?: ReturnType<typeof setInterval>;
  readonly transforms = [
    'normal',
    '90',
    '180',
    '270',
    'flipped',
    'flipped-90',
    'flipped-180',
    'flipped-270',
  ];
  readonly usbCount = signal<number | null>(null);
  readonly openBoards = output<void>();
  readonly icons = { Archive, HardDrive, Network, RefreshCw, SquareTerminal, Usb };
  readonly system = signal<SystemStatus | null>(null);
  readonly storage = signal<StorageStatus | null>(null);
  readonly loading = signal(false);
  readonly backingUp = signal(false);
  readonly systemError = signal('');
  readonly storageError = signal('');
  readonly backupMessage = signal('');
  readonly databaseStatus = {
    ok: 'Database check passed',
    'check-failed': 'Database integrity check failed',
    unavailable: 'Database check unavailable',
    'not-created': 'Database has not been created',
  };

  ngOnInit() {
    const preferences = this.initialPreferences();
    if (preferences) this.setPreferences(preferences);
    this.countdown = setInterval(() => {
      if (this.remaining() > 0) {
        this.remaining.update((value) => value - 1);
        if (this.remaining() === 0) void this.loadControls();
      }
    }, 1000);
    void this.refresh();
  }
  ngOnDestroy() {
    clearInterval(this.countdown);
  }
  private setPreferences(value: WorkspacePreferences) {
    this.preferences.set(value);
    this.locale = value.locale;
    this.experience = value.experience;
  }
  async savePreferences(finish = false) {
    const current = this.preferences();
    if (!current || this.controlBusy()) return;
    this.controlBusy.set(true);
    this.controlError.set('');
    try {
      const value = await this.request<WorkspacePreferences>('system/preferences', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          expected_revision: current.revision,
          locale: this.locale,
          experience: this.experience,
          firstBootComplete: finish || current.firstBootComplete,
        }),
      });
      this.setPreferences(value);
      this.preferenceChange.emit(value);
      this.controlMessage.set(
        finish ? 'First boot setup completed.' : 'Workspace preferences saved.',
      );
    } catch (error) {
      this.controlError.set(
        error instanceof Error ? error.message : 'Preferences could not be saved.',
      );
    } finally {
      this.controlBusy.set(false);
    }
  }
  async loadControls() {
    try {
      const previous = this.controls()?.pending_display;
      const controls = await this.request<HostControls>('system/control');
      this.controls.set(controls);
      if (previous && !controls.pending_display) {
        this.selectDisplay(this.displayOutput);
        this.controlMessage.set('Display trial ended. Current settings loaded.');
      }
      this.remaining.set(controls.pending_display?.seconds ?? 0);
      if (!this.wifiInterface)
        this.wifiInterface = controls.devices.find((item) => item.type === 'wifi')?.interface ?? '';
      if (!controls.displays.some((output) => output.name === this.displayOutput))
        this.selectDisplay(controls.displays.find((output) => output.enabled)?.name ?? '');
    } catch {
      this.controls.set(null);
      this.remaining.set(0);
    }
  }
  private async control(payload: Record<string, unknown>) {
    return this.request<Record<string, unknown>>('system/control', {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    });
  }
  private async operate(payload: Record<string, unknown>, message: string) {
    if (this.controlBusy()) return;
    this.controlBusy.set(true);
    this.controlError.set('');
    this.controlMessage.set('');
    try {
      await this.control(payload);
      await this.loadControls();
      this.controlMessage.set(message);
    } catch (error) {
      this.controlError.set(
        error instanceof Error ? error.message : 'The system operation failed.',
      );
    } finally {
      this.controlBusy.set(false);
    }
  }
  async selectConnection(identifier: string) {
    this.connectionUuid = identifier;
    if (!identifier) return;
    this.controlBusy.set(true);
    this.controlError.set('');
    try {
      const result = (await this.control({ action: 'network-detail', uuid: identifier })) as {
        configuration: Record<string, string>;
      };
      const values = result.configuration;
      this.ipMethod = values['ipv4.method'] === 'manual' ? 'manual' : 'auto';
      this.ipAddress = values['ipv4.addresses'];
      this.ipGateway = values['ipv4.gateway'];
      this.ipDns = values['ipv4.dns'];
    } catch (error) {
      this.controlError.set(
        error instanceof Error ? error.message : 'Network configuration is unavailable.',
      );
    } finally {
      this.controlBusy.set(false);
    }
  }
  async applyNetwork() {
    await this.operate(
      {
        action: 'network-apply',
        uuid: this.connectionUuid,
        method: this.ipMethod,
        address: this.ipMethod === 'manual' ? this.ipAddress : '',
        gateway: this.ipMethod === 'manual' ? this.ipGateway : '',
        dns: this.ipMethod === 'manual' ? this.ipDns : '',
      },
      'NetworkManager confirmed connection activation.',
    );
  }
  async scanWifi() {
    if (this.controlBusy()) return;
    this.controlBusy.set(true);
    this.controlError.set('');
    try {
      const result = (await this.control({
        action: 'wifi-scan',
        interface: this.wifiInterface,
      })) as {
        access_points: { ssid: string; signal: number; security: string; current: boolean }[];
      };
      this.accessPoints.set(result.access_points);
    } catch (error) {
      this.controlError.set(error instanceof Error ? error.message : 'Wi-Fi scan failed.');
    } finally {
      this.controlBusy.set(false);
    }
  }
  async joinWifi() {
    try {
      await this.operate(
        {
          action: 'wifi-join',
          interface: this.wifiInterface,
          ssid: this.wifiSsid,
          security: this.wifiSecurity,
          password: this.wifiSecurity === 'open' ? '' : this.wifiPassword,
        },
        'NetworkManager confirmed Wi-Fi activation.',
      );
    } finally {
      this.wifiPassword = '';
    }
  }
  get selectedOutput() {
    return this.controls()?.displays.find((output) => output.name === this.displayOutput);
  }
  modeKey(mode: DisplayMode) {
    return `${mode.width}x${mode.height}@${mode.refresh}`;
  }
  selectDisplay(name: string) {
    this.displayOutput = name;
    const output = this.selectedOutput;
    if (!output) return;
    const mode =
      output.modes.find((mode) => mode.current) ??
      output.modes.find((mode) => mode.preferred) ??
      output.modes[0];
    this.displayMode = mode ? this.modeKey(mode) : '';
    this.displayScale = output.scale;
    this.displayTransform = output.transform;
  }
  async applyDisplay() {
    const mode = this.selectedOutput?.modes.find((mode) => this.modeKey(mode) === this.displayMode);
    if (!mode) return;
    await this.operate(
      {
        action: 'display-apply',
        configuration: {
          output: this.displayOutput,
          width: mode.width,
          height: mode.height,
          refresh: mode.refresh,
          scale: this.displayScale,
          transform: this.displayTransform,
        },
      },
      'Display trial active. Keep it before the timer expires or it will revert.',
    );
  }
  async confirmDisplay() {
    const token = this.controls()?.pending_display?.token;
    if (token)
      await this.operate(
        { action: 'display-confirm', token },
        'Display settings confirmed and saved.',
      );
  }
  async revertDisplay() {
    await this.operate({ action: 'display-revert' }, 'Previous display settings restored.');
    this.selectDisplay(this.displayOutput);
  }
  async power(operation: 'reboot' | 'poweroff') {
    if (!this.powerConfirmed) return;
    try {
      await this.operate(
        { action: 'power', operation, confirmed: true },
        operation === 'reboot' ? 'System reboot requested.' : 'System poweroff requested.',
      );
    } finally {
      this.powerConfirmed = false;
    }
  }

  async refresh() {
    if (this.loading()) return;
    this.loading.set(true);
    this.systemError.set('');
    this.storageError.set('');
    const [system, storage, ports, preferences] = await Promise.allSettled([
      this.request<SystemStatus>('system/status'),
      this.request<StorageStatus>('storage'),
      this.request<{ path: string }[]>('ports'),
      this.request<WorkspacePreferences>('system/preferences'),
      this.loadControls(),
    ]);
    this.system.set(system.status === 'fulfilled' ? system.value : null);
    this.storage.set(storage.status === 'fulfilled' ? storage.value : null);
    this.usbCount.set(ports.status === 'fulfilled' ? ports.value.length : null);
    if (preferences.status === 'fulfilled') {
      const current = this.preferences();
      if (
        !current ||
        (preferences.value.revision >= current.revision &&
          this.locale === current.locale &&
          this.experience === current.experience)
      )
        this.setPreferences(preferences.value);
    }
    if (system.status === 'rejected') this.systemError.set('System diagnostics are unavailable.');
    if (storage.status === 'rejected') this.storageError.set('Storage status is unavailable.');
    this.loading.set(false);
  }

  async createBackup() {
    if (this.backingUp()) return;
    this.backingUp.set(true);
    this.backupMessage.set('');
    this.storageError.set('');
    try {
      const snapshot = await this.request<Backup>('storage/backup', {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({}),
      });
      this.backupMessage.set(`Saved ${snapshot.name}.`);
      this.storage.update(
        (current) => current && { ...current, backups: [snapshot, ...current.backups] },
      );
      this.storage.set(await this.request<StorageStatus>('storage'));
    } catch (error) {
      this.storageError.set(
        error instanceof Error ? error.message : 'Workspace backup could not be saved.',
      );
    } finally {
      this.backingUp.set(false);
    }
  }

  backupPath(name: string) {
    return '/api/storage/backup/' + encodeURIComponent(name);
  }

  gibibytes(bytes: number) {
    return bytes / 1024 ** 3;
  }

  private async request<T>(path: string, request?: RequestInit): Promise<T> {
    const response = await fetch(`/api/${path}`, request);
    if (!response.ok) {
      const problem = await response.json().catch(() => null);
      throw new Error(problem?.error || 'The local service could not complete the request.');
    }
    return response.json();
  }
}
