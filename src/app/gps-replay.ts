import { Component, OnDestroy, computed, effect, input, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';

export type ReplayFrame = {
  at: number;
  elapsed: number;
  state: string;
  latitude: number | null;
  longitude: number | null;
  segment: number | null;
  speed: number | null;
  distance: number | null;
  moving: number | null;
  movement_started: number | null;
  movement_stopped: number | null;
  distance_event: number | null;
};
export type GpsReplayData = {
  mode: string;
  frames: ReplayFrame[];
  duration_ms: number;
  distance_metres: number;
};

@Component({
  selector: 'pa-gps-replay',
  standalone: true,
  imports: [FormsModule],
  template: `
    <h3>Recorded telemetry replay</h3>
    <p>Local route projection in metres. Playback does not control hardware.</p>
    @if (data().frames.length) {
      <div class="controls">
        <button class="button neutral" (click)="toggle()">
          {{ playing() ? 'Pause replay' : 'Play replay' }}
        </button>
        <button class="button neutral" (click)="seek(0)">Restart replay</button>
        <label
          >Replay speed
          <select [ngModel]="speed" (ngModelChange)="setSpeed($event)">
            <option [ngValue]="1">1x</option>
            <option [ngValue]="10">10x</option>
            <option [ngValue]="100">100x</option>
          </select></label
        >
        <label
          >Recorded frame
          <input
            aria-label="Recorded frame"
            type="range"
            min="0"
            [max]="data().frames.length - 1"
            [ngModel]="index()"
            (ngModelChange)="seek(+$event)"
        /></label>
      </div>
      @if (current(); as frame) {
        <p role="status">
          Frame {{ index() + 1 }} / {{ data().frames.length }} · {{ frame.state }} ·
          {{ frame.elapsed / 1000 }} s · {{ frame.speed ?? 'Unavailable' }} m/s ·
          {{ frame.distance ?? 'Unavailable' }} m
        </p>
        <p>
          Moving {{ frame.moving ?? 'Unavailable' }} · Started
          {{ frame.movement_started ?? 'Unavailable' }} · Stopped
          {{ frame.movement_stopped ?? 'Unavailable' }} · Distance event
          {{ frame.distance_event ?? 'Unavailable' }}
        </p>
      }
      <svg viewBox="0 0 600 320" role="img" aria-label="Recorded GPS path">
        <rect width="600" height="320" fill="var(--surface, #10151d)" />
        @for (path of route().paths; track $index) {
          <polyline [attr.points]="path" fill="none" stroke="#4fbaeb" stroke-width="2" />
        }
        @if (marker(); as point) {
          <circle [attr.cx]="point.x" [attr.cy]="point.y" r="5" fill="#f2b84b" />
        }
      </svg>
      <p>
        {{ data().distance_metres.toFixed(1) }} m sampled route · gaps and device/revision changes
        split the path.
      </p>
    } @else {
      <p>No recorded GPS observations for this topology.</p>
    }
  `,
  styles: [
    `
      :host {
        display: block;
        margin-top: 1rem;
      }
      svg {
        width: 100%;
        max-height: 360px;
        border: 1px solid #657080;
        border-radius: 8px;
      }
      .controls {
        display: flex;
        gap: 1rem;
        flex-wrap: wrap;
      }
      label {
        display: flex;
        gap: 0.5rem;
        align-items: center;
      }
    `,
  ],
})
export class GpsReplay implements OnDestroy {
  readonly data = input.required<GpsReplayData>();
  readonly index = signal(0);
  readonly playing = signal(false);
  readonly current = computed(() => this.data().frames[this.index()]);
  speed = 1;
  private timer?: ReturnType<typeof setInterval>;
  private wallStart = 0;
  private replayStart = 0;
  readonly route = computed(() => {
    const points: ({ x: number; y: number; segment: number } | null)[] = [];
    let previousLongitude: number | null = null;
    const valid = this.data().frames.find((frame) => frame.segment !== null);
    const latitude = valid?.latitude ?? 0;
    for (const frame of this.data().frames) {
      if (frame.segment === null || frame.latitude === null || frame.longitude === null) {
        points.push(null);
        previousLongitude = null;
        continue;
      }
      let longitude = frame.longitude;
      if (previousLongitude !== null) {
        while (longitude - previousLongitude > 180) longitude -= 360;
        while (longitude - previousLongitude < -180) longitude += 360;
      }
      previousLongitude = longitude;
      points.push({
        x: longitude * Math.cos((latitude * Math.PI) / 180) * 111195,
        y: -frame.latitude * 111195,
        segment: frame.segment,
      });
    }
    const accepted = points.filter((point): point is NonNullable<typeof point> => point !== null);
    const xs = accepted.map((p) => p.x),
      ys = accepted.map((p) => p.y);
    const minX = Math.min(...xs, 0),
      minY = Math.min(...ys, 0);
    // Centre a bounded local projection; no external map or location request.
    const originX = accepted.length ? Math.min(...xs) : minX,
      originY = accepted.length ? Math.min(...ys) : minY;
    const scale = Math.min(
      560 / Math.max(1, Math.max(...xs, originX) - originX),
      280 / Math.max(1, Math.max(...ys, originY) - originY),
    );
    const mapped = points.map((point) =>
      point
        ? { ...point, x: 20 + (point.x - originX) * scale, y: 20 + (point.y - originY) * scale }
        : null,
    );
    const groups = new Map<number, string[]>();
    for (const point of mapped)
      if (point) {
        const group = groups.get(point.segment) ?? [];
        group.push(`${point.x},${point.y}`);
        groups.set(point.segment, group);
      }
    return { points: mapped, paths: [...groups.values()].map((group) => group.join(' ')) };
  });
  readonly marker = computed(() => this.route().points[this.index()]);
  constructor() {
    effect(() => {
      this.data();
      this.pause();
      this.index.set(0);
    });
  }
  seek(index: number) {
    this.pause();
    this.index.set(Math.max(0, Math.min(this.data().frames.length - 1, index)));
  }
  setSpeed(speed: number) {
    const running = this.playing();
    this.pause();
    this.speed = speed;
    if (running) this.toggle();
  }
  toggle() {
    if (this.playing()) {
      this.pause();
      return;
    }
    if (this.index() >= this.data().frames.length - 1) this.index.set(0);
    this.wallStart = performance.now();
    this.replayStart = this.current()?.elapsed ?? 0;
    this.playing.set(true);
    this.timer = setInterval(() => {
      const elapsed = this.replayStart + (performance.now() - this.wallStart) * this.speed;
      let next = this.index();
      const frames = this.data().frames;
      while (next + 1 < frames.length && frames[next + 1].elapsed <= elapsed) next++;
      this.index.set(next);
      if (next >= frames.length - 1) this.pause();
    }, 100);
  }
  private pause() {
    if (this.timer) clearInterval(this.timer);
    this.timer = undefined;
    this.playing.set(false);
  }
  ngOnDestroy() {
    this.pause();
  }
}
