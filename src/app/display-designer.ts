import { Component, ElementRef, input, output, signal, viewChild } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { CdkDrag, CdkDragEnd } from '@angular/cdk/drag-drop';
import { Sensor } from './rule-composer';

export type DisplayWidget = {
  id: string;
  type: 'text' | 'metric' | 'bitmap' | 'rect' | 'line' | 'ellipse' | 'bar';
  text: string;
  source?: string;
  x: number;
  y: number;
  color: string;
  scale: number;
  decimals?: number;
  font?: 'standard' | 'bold' | 'compact';
  filled?: boolean;
  width?: number;
  height?: number;
  data?: string;
  format?: 'mono' | 'rgb565';
};
export type DisplayScreen = { name: string; background: string; widgets: DisplayWidget[] };
export type DisplayDesign = { active: number; screens: DisplayScreen[] };

@Component({
  selector: 'pa-display-designer',
  imports: [FormsModule, CdkDrag],
  templateUrl: './display-designer.html',
  styleUrl: './display-designer.css',
})
export class DisplayDesigner {
  readonly design = input<DisplayDesign>();
  readonly readDesign = input<(panel: string) => DisplayDesign | undefined>();
  readonly panel = input('st7735r-adafruit-358');
  readonly liveValues = input<Record<string, number | null>>({});
  readonly liveMatched = input(false);
  readonly live = signal(false);
  get panelHeight() {
    return this.panel().startsWith('ssd1306') ? 64 : 160;
  }
  get panelName() {
    return this.panel().startsWith('ssd1306')
      ? 'Adafruit 326 SSD1306 QT · 128 × 64'
      : 'Adafruit 358 ST7735R · 128 × 160';
  }
  readonly sources = input.required<Sensor[]>();
  readonly designChange = output<DisplayDesign>();
  readonly selected = signal('');
  readonly importError = signal('');
  imageFormat: 'mono' | 'rgb565' = 'rgb565';
  readonly canvas = viewChild<ElementRef<SVGSVGElement>>('canvas');
  private readonly empty: DisplayDesign = {
    active: 0,
    screens: [{ name: 'Screen 1', background: '#101820', widgets: [] }],
  };
  get current() {
    return this.readDesign()?.(this.panel()) ?? this.design() ?? this.empty;
  }
  get screen() {
    return this.current.screens[this.current.active];
  }
  get widget() {
    return this.screen.widgets.find((widget) => widget.id === this.selected());
  }

  changeScreen(patch: Partial<DisplayScreen>) {
    this.designChange.emit({
      ...this.current,
      screens: this.current.screens.map((screen, index) =>
        index === this.current.active ? { ...screen, ...patch } : screen,
      ),
    });
  }
  activate(index: number) {
    this.selected.set('');
    this.designChange.emit({ ...this.current, active: index });
  }
  addScreen() {
    if (this.current.screens.length >= 4) return;
    const screens = [
      ...this.current.screens,
      { name: 'Screen ' + (this.current.screens.length + 1), background: '#101820', widgets: [] },
    ];
    this.selected.set('');
    this.designChange.emit({ active: screens.length - 1, screens });
  }
  removeScreen() {
    if (this.current.screens.length <= 1) return;
    this.designChange.emit({
      active: 0,
      screens: this.current.screens.filter((_, i) => i !== this.current.active),
    });
    this.selected.set('');
  }
  addWidget(type: 'text' | 'metric' | 'rect' | 'line' | 'ellipse' | 'bar', x = 4, y = 4) {
    if (
      this.screen.widgets.length >= 12 ||
      ((type === 'metric' || type === 'bar') && !this.sources().length)
    )
      return;
    const widget: DisplayWidget = {
      id: crypto.randomUUID(),
      type,
      text: type === 'text' ? 'TEXT' : '',
      x: Math.max(0, Math.min(104, Math.round(x))),
      y: Math.max(0, Math.min(this.panelHeight - 10, Math.round(y))),
      color: '#ffffff',
      scale: 1,
      ...(['metric', 'bar'].includes(type) ? { source: this.sources()[0].id } : {}),
      ...(['rect', 'line', 'ellipse', 'bar'].includes(type)
        ? { width: 24, height: 10, filled: false }
        : {}),
    };
    this.changeScreen({ widgets: [...this.screen.widgets, widget] });
    this.selected.set(widget.id);
  }
  changeWidget(patch: Partial<DisplayWidget>) {
    this.changeScreen({
      widgets: this.screen.widgets.map((widget) =>
        widget.id === this.selected() ? { ...widget, ...patch } : widget,
      ),
    });
  }
  removeWidget() {
    this.changeScreen({
      widgets: this.screen.widgets.filter((widget) => widget.id !== this.selected()),
    });
    this.selected.set('');
  }
  start(event: DragEvent, type: string) {
    event.dataTransfer?.setData('application/x-paos-display-widget', type);
  }
  over(event: DragEvent) {
    if (event.dataTransfer?.types.includes('application/x-paos-display-widget'))
      event.preventDefault();
  }
  drop(event: DragEvent) {
    const type = event.dataTransfer?.getData('application/x-paos-display-widget');
    if (
      !['text', 'metric', 'battery', 'location', 'rect', 'line', 'ellipse', 'bar'].includes(
        type ?? '',
      )
    )
      return;
    event.preventDefault();
    const matrix = this.canvas()?.nativeElement.getScreenCTM();
    if (!matrix) return;
    const point = new DOMPoint(event.clientX, event.clientY).matrixTransform(matrix.inverse());
    if (type === 'battery' || type === 'location') this.addIcon(type, point.x, point.y);
    else
      this.addWidget(
        type as 'text' | 'metric' | 'rect' | 'line' | 'ellipse' | 'bar',
        point.x,
        point.y,
      );
  }
  move(event: CdkDragEnd, widget: DisplayWidget) {
    event.source.reset();
    const matrix = this.canvas()?.nativeElement.getScreenCTM();
    if (!matrix) return;
    const scale = Math.hypot(matrix.a, matrix.b);
    if (!scale) return;
    this.moveWidget(widget, event.distance.x / scale, event.distance.y / scale);
  }

  widgetKey(event: KeyboardEvent, widget: DisplayWidget) {
    if (event.altKey || event.ctrlKey || event.metaKey) return;
    if (event.key === 'Enter' || event.key === ' ') {
      event.preventDefault();
      this.selected.set(widget.id);
      return;
    }
    const step = event.shiftKey ? 8 : 1;
    switch (event.key) {
      case 'ArrowLeft': this.moveWidget(widget, -step, 0); break;
      case 'ArrowRight': this.moveWidget(widget, step, 0); break;
      case 'ArrowUp': this.moveWidget(widget, 0, -step); break;
      case 'ArrowDown': this.moveWidget(widget, 0, step); break;
      default: return;
    }
    event.preventDefault();
  }

  private moveWidget(widget: DisplayWidget, dx: number, dy: number) {
    const height = widget.scale * (widget.height ?? (widget.font === 'compact' ? 5 : 7));
    this.selected.set(widget.id);
    const x = Math.max(0, Math.min(127, Math.round(widget.x + dx)));
    const y = Math.max(0, Math.min(this.panelHeight - height, Math.round(widget.y + dy)));
    if (x !== widget.x || y !== widget.y) this.changeWidget({ x, y });
  }

  addBitmap(
    width: number,
    height: number,
    data: string,
    x = 4,
    y = 4,
    format: 'mono' | 'rgb565' = 'mono',
  ) {
    if (this.screen.widgets.length >= 12) return;
    const widget: DisplayWidget = {
      id: crypto.randomUUID(),
      type: 'bitmap',
      text: '',
      x: Math.max(0, Math.min(128 - width, Math.round(x))),
      y: Math.max(0, Math.min(this.panelHeight - height, Math.round(y))),
      color: '#ffffff',
      scale: 1,
      width,
      height,
      data,
      format,
    };
    this.changeScreen({ widgets: [...this.screen.widgets, widget] });
    this.selected.set(widget.id);
  }
  addIcon(icon: 'battery' | 'location', x = 4, y = 4) {
    this.addBitmap(8, 8, icon === 'battery' ? '187e424242427e00' : '3c428181423c1818', x, y);
  }
  private readonly bitmapCache = new WeakMap<DisplayWidget, string>();

  bitmapPreview(widget: DisplayWidget): string {
    const cached = this.bitmapCache.get(widget);
    if (cached !== undefined) return cached;
    const { data, width, height, format, color } = widget;
    if (!data || !width || !height) return '';

    const canvas = document.createElement('canvas');
    canvas.width = width;
    canvas.height = height;
    const context = canvas.getContext('2d');
    if (!context) return '';

    if (format === 'rgb565') {
      const image = context.createImageData(width, height);
      for (let index = 0; index < width * height; index++) {
        const word = parseInt(data.slice(index * 4, index * 4 + 4), 16);
        const offset = index * 4;
        image.data[offset] = Math.round(((word >> 11) * 255) / 31);
        image.data[offset + 1] = Math.round((((word >> 5) & 63) * 255) / 63);
        image.data[offset + 2] = Math.round(((word & 31) * 255) / 31);
        image.data[offset + 3] = 255;
      }
      context.putImageData(image, 0, 0);
    } else {
      context.fillStyle = color;
      for (let index = 0; index < width * height; index++) {
        const offset = Math.floor(index / 8) * 2;
        const byte = parseInt(data.slice(offset, offset + 2), 16);
        if (byte & (0x80 >> (index % 8))) {
          context.fillRect(index % width, Math.floor(index / width), 1, 1);
        }
      }
    }

    const preview = canvas.toDataURL();
    this.bitmapCache.set(widget, preview);
    return preview;
  }
  isDrawing(widget: DisplayWidget) {
    return ['rect', 'line', 'ellipse', 'bar'].includes(widget.type);
  }
  metricText(widget: DisplayWidget) {
    if (widget.type !== 'metric') return widget.text;
    if (!this.live()) return widget.text + '{' + widget.source + '}';
    const value = this.liveMatched() ? this.liveValues()[widget.source!] : null;
    return widget.text + (value == null ? '?' : value.toFixed(widget.decimals ?? 2));
  }
  barWidth(widget: DisplayWidget) {
    if (!this.live() || !this.liveMatched()) return 0;
    const value = this.liveValues()[widget.source!],
      source = this.sources().find((s) => s.id === widget.source);
    if (value == null || !source) return 0;
    const [low, high] = source.metric.range;
    return widget.width! * Math.max(0, Math.min(1, (value - low) / (high - low)));
  }
  async importImage(event: Event) {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    input.value = '';
    if (!file) return;
    this.importError.set('');
    if (file.size > 2 * 1024 * 1024) {
      this.importError.set('Choose an image under 2 MiB.');
      return;
    }
    let bitmap: ImageBitmap | undefined;
    try {
      bitmap = await createImageBitmap(file);
      const factor = Math.min(1, 64 / bitmap.width, Math.min(64, this.panelHeight) / bitmap.height);
      const width = Math.max(1, Math.round(bitmap.width * factor));
      const height = Math.max(1, Math.round(bitmap.height * factor));
      const canvas = document.createElement('canvas');
      canvas.width = width;
      canvas.height = height;
      const context = canvas.getContext('2d');
      if (!context) throw new Error('Image decoding is unavailable.');
      context.fillStyle = this.screen.background;
      context.fillRect(0, 0, width, height);
      context.drawImage(bitmap, 0, 0, width, height);
      const rgba = context.getImageData(0, 0, width, height).data;
      if (this.imageFormat === 'rgb565') {
        const words = [];
        for (let index = 0; index < width * height; index++) {
          const at = index * 4;
          const pixel = ((rgba[at] >> 3) << 11) | ((rgba[at + 1] >> 2) << 5) | (rgba[at + 2] >> 3);
          words.push(pixel.toString(16).padStart(4, '0'));
        }
        this.addBitmap(width, height, words.join(''), 4, 4, 'rgb565');
        return;
      }
      const packed = new Uint8Array(Math.ceil((width * height) / 8));
      for (let index = 0; index < width * height; index++) {
        const at = index * 4;
        if (
          rgba[at + 3] >= 128 &&
          rgba[at] * 0.2126 + rgba[at + 1] * 0.7152 + rgba[at + 2] * 0.0722 >= 128
        )
          packed[Math.floor(index / 8)] |= 0x80 >> (index % 8);
      }
      this.addBitmap(
        width,
        height,
        [...packed].map((value) => value.toString(16).padStart(2, '0')).join(''),
      );
    } catch {
      this.importError.set('The browser could not decode this image. Choose PNG, JPEG or WebP.');
    } finally {
      bitmap?.close();
    }
  }
}
