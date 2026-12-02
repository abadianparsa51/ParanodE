export type OperationalState='READY'|'RUNNING'|'QUEUED'|'COMPLETED'|'WARNING'|'ERROR'|'CANCELLED'|'BLOCKED'|'UNSUPPORTED'|'SIMULATED'|'DISCONNECTED'|'NOT INSTALLED'|'STALE';
export type Terminal={component:string;pin:string};
export type UnifiedProjectModel={schema:number;metadata:{name:string};hardware:{board:string|null;components:{id:string;profile:string;parameters?:Record<string,unknown>}[]};circuit:{assignments?:Record<string,number>;nets:{id:string;terminals:Terminal[]}[];breadboards:unknown[]};behavior:{rules:unknown[];interval:number};simulation:Record<string,unknown>;display:Record<string,unknown>;gps:Record<string,unknown>;pcb:Record<string,unknown>;firmware:Record<string,unknown>;build:Record<string,unknown>;deployment:Record<string,unknown>;diagnostics:Record<string,unknown>;artifacts:Record<string,unknown>;extensions:Record<string,unknown>};
export type ProjectSnapshot={id:string;revision:number;semantic_hash:string;model:UnifiedProjectModel;workspace:Record<string,unknown>};
export type Registry={profiles:Record<string,{id:string;name:string;pins:Record<string,unknown>;electrical_model:string}>;physical_verified:boolean};
export type Result={id:string;revision:number;semantic_hash:string;kind:string;evidence:unknown;stale:boolean};
export interface CommandArguments{
  RenameProject:{name:string};SetWorkspace:{workspace:Record<string,unknown>};ReplaceBoard:{board:string};AddComponent:{profile:string};RemoveComponent:{component_id:string};ReconnectPin:{signal:string;gpio:number|null;disconnect:boolean};ReplaceScenario:{rules:unknown[];interval:number};ReplaceDisplayDesigns:{designs:Record<string,unknown>};SetSimulationConfiguration:{configuration:Record<string,unknown>};RestoreRevision:{revision:number};ReplaceCircuit:{nets:unknown[];breadboards:unknown[]};AddCircuitComponent:{id:string;profile:string;parameters:Record<string,unknown>};RemoveCircuitComponent:{id:string};
}
export class Gateway{
  constructor(base:string,fetcher?:typeof fetch);
  registry(signal?:AbortSignal):Promise<Registry>;
  project(id:string,signal?:AbortSignal):Promise<ProjectSnapshot>;
  events(id:string,after?:number,signal?:AbortSignal):Promise<{events:{revision:number;[key:string]:unknown}[];cursor:number}>;
  command<K extends keyof CommandArguments>(id:string,revision:number,command:K,args:CommandArguments[K]):Promise<ProjectSnapshot>;
  analyze(id:string,revision:number,kind:'validate'|'simulate'|'circuit',args?:Record<string,unknown>):Promise<Result>;
}
export class Store{
  state:{mode:'prototype'|'production';status:OperationalState;revision:number;project:ProjectSnapshot|null;registry:Registry|null;results:Result[];events:unknown[];error:string|null};
  subscribe(fn:(state:Store['state'])=>void):()=>void;
  accept(snapshot:ProjectSnapshot):void;
  result(result:Result):void;
}
export class ProductionAdapter{
  constructor(gateway:Gateway,store:Store);
  connect(id:string):Promise<void>;disconnect():void;
  dispatch<K extends keyof CommandArguments>(command:K,args:CommandArguments[K]):Promise<ProjectSnapshot|undefined>;
  sync():Promise<void>;analyze(kind:'validate'|'simulate'|'circuit',args?:Record<string,unknown>):Promise<Result|undefined>;
}
