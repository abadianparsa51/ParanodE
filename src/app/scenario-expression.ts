import { Component, forwardRef, input, output } from '@angular/core';
import { FormsModule } from '@angular/forms';

export type ValueExpression = {
  kind:
    | 'literal'
    | 'signal'
    | 'variable'
    | 'parameter'
    | 'state'
    | 'event'
    | 'argument'
    | 'call'
    | 'operator';
  value?: number | boolean | string;
  source?: string;
  id?: string;
  op?: string;
  args?: ValueExpression[];
};
export type RuntimeRegister = {
  id: string;
  type: 'number' | 'boolean' | 'state';
  initial: number | boolean | string;
  min?: number;
  max?: number;
  states?: string[];
};
export type RuntimeFunction = {
  id: string;
  params: { id: string; type: 'number' | 'boolean' }[];
  returns: 'number' | 'boolean';
  body: ValueExpression;
};
export type RuntimeEvent = {
  id: string;
  external?: boolean;
  source?: ValueExpression;
  edge?: 'level' | 'rising' | 'falling' | 'change';
  debounceMs?: number;
  low?: number;
  high?: number;
};
export type RuntimeDraft = {
  variables?: RuntimeRegister[];
  parameters?: RuntimeRegister[];
  functions?: RuntimeFunction[];
  events?: RuntimeEvent[];
  when?: ValueExpression;
  effects?: { target: string; value: ValueExpression; delayMs?: number }[];
  priority?: number;
  arbitration?: 'priority' | 'exclusive' | 'min' | 'max' | 'sum';
  timeoutMs?: number;
  schedule?: { startMs?: number; endMs?: number; everyMs?: number };
  trigger?: string | null;
};
export const literal = (value: number | boolean = 0): ValueExpression => ({
  kind: 'literal',
  value,
});

@Component({
  selector: 'pa-scenario-expression',
  imports: [FormsModule, forwardRef(() => ScenarioExpression)],
  template: `
    <fieldset class="value-expression">
      <legend>{{ label() }}</legend>
      <label
        >Expression type
        <select
          [ngModel]="
            expression().kind === 'literal' && typeofValue() === 'boolean'
              ? 'boolean'
              : expression().kind
          "
          (ngModelChange)="chooseKind($event)"
        >
          @for (kind of kinds; track kind) {
            <option [value]="kind">{{ kind }}</option>
          }
        </select>
      </label>
      @switch (expression().kind) {
        @case ('literal') {
          @if (typeofValue() === 'boolean') {
            <label
              >Boolean value<select
                [ngModel]="expression().value"
                (ngModelChange)="patch({ value: $event })"
              >
                <option [ngValue]="false">false</option>
                <option [ngValue]="true">true</option>
              </select></label
            >
          } @else {
            <label
              >Number value<input
                type="number"
                step="any"
                [ngModel]="expression().value"
                (ngModelChange)="patch({ value: $event })"
            /></label>
          }
        }
        @case ('signal') {
          <label
            >Signal<select
              [ngModel]="expression().source"
              (ngModelChange)="patch({ source: $event })"
            >
              @for (signal of signals(); track signal.id) {
                <option [value]="signal.id">{{ signal.name }}</option>
              }
            </select></label
          >
        }
        @case ('variable') {
          <label
            >Variable<select [ngModel]="expression().id" (ngModelChange)="patch({ id: $event })">
              @for (reg of runtime().variables ?? []; track $index) {
                <option [value]="reg.id">{{ reg.id }}</option>
              }
            </select></label
          >
        }
        @case ('parameter') {
          <label
            >Parameter<select [ngModel]="expression().id" (ngModelChange)="patch({ id: $event })">
              @for (reg of runtime().parameters ?? []; track $index) {
                <option [value]="reg.id">{{ reg.id }}</option>
              }
            </select></label
          >
        }
        @case ('state') {
          <label
            >State machine<select [ngModel]="expression().id" (ngModelChange)="chooseState($event)">
              @for (reg of runtime().variables ?? []; track $index) {
                @if (reg.type === 'state') {
                  <option [value]="reg.id">{{ reg.id }}</option>
                }
              }
            </select></label
          >
          <label
            >State value<select
              [ngModel]="expression().value"
              (ngModelChange)="patch({ value: $event })"
            >
              @for (state of states(); track state) {
                <option [value]="state">{{ state }}</option>
              }
            </select></label
          >
        }
        @case ('event') {
          <label
            >Event<select [ngModel]="expression().id" (ngModelChange)="patch({ id: $event })">
              @for (event of runtime().events ?? []; track $index) {
                <option [value]="event.id">{{ event.id }}</option>
              }
            </select></label
          >
        }
        @case ('argument') {
          <label
            >Argument<select [ngModel]="expression().id" (ngModelChange)="patch({ id: $event })">
              @for (arg of arguments(); track arg) {
                <option [value]="arg">{{ arg }}</option>
              }
            </select></label
          >
        }
        @case ('call') {
          <label
            >Function<select [ngModel]="expression().id" (ngModelChange)="chooseFunction($event)">
              @for (fn of runtime().functions ?? []; track $index) {
                <option [value]="fn.id">{{ fn.id }}</option>
              }
            </select></label
          >
        }
        @case ('operator') {
          <label
            >Operation<select [ngModel]="expression().op" (ngModelChange)="chooseOperation($event)">
              @for (op of operations; track op) {
                <option [value]="op">{{ op }}</option>
              }
            </select></label
          >
        }
      }
      @for (arg of expression().args ?? []; track $index; let i = $index) {
        <pa-scenario-expression
          [label]="'Operand ' + (i + 1)"
          [expression]="arg"
          [runtime]="runtime()"
          [signals]="signals()"
          [arguments]="arguments()"
          (expressionChange)="operand(i, $event)"
        />
      }
    </fieldset>
  `,
  styles: [
    `
      :host {
        display: block;
        min-width: 0;
      }
      fieldset {
        border: 1px solid #75815b;
        border-radius: 6px;
        margin: 6px 0;
        padding: 8px;
        min-width: 0;
      }
      label {
        display: block;
        margin: 4px 0;
      }
      select,
      input {
        max-width: 100%;
        width: 100%;
      }
      fieldset fieldset {
        margin-left: 8px;
      }
    `,
  ],
})
export class ScenarioExpression {
  readonly expression = input.required<ValueExpression>();
  readonly runtime = input<RuntimeDraft>({});
  readonly signals = input<{ id: string; name: string }[]>([]);
  readonly arguments = input<string[]>([]);
  readonly label = input('Value expression');
  readonly expressionChange = output<ValueExpression>();
  readonly kinds = [
    'literal',
    'boolean',
    'signal',
    'variable',
    'parameter',
    'state',
    'event',
    'argument',
    'call',
    'operator',
  ];
  readonly operations = [
    'add',
    'sub',
    'mul',
    'div',
    'mod',
    'min',
    'max',
    'neg',
    'abs',
    'less',
    'le',
    'eq',
    'ne',
    'gt',
    'ge',
    'and',
    'or',
    'not',
    'xor',
  ];
  typeofValue() {
    return typeof this.expression().value;
  }
  states() {
    return this.runtime().variables?.find((reg) => reg.id === this.expression().id)?.states ?? [];
  }
  patch(patch: Partial<ValueExpression>) {
    this.expressionChange.emit({ ...this.expression(), ...patch });
  }
  chooseKind(kind: string) {
    if (kind === 'literal' || kind === 'boolean')
      return this.expressionChange.emit(literal(kind === 'literal' ? 0 : false));
    if (kind === 'operator') return this.chooseOperation('add');
    if (kind === 'call') return this.chooseFunction(this.runtime().functions?.[0]?.id ?? '');
    if (kind === 'state')
      return this.chooseState(
        this.runtime().variables?.find((reg) => reg.type === 'state')?.id ?? '',
      );
    const id =
      kind === 'variable'
        ? this.runtime().variables?.[0]?.id
        : kind === 'parameter'
          ? this.runtime().parameters?.[0]?.id
          : kind === 'event'
            ? this.runtime().events?.[0]?.id
            : this.arguments()[0];
    this.expressionChange.emit(
      kind === 'signal'
        ? { kind, source: this.signals()[0]?.id ?? '' }
        : { kind: kind as ValueExpression['kind'], id: id ?? '' },
    );
  }
  chooseState(id: string) {
    this.expressionChange.emit({
      kind: 'state',
      id,
      value: this.runtime().variables?.find((reg) => reg.id === id)?.states?.[0] ?? '',
    });
  }
  chooseFunction(id: string) {
    this.expressionChange.emit({
      kind: 'call',
      id,
      args:
        this.runtime()
          .functions?.find((fn) => fn.id === id)
          ?.params.map((p) => literal(p.type === 'boolean' ? false : 0)) ?? [],
    });
  }
  chooseOperation(op: string) {
    this.expressionChange.emit({
      kind: 'operator',
      op,
      args: Array.from({ length: ['neg', 'abs', 'not'].includes(op) ? 1 : 2 }, () =>
        literal(['and', 'or', 'not', 'xor'].includes(op) ? false : 0),
      ),
    });
  }
  operand(index: number, value: ValueExpression) {
    this.patch({ args: this.expression().args?.map((arg, i) => (i === index ? value : arg)) });
  }
}
