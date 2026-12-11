import { NgTemplateOutlet } from '@angular/common';
import { Component, computed, input, output, signal } from '@angular/core';
import { FormsModule } from '@angular/forms';
import { ScenarioRuntimeEditor } from './scenario-runtime-editor';
import { literal, RuntimeDraft, ScenarioExpression, ValueExpression } from './scenario-expression';

export type ComparisonNode = {
  id: string;
  kind: 'comparison';
  source: string;
  op: 'lt' | 'gte';
  threshold: number;
};
export type BooleanNode = {
  id: string;
  kind: 'and' | 'or' | 'not' | 'xor';
  children: ConditionNode[];
};
export type ConditionNode = ComparisonNode | BooleanNode | { id: string; kind: 'always' };
export type ActionNode = {
  id: string;
  target: string;
  value: number;
  delayMs: number;
  expression?: ValueExpression;
};
export type ReleaseMode = 'immediate' | 'inactivity' | 'duration' | 'condition';
export type RuleStage = 'where' | 'then' | 'release';
export type ScenarioStage = RuleStage | 'runtime';
export type Composer = {
  where: ConditionNode;
  actions: ActionNode[];
  actionMode: 'parallel' | 'sequence';
  release: { mode: ReleaseMode; ms: number; when?: ConditionNode; unit?: 'ms' | 's' };
  runtime?: RuntimeDraft;
};
export type Sensor = {
  id: string;
  name: string;
  metric: { label: string; unit: string; range: [number, number] };
};
export type Actuator = {
  id: string;
  name: string;
  action: {
    label: string;
    unit: string;
    range: [number, number];
    initial?: number;
    integer?: boolean;
    selectOptions?: { value: number; label: string }[];
  };
};
export type Block =
  | { kind: 'sensor'; id: string }
  | { kind: 'operator'; op: 'lt' | 'gte' }
  | { kind: 'threshold' }
  | { kind: 'boolean'; op: BooleanNode['kind'] }
  | { kind: 'actuator'; id: string }
  | { kind: 'delay' }
  | { kind: 'release'; mode: ReleaseMode }
  | { kind: 'release-node'; rule: string; node: Composer['release'] }
  | { kind: 'condition-node'; rule: string; node: ConditionNode }
  | { kind: 'action-node'; rule: string; node: ActionNode };

export const blockType = 'application/x-paos-rule-block';
export const blockTypes = [
  'sensor',
  'operator',
  'threshold',
  'boolean',
  'actuator',
  'delay',
  'release',
  'release-node',
  'condition-node',
  'action-node',
];
export const releaseOptions: { mode: ReleaseMode; label: string }[] = [
  { mode: 'immediate', label: 'When WHERE is false' },
  { mode: 'inactivity', label: 'After inactivity' },
  { mode: 'duration', label: 'After a fixed duration' },
  { mode: 'condition', label: 'When a stop condition is true' },
];

export function dragBlock(event: DragEvent, block: Block) {
  event.dataTransfer?.setData(blockType, JSON.stringify(block));
  event.dataTransfer?.setData('text/plain', block.kind);
  if (event.dataTransfer) event.dataTransfer.effectAllowed = 'copyMove';
}

export function readBlock(event: DragEvent): Block | null {
  try {
    const block = JSON.parse(event.dataTransfer?.getData(blockType) ?? '');
    return block && blockTypes.includes(block.kind) ? (block as Block) : null;
  } catch {
    return null;
  }
}

export function comparison(sensor: Sensor, id = crypto.randomUUID() as string): ComparisonNode {
  return { id, kind: 'comparison', source: sensor.id, op: 'lt', threshold: sensor.metric.range[1] };
}

export function firstComparison(node: ConditionNode): ComparisonNode | undefined {
  if (node.kind === 'comparison') return node;
  if (node.kind === 'always') return undefined;
  for (const child of node.children) {
    const first = firstComparison(child);
    if (first) return first;
  }
  return undefined;
}

export function acceptsStageBlock(stage: RuleStage, composer: Composer, block: Block): boolean {
  const condition = stage === 'where' ? composer.where :
    stage === 'release' && composer.release.mode === 'condition' ? composer.release.when : undefined;
  switch (block.kind) {
    case 'sensor':
      return !!condition && (!('children' in condition) ||
        (condition.kind !== 'not' && condition.children.length < 8));
    case 'boolean': return !!condition;
    case 'operator':
    case 'threshold': return condition?.kind === 'comparison';
    case 'actuator': return stage === 'then' && composer.actions.length < 6;
    case 'delay': return stage === 'then' && composer.actions.length > 0;
    case 'release': return stage === 'release';
    default: return false;
  }
}

function mapNode(
  node: ConditionNode,
  id: string,
  edit: (node: ConditionNode) => ConditionNode,
): ConditionNode {
  if (node.id === id) return edit(node);
  if (!('children' in node)) return node;
  return { ...node, children: node.children.map((child) => mapNode(child, id, edit)) };
}

function withNewIds(node: ConditionNode): ConditionNode {
  const id = crypto.randomUUID();
  return 'children' in node
    ? { ...node, id, children: node.children.map(withNewIds) }
    : { ...node, id };
}

@Component({
  selector: 'pa-rule-composer',
  imports: [FormsModule, NgTemplateOutlet, ScenarioRuntimeEditor, ScenarioExpression],
  templateUrl: './rule-composer.html',
})
export class RuleComposer {
  readonly ruleId = input.required<string>();
  readonly initialComposer = input.required<Composer>({ alias: 'composer' });
  readonly readComposer = input<(ruleId: string) => Composer | undefined>();
  readonly composer = computed(() => this.readComposer()?.(this.ruleId()) ?? this.initialComposer());
  readonly sensors = input.required<Sensor[]>();
  readonly actuators = input.required<Actuator[]>();
  readonly stage = input<ScenarioStage | null>(null);
  readonly dragging = input<Block | null>(null);
  readonly composerChange = output<Composer>();
  readonly dragState = output<Block | null>();
  readonly error = signal('');
  readonly releases = releaseOptions;
  readonly literal = literal;

  start(event: DragEvent, block: Block) {
    event.stopPropagation();
    dragBlock(event, block);
    this.dragState.emit(block);
  }

  allowed(zone: 'where' | 'then' | 'release'): boolean {
    const block = this.dragging();
    if (!block) return false;
    if (zone === 'where')
      return ['sensor', 'operator', 'threshold', 'boolean', 'condition-node'].includes(block.kind);
    if (zone === 'then') return ['actuator', 'delay', 'action-node'].includes(block.kind);
    return (
      block.kind === 'release' ||
      block.kind === 'release-node' ||
      (this.composer().release.mode === 'condition' && this.allowed('where'))
    );
  }

  over(event: DragEvent) {
    if (event.dataTransfer?.types.includes(blockType)) event.preventDefault();
  }

  private fail(message: string) {
    this.error.set(message);
  }

  emit(patch: Partial<Composer>) {
    this.error.set('');
    this.composerChange.emit({ ...this.composer(), ...patch });
  }

  sensor(id: string) {
    return this.sensors().find((sensor) => sensor.id === id);
  }
  actuator(id: string) {
    return this.actuators().find((actuator) => actuator.id === id);
  }

  private conditionRoot(zone: 'where' | 'stop') {
    return zone === 'where' ? this.composer().where : this.composer().release.when;
  }

  private setRoot(zone: 'where' | 'stop', node: ConditionNode) {
    if (zone === 'where') this.emit({ where: node });
    else this.emit({ release: { ...this.composer().release, when: node } });
  }

  editNode(zone: 'where' | 'stop', id: string, edit: (node: ConditionNode) => ConditionNode) {
    const root = this.conditionRoot(zone);
    if (root) this.setRoot(zone, mapNode(root, id, edit));
  }

  editComparison(zone: 'where' | 'stop', node: ComparisonNode, patch: Partial<ComparisonNode>) {
    this.editNode(zone, node.id, (current) =>
      current.kind === 'comparison' ? { ...current, ...patch } : current,
    );
  }

  changeSensor(zone: 'where' | 'stop', node: ComparisonNode, id: string) {
    const selected = this.sensor(id);
    if (selected)
      this.editComparison(zone, node, { source: id, threshold: selected.metric.range[1] });
  }

  private addChild(group: BooleanNode, child: ConditionNode, index = group.children.length) {
    if (group.kind === 'not' || group.children.length >= 8) return undefined;
    const children = [...group.children];
    children.splice(index, 0, child);
    return { ...group, children };
  }

  addCondition(zone: 'where' | 'stop', group: BooleanNode) {
    const first = this.sensors()[0];
    if (!first) return;
    const updated = this.addChild(group, comparison(first));
    if (updated) this.editNode(zone, group.id, () => updated);
    else this.fail('This group cannot contain another condition. NOT accepts one child.');
  }

  wrap(zone: 'where' | 'stop', node: ConditionNode, op: BooleanNode['kind']) {
    if (!['and', 'or', 'not', 'xor'].includes(op)) return;
    this.editNode(zone, node.id, () => ({ id: crypto.randomUUID(), kind: op, children: [node] }));
  }

  moveChild(zone: 'where' | 'stop', group: BooleanNode, from: number, to: number) {
    if (from === to || from < 0 || to < 0 || to >= group.children.length) return;
    const children = [...group.children];
    const [child] = children.splice(from, 1);
    children.splice(to, 0, child);
    this.editNode(zone, group.id, () => ({ ...group, children }));
  }

  deleteChild(zone: 'where' | 'stop', group: BooleanNode, index: number) {
    const children = group.children.filter((_, position) => index !== position);
    this.editNode(zone, group.id, () =>
      children.length === 1 && group.kind !== 'not' ? children[0] : { ...group, children },
    );
  }

  duplicateChild(zone: 'where' | 'stop', group: BooleanNode, index: number) {
    const updated = this.addChild(group, withNewIds(group.children[index]), index + 1);
    if (updated) this.editNode(zone, group.id, () => updated);
  }

  dropCondition(
    event: DragEvent,
    zone: 'where' | 'stop',
    target: ConditionNode,
    parent?: BooleanNode,
    index = -1,
  ) {
    this.applyCondition(this.finishDrop(event), zone, target, parent, index);
  }

  private applyCondition(
    block: Block | null,
    zone: 'where' | 'stop',
    target: ConditionNode,
    parent?: BooleanNode,
    index = -1,
  ) {
    if (block?.kind === 'boolean') return this.wrap(zone, target, block.op);
    if (block?.kind === 'operator' && target.kind === 'comparison') {
      return this.editComparison(zone, target, { op: block.op });
    }
    if (block?.kind === 'threshold' && target.kind === 'comparison') {
      const metric = this.sensor(target.source)?.metric;
      if (metric)
        return this.editComparison(zone, target, {
          threshold: (metric.range[0] + metric.range[1]) / 2,
        });
    }
    if (block?.kind === 'condition-node' && block.rule === this.ruleId() && parent) {
      const from = parent.children.findIndex((child) => child.id === block.node.id);
      if (from >= 0) return this.moveChild(zone, parent, from, index);
    }
    let candidate: ConditionNode | undefined;
    if (block?.kind === 'sensor') {
      const sensor = this.sensor(block.id);
      if (sensor)
        candidate = comparison(sensor, target.kind === 'comparison' ? target.id : undefined);
    } else if (block?.kind === 'condition-node') {
      candidate = withNewIds(block.node);
    }
    if (!candidate) return this.fail('Drop a sensor, comparison setting, or condition here.');
    if ('children' in target) {
      const updated = this.addChild(target, candidate);
      if (!updated)
        return this.fail(
          'This group cannot contain another condition. Drop onto its child to replace it.',
        );
      candidate = updated;
    }
    this.editNode(zone, target.id, () => candidate!);
  }

  appendAction(id: string, delayMs = 0) {
    const actuator = this.actuator(id);
    const actions = this.composer().actions;
    if (!actuator || actions.length >= 6)
      return this.fail('Choose an installed actuator. A rule supports up to six actions.');
    this.emit({
      actions: [
        ...actions,
        { id: crypto.randomUUID(), target: id, value: actuator.action.initial ?? 1, delayMs },
      ],
    });
  }

  updateAction(index: number, change: Partial<ActionNode>) {
    this.emit({
      actions: this.composer().actions.map((step, i) =>
        i === index ? { ...step, ...change } : step,
      ),
    });
  }

  duplicateAction(index: number) {
    const actions = [...this.composer().actions];
    if (actions.length >= 6) return;
    actions.splice(index + 1, 0, { ...actions[index], id: crypto.randomUUID() });
    this.emit({ actions });
  }

  moveAction(from: number, to: number) {
    const actions = [...this.composer().actions];
    if (from < 0 || to < 0 || to >= actions.length || from === to) return;
    const [step] = actions.splice(from, 1);
    actions.splice(to, 0, step);
    this.emit({ actions });
  }

  deleteAction(index: number) {
    this.emit({ actions: this.composer().actions.filter((_, i) => i !== index) });
  }

  dropAction(event: DragEvent, index?: number) {
    this.applyAction(this.finishDrop(event), index);
  }

  private applyAction(block: Block | null, index?: number) {
    if (block?.kind === 'actuator' && this.actuator(block.id)) {
      if (index === undefined) return this.appendAction(block.id);
      return this.updateAction(index, {
        target: block.id,
        value: this.actuator(block.id)?.action.initial ?? 1,
      });
    }
    if (block?.kind === 'delay' && index !== undefined)
      return this.updateAction(index, { delayMs: 1000 });
    if (block?.kind === 'delay' && this.composer().actions.length) {
      return this.updateAction(this.composer().actions.length - 1, { delayMs: 1000 });
    }
    if (block?.kind === 'action-node') {
      const actions = [...this.composer().actions];
      const from =
        block.rule === this.ruleId() ? actions.findIndex((node) => node.id === block.node.id) : -1;
      if (from >= 0) return this.moveAction(from, index ?? actions.length - 1);
      if (actions.length < 6 && this.actuator(block.node.target)) {
        actions.splice(index ?? actions.length, 0, { ...block.node, id: crypto.randomUUID() });
        return this.emit({ actions });
      }
    }
    this.fail('Drop an installed actuator, action block, or delay onto an action.');
  }

  setRelease(mode: ReleaseMode) {
    if (!this.releases.some((option) => option.mode === mode))
      return this.fail('Choose a supported release behavior.');
    const previous = this.composer().release;
    const first = this.sensors()[0];
    if (mode === 'condition' && !previous.when && !first)
      return this.fail('Install a sensor for the stop condition.');
    this.emit({
      release: {
        ...previous,
        mode,
        ms: mode === 'duration' ? previous.ms || 1000 : previous.ms,
        when: previous.when ?? (mode === 'condition' && first ? comparison(first) : undefined),
      },
    });
  }

  dropRelease(event: DragEvent) {
    this.applyRelease(this.finishDrop(event));
  }

  private finishDrop(event: DragEvent) {
    event.preventDefault();
    event.stopPropagation();
    const block = readBlock(event);
    this.dragState.emit(null);
    return block;
  }

  applyStageBlock(stage: RuleStage, block: Block) {
    const composer = this.composer();
    if (!acceptsStageBlock(stage, composer, block)) return;
    if (stage === 'where') return this.applyCondition(block, 'where', composer.where);
    if (stage === 'then') return this.applyAction(block);
    const stop = composer.release.when;
    if (block.kind !== 'release' && stop) return this.applyCondition(block, 'stop', stop);
    return this.applyRelease(block);
  }

  private applyRelease(block: Block | null) {
    if (block?.kind === 'release') return this.setRelease(block.mode);
    if (block?.kind === 'release-node') {
      if (block.rule !== this.ruleId()) {
        this.emit({
          release: { ...block.node, when: block.node.when && withNewIds(block.node.when) },
        });
      }
      return;
    }
    this.fail('Drop a release behavior here, or drop a sensor onto the stop condition.');
  }

  releaseTime(value: number) {
    const release = this.composer().release;
    this.emit({
      release: { ...release, ms: Math.round(value * (release.unit === 's' ? 1000 : 1)) },
    });
  }

  releaseUnit(unit: 'ms' | 's') {
    this.emit({ release: { ...this.composer().release, unit } });
  }
}
