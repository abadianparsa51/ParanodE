import { Component, input, output } from '@angular/core';
import { FormsModule } from '@angular/forms';
import {
  literal,
  RuntimeDraft,
  RuntimeEvent,
  RuntimeFunction,
  RuntimeRegister,
  ScenarioExpression,
  ValueExpression,
} from './scenario-expression';

@Component({
  selector: 'pa-scenario-runtime-editor',
  imports: [FormsModule, ScenarioExpression],
  template: `
    <details class="runtime-editor" [open]="expanded()">
      <summary>Events, state and scheduling</summary>
      <p>
        Rule-local state. Higher priority wins; equal priorities use rule order. Values update once
        per sample. Effects run once per activation.
      </p>
      <div class="runtime-grid">
        <label
          >Runtime priority<input
            type="number"
            min="-128"
            max="127"
            [ngModel]="runtime().priority ?? 0"
            (ngModelChange)="patch({ priority: $event })"
        /></label>
        <label
          >Resource arbitration<select
            [ngModel]="runtime().arbitration ?? 'priority'"
            (ngModelChange)="patch({ arbitration: $event })"
          >
            @for (policy of policies; track policy) {
              <option [value]="policy">{{ policy }}</option>
            }
          </select></label
        >
        <label
          >Timeout ms (0 disables)<input
            type="number"
            min="0"
            [ngModel]="runtime().timeoutMs ?? 0"
            (ngModelChange)="patch({ timeoutMs: $event })"
        /></label>
        <label
          >Schedule start ms<input
            type="number"
            min="0"
            [ngModel]="runtime().schedule?.startMs ?? 0"
            (ngModelChange)="schedule('startMs', $event)"
        /></label>
        <label
          >Schedule end ms (0 unbounded)<input
            type="number"
            min="0"
            [ngModel]="runtime().schedule?.endMs ?? 0"
            (ngModelChange)="schedule('endMs', $event)"
        /></label>
        <label
          >Timer period ms (0 continuous)<input
            type="number"
            min="0"
            [ngModel]="runtime().schedule?.everyMs ?? 0"
            (ngModelChange)="schedule('everyMs', $event)"
        /></label>
        <label
          >Event subscription<select
            [ngModel]="runtime().trigger ?? null"
            (ngModelChange)="patch({ trigger: $event })"
          >
            <option [ngValue]="null">No event gate</option>
            @for (event of runtime().events ?? []; track $index) {
              <option [value]="event.id">{{ event.id }}</option>
            }
          </select></label
        >
      </div>
      <h5>Variables, state machines and parameters</h5>
      @for (group of groups; track group) {
        @for (reg of registers(group); track $index; let i = $index) {
          <fieldset>
            <legend>{{ group }} {{ i + 1 }}</legend>
            <label
              >Register identity<input
                [ngModel]="reg.id"
                (ngModelChange)="register(group, i, { id: $event })"
            /></label>
            <label
              >Register type<select
                [ngModel]="reg.type"
                (ngModelChange)="registerType(group, i, $event)"
              >
                <option value="number">number</option>
                <option value="boolean">boolean</option>
                <option value="state">state machine</option>
              </select></label
            >
            @if (reg.type === 'number') {
              <label
                >Initial number<input
                  type="number"
                  [ngModel]="reg.initial"
                  (ngModelChange)="register(group, i, { initial: $event })"
              /></label>
              <label
                >Minimum<input
                  type="number"
                  [ngModel]="reg.min"
                  (ngModelChange)="register(group, i, { min: $event })"
              /></label>
              <label
                >Maximum<input
                  type="number"
                  [ngModel]="reg.max"
                  (ngModelChange)="register(group, i, { max: $event })"
              /></label>
            } @else if (reg.type === 'boolean') {
              <label
                >Initial Boolean<select
                  [ngModel]="reg.initial"
                  (ngModelChange)="register(group, i, { initial: $event })"
                >
                  <option [ngValue]="false">false</option>
                  <option [ngValue]="true">true</option>
                </select></label
              >
            } @else {
              <label
                >State names (comma separated)<input
                  [ngModel]="reg.states?.join(',')"
                  (ngModelChange)="register(group, i, { states: split($event) })"
              /></label>
              <label
                >Initial state<select
                  [ngModel]="reg.initial"
                  (ngModelChange)="register(group, i, { initial: $event })"
                >
                  @for (state of reg.states ?? []; track $index) {
                    <option [value]="state">{{ state }}</option>
                  }
                </select></label
              >
            }
            <button type="button" (click)="remove(group, i)">Remove register</button>
          </fieldset>
        }
        <button
          type="button"
          (click)="addRegister(group)"
          [disabled]="registers(group).length >= 8"
        >
          Add {{ group === 'variables' ? 'variable' : 'parameter' }}
        </button>
      }
      <h5>Reusable typed functions</h5>
      @for (fn of runtime().functions ?? []; track $index; let i = $index) {
        <fieldset>
          <legend>Function {{ i + 1 }}</legend>
          <label
            >Function identity<input [ngModel]="fn.id" (ngModelChange)="func(i, { id: $event })"
          /></label>
          <label
            >Return type<select
              [ngModel]="fn.returns"
              (ngModelChange)="func(i, { returns: $event })"
            >
              <option value="number">number</option>
              <option value="boolean">boolean</option>
            </select></label
          >
          @for (param of fn.params; track $index; let j = $index) {
            <label
              >Argument identity<input
                [ngModel]="param.id"
                (ngModelChange)="parameter(i, j, $event, param.type)"
            /></label>
            <label
              >Argument type<select
                [ngModel]="param.type"
                (ngModelChange)="parameter(i, j, param.id, $event)"
              >
                <option value="number">number</option>
                <option value="boolean">boolean</option>
              </select></label
            >
          }
          <button type="button" (click)="addArgument(i)" [disabled]="fn.params.length >= 4">
            Add argument
          </button>
          <pa-scenario-expression
            label="Function body"
            [expression]="fn.body"
            [runtime]="runtime()"
            [signals]="signals()"
            [arguments]="argumentIds(fn)"
            (expressionChange)="func(i, { body: $event })"
          />
          <button type="button" (click)="remove('functions', i)">Remove function</button>
        </fieldset>
      }
      <button
        type="button"
        (click)="addFunction()"
        [disabled]="(runtime().functions?.length ?? 0) >= 8"
      >
        Add function
      </button>
      <h5>Events and signal filtering</h5>
      @for (event of runtime().events ?? []; track $index; let i = $index) {
        <fieldset>
          <legend>Event {{ i + 1 }}</legend>
          <label
            >Event identity<input
              [ngModel]="event.id"
              (ngModelChange)="eventPatch(i, { id: $event })"
          /></label>
          <label
            ><input
              type="checkbox"
              [ngModel]="event.external ?? false"
              (ngModelChange)="external(i, $event)"
            />External sampled pulse</label
          >
          @if (!event.external) {
            <label
              >Detection edge<select
                [ngModel]="event.edge ?? 'rising'"
                (ngModelChange)="eventPatch(i, { edge: $event })"
              >
                @for (edge of edges; track edge) {
                  <option [value]="edge">{{ edge }}</option>
                }
              </select></label
            >
            <label
              >Debounce ms<input
                type="number"
                min="0"
                [ngModel]="event.debounceMs ?? 0"
                (ngModelChange)="eventPatch(i, { debounceMs: $event })"
            /></label>
            <label
              >Hysteresis low<input
                type="number"
                step="any"
                [ngModel]="event.low ?? 0.5"
                (ngModelChange)="eventPatch(i, { low: $event })"
            /></label>
            <label
              >Hysteresis high<input
                type="number"
                step="any"
                [ngModel]="event.high ?? 0.5"
                (ngModelChange)="eventPatch(i, { high: $event })"
            /></label>
            <pa-scenario-expression
              label="Event source"
              [expression]="event.source ?? zero"
              [runtime]="runtime()"
              [signals]="signals()"
              (expressionChange)="eventPatch(i, { source: $event })"
            />
          }
          <button type="button" (click)="remove('events', i)">Remove event</button>
        </fieldset>
      }
      <button type="button" (click)="addEvent()" [disabled]="(runtime().events?.length ?? 0) >= 8">
        Add event
      </button>
      <h5>Additional WHERE expression</h5>
      <pa-scenario-expression
        label="Runtime WHERE"
        [expression]="runtime().when ?? yes"
        [runtime]="runtime()"
        [signals]="signals()"
        (expressionChange)="patch({ when: $event })"
      />
      <h5>State transitions and variable assignments</h5>
      @for (effect of runtime().effects ?? []; track $index; let i = $index) {
        <fieldset>
          <legend>Effect {{ i + 1 }}</legend>
          <label
            >Effect target<select
              [ngModel]="effect.target"
              (ngModelChange)="effectPatch(i, { target: $event })"
            >
              @for (reg of runtime().variables ?? []; track $index) {
                <option [value]="reg.id">{{ reg.id }}</option>
              }
            </select></label
          >
          <label
            >Effect delay ms<input
              type="number"
              min="0"
              [ngModel]="effect.delayMs ?? 0"
              (ngModelChange)="effectPatch(i, { delayMs: $event })"
          /></label>
          <pa-scenario-expression
            label="Assigned value"
            [expression]="effect.value"
            [runtime]="runtime()"
            [signals]="signals()"
            (expressionChange)="effectPatch(i, { value: $event })"
          />
          <button type="button" (click)="remove('effects', i)">Remove effect</button>
        </fieldset>
      }
      <button
        type="button"
        (click)="addEffect()"
        [disabled]="!runtime().variables?.length || (runtime().effects?.length ?? 0) >= 8"
      >
        Add assignment
      </button>
      <p>
        Invalid types, recursive functions, missing references, resource limits and incompatible
        actuator values block generation. Removing a declaration retains references for explicit
        repair.
      </p>
    </details>
  `,
  styles: [
    `
      :host {
        display: block;
        margin-top: 12px;
      }
      details {
        border: 1px solid #75815b;
        padding: 10px;
        border-radius: 8px;
      }
      summary {
        cursor: pointer;
        font-weight: 600;
      }
      fieldset {
        margin: 8px 0;
        padding: 8px;
        border: 1px solid #75815b;
        min-width: 0;
      }
      label {
        display: block;
        margin: 6px 0;
      }
      input,
      select {
        width: 100%;
        max-width: 100%;
      }
      input[type='checkbox'] {
        width: auto;
      }
      .runtime-grid {
        display: grid;
        grid-template-columns: repeat(auto-fit, minmax(180px, 1fr));
        gap: 10px;
      }
      button {
        margin: 5px;
        padding: 6px;
      }
      h5 {
        margin-top: 16px;
      }
    `,
  ],
})
export class ScenarioRuntimeEditor {
  readonly expanded = input(false);
  readonly runtime = input<RuntimeDraft>({});
  readonly signals = input<{ id: string; name: string }[]>([]);
  readonly runtimeChange = output<RuntimeDraft>();
  readonly groups = ['variables', 'parameters'] as const;
  readonly policies = ['priority', 'exclusive', 'min', 'max', 'sum'];
  readonly edges = ['level', 'rising', 'falling', 'change'];
  readonly zero = literal();
  readonly yes = literal(true);
  patch(patch: Partial<RuntimeDraft>) {
    this.runtimeChange.emit({ ...this.runtime(), ...patch });
  }
  registers(group: 'variables' | 'parameters') {
    return this.runtime()[group] ?? [];
  }
  register(group: 'variables' | 'parameters', index: number, patch: Partial<RuntimeRegister>) {
    this.patch({
      [group]: this.registers(group).map((reg, i) => (i === index ? { ...reg, ...patch } : reg)),
    });
  }
  registerType(group: 'variables' | 'parameters', index: number, type: RuntimeRegister['type']) {
    this.patch({
      [group]: this.registers(group).map((reg, i) =>
        i !== index
          ? reg
          : type === 'state'
            ? { id: reg.id, type, states: ['idle', 'active'], initial: 'idle' }
            : type === 'boolean'
              ? { id: reg.id, type, initial: false }
              : { id: reg.id, type, initial: 0, min: 0, max: 100 },
      ),
    });
  }
  addRegister(group: 'variables' | 'parameters') {
    const current = this.registers(group);
    this.patch({
      [group]: [
        ...current,
        { id: 'v' + crypto.randomUUID().slice(0, 8), type: 'number', initial: 0, min: 0, max: 100 },
      ],
    });
  }
  remove(group: 'variables' | 'parameters' | 'functions' | 'events' | 'effects', index: number) {
    this.patch({ [group]: this.runtime()[group]?.filter((_, i) => i !== index) });
  }
  split(text: string) {
    return text.split(',').map((value) => value.trim());
  }
  schedule(key: 'startMs' | 'endMs' | 'everyMs', value: number) {
    this.patch({ schedule: { ...this.runtime().schedule, [key]: value } });
  }
  func(index: number, patch: Partial<RuntimeFunction>) {
    this.patch({
      functions: this.runtime().functions?.map((fn, i) => (i === index ? { ...fn, ...patch } : fn)),
    });
  }
  addFunction() {
    this.patch({
      functions: [
        ...(this.runtime().functions ?? []),
        {
          id: 'f' + crypto.randomUUID().slice(0, 8),
          params: [],
          returns: 'number',
          body: literal(),
        },
      ],
    });
  }
  argumentIds(fn: RuntimeFunction) {
    return fn.params.map((p) => p.id);
  }
  addArgument(index: number) {
    const fn = this.runtime().functions?.[index];
    if (fn)
      this.func(index, {
        params: [...fn.params, { id: 'arg' + (fn.params.length + 1), type: 'number' }],
      });
  }
  parameter(index: number, arg: number, id: string, type: 'number' | 'boolean') {
    const fn = this.runtime().functions?.[index];
    if (fn) this.func(index, { params: fn.params.map((p, i) => (i === arg ? { id, type } : p)) });
  }
  eventPatch(index: number, patch: Partial<RuntimeEvent>) {
    this.patch({
      events: this.runtime().events?.map((event, i) =>
        i === index ? { ...event, ...patch } : event,
      ),
    });
  }
  addEvent() {
    this.patch({
      events: [
        ...(this.runtime().events ?? []),
        {
          id: 'e' + crypto.randomUUID().slice(0, 8),
          source: this.signals().length
            ? { kind: 'signal', source: this.signals()[0].id }
            : literal(),
          edge: 'rising',
          debounceMs: 0,
          low: 0.5,
          high: 0.5,
        },
      ],
    });
  }
  external(index: number, enabled: boolean) {
    this.patch({
      events: this.runtime().events?.map((event, i) =>
        i !== index
          ? event
          : enabled
            ? { id: event.id, external: true }
            : { id: event.id, source: literal(), edge: 'rising' },
      ),
    });
  }
  effectPatch(index: number, patch: Partial<NonNullable<RuntimeDraft['effects']>[number]>) {
    this.patch({
      effects: this.runtime().effects?.map((effect, i) =>
        i === index ? { ...effect, ...patch } : effect,
      ),
    });
  }
  addEffect() {
    this.patch({
      effects: [
        ...(this.runtime().effects ?? []),
        { target: this.runtime().variables?.[0]?.id ?? '', value: literal(), delayMs: 0 },
      ],
    });
  }
}
