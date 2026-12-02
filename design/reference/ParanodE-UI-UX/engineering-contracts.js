/* Frontend integration boundary. No electrical or firmware engine lives here. */
(function (root) {
  const states = ['READY','RUNNING','QUEUED','COMPLETED','WARNING','ERROR','CANCELLED','BLOCKED','UNSUPPORTED','SIMULATED','DISCONNECTED','NOT INSTALLED','STALE'];
  const definitions = [
    ['projects','Project Manager','Workspace','local','Project lifecycle, snapshots and portable backups.'],
    ['boards','Board Manager','Hardware',5,'Board profile and physical pin allocation.'],
    ['components','Component Manager','Hardware','components','Installed components and electrical terminals.'],
    ['wiring','Wiring Studio','Hardware','Engineering','Direct electrical connections and graph inspection.'],
    ['breadboard','Breadboard Studio','Hardware',2,'Exact holes, conductors and physical placements.'],
    ['guided','Guided Build','Hardware','Guided Build','Step-by-step assembly from the same circuit.'],
    ['schematic','Schematic Studio','Circuit','blocked','KiCad symbol, netlist and ERC integration.'],
    ['pcb','PCB Studio','Circuit','blocked','PCB layers, footprints, DRC and fabrication artifacts.'],
    ['scenario','Scenario Studio','Behavior',3,'WHERE / THEN / RELEASE, events and timers.'],
    ['simulation','Simulation Studio','Behavior','simulation','Behavioral sensor inputs and execution traces.'],
    ['power','Power Studio','Circuit','Electronics','Declared electrical models and numerical analysis.'],
    ['logic','Digital Logic Studio','Digital','blocked','Logic models, truth tables and timing.'],
    ['fpga','FPGA Studio','Digital','blocked','HDL, synthesis and target workflows.'],
    ['ide','Embedded IDE','Firmware','blocked','Protected source, diagnostics and source revisions.'],
    ['build','Build Center','Firmware','blocked','Compilation jobs and verified build artifacts.'],
    ['deploy','Deploy Center','Firmware','blocked','Explicit device programming with backend evidence.'],
    ['debug','Debug Studio','Firmware','blocked','Debug sessions, watches and source stepping.'],
    ['analyzer','Logic Analyzer','Digital','blocked','Measured signal acquisition and protocol decoding.'],
    ['diagnostics','Diagnostic Center','Workspace','diagnostics','Actionable local validation and integration diagnostics.'],
    ['commission','Commissioning Center','Hardware','blocked','Physical hardware verification and evidence.'],
    ['display','Display Designer','Interface',0,'Embedded display widgets and live signal bindings.'],
    ['gps','GPS Studio','Interface',1,'Demonstration routes, geofences and telemetry.'],
    ['iot','IoT Studio','Communication','blocked','Protocol connections, provisioning and message inspection.'],
    ['mechanical','Mechanical Studio','Manufacturing','blocked','Mechanical artifacts and native CAD integration.'],
    ['manufacturing','Manufacturing Studio','Manufacturing','blocked','BOM and versioned manufacturing packages.'],
    ['packages','Engineering Package Manager','Workspace','blocked','Verified package states and tool availability.'],
    ['modules','Module Store','Hardware',4,'Demonstration hardware profiles and compatibility.'],
    ['scenarios','Scenario Store','Behavior','blocked','Versioned reusable behavior packages.'],
    ['settings','System Settings','Workspace','settings','Workspace appearance and adapter configuration.'],
  ].map(([id,name,group,view,description]) => ({id,name,group,view,description,status:view==='blocked'?'BLOCKED':'SIMULATED'}));
  const contracts = {
    schematic: {tools:['KiCad'], needs:['Versioned schematic artifacts','Symbol/footprint registry','ERC jobs','Native launch handshake']},
    pcb: {tools:['KiCad'],needs:['PCB artifact revisions','DRC jobs','Gerber/drill exports','External modification events']},
    logic:{tools:['Icarus Verilog','Verilator'],needs:['Digital model schema','Simulation jobs','Truth-table/waveform artifacts']},
    fpga:{tools:['Yosys','GHDL','nextpnr','GTKWave'],needs:['HDL source revisions','Target registry','Synthesis/place-and-route jobs']},
    ide:{tools:['CodeMirror','PlatformIO','GCC','clangd'],needs:['Protected source document adapter','Source revisions','Diagnostics and library operations']},
    build:{tools:['PlatformIO','Arduino CLI','ESP-IDF','CMake','Ninja'],needs:['Build job adapter','Progress and cancel contract','Verified artifact references']},
    deploy:{tools:['esptool','AVRDUDE','OpenOCD','pyOCD','dfu-util'],needs:['Device identity','Explicit operation confirmation','Deployment job and verification adapter']},
    debug:{tools:['GDB','OpenOCD'],needs:['Debug session transport','Breakpoint/step commands','Register/memory snapshots']},
    analyzer:{tools:['sigrok','libsigrok','PulseView'],needs:['Acquisition device registry','Measured samples','Trigger and decoder jobs']},
    commission:{tools:[],needs:['Connected device evidence','Physical check results','Safe actuator test contract']},
    iot:{tools:['Mosquitto'],needs:['Credential vault references','Connection/topic API','TLS/provisioning jobs','Offline queue contract']},
    mechanical:{tools:['FreeCAD','OpenSCAD'],needs:['Versioned STEP/STL artifacts','Native launch handshake','Parametric document contract']},
    manufacturing:{tools:['KiCad','OpenPnP'],needs:['Versioned fabrication artifacts','BOM/placement exports','Manufacturing package job']},
    packages:{tools:[],needs:['Package inventory and trust API','Architecture/resource compatibility','Install/update/rollback jobs']},
    scenarios:{tools:[],needs:['Scenario package schema','Version/trust registry','Import compatibility adapter']},
  };
  const commands = {
    RenameProject:['name'],SetWorkspace:['workspace'],ReplaceBoard:['board'],AddComponent:['profile'],
    RemoveComponent:['component_id'],ReconnectPin:['signal','gpio','disconnect'],ReplaceScenario:['rules','interval'],
    ReplaceDisplayDesigns:['designs'],SetSimulationConfiguration:['configuration'],RestoreRevision:['revision'],
    ReplaceCircuit:['nets','breadboards'],AddCircuitComponent:['id','profile','parameters'],RemoveCircuitComponent:['id'],
  };
  class Gateway {
    constructor(base, fetcher = (...args) => fetch(...args)) {
      const url = new URL(base);
      if (!['http:','https:'].includes(url.protocol) || url.username || url.password || url.search || url.hash) throw Error('Use an HTTP(S) API origin without credentials, query or fragment.');
      this.base = url.href.replace(/\/$/,''); this.fetcher=fetcher;
    }
    async request(path, body, signal) {
      if (!/^\/[a-zA-Z0-9/?=&_-]+$/.test(path) || path.includes('..')) throw Error('Invalid API path');
      const response=await this.fetcher(this.base+path,{method:body===undefined?'GET':'POST',headers:body===undefined?{}:{'Content-Type':'application/json'},body:body===undefined?undefined:JSON.stringify(body),signal,credentials:'omit',cache:'no-store'});
      let value; try {value=await response.json()} catch {throw Error('The engine returned an invalid JSON response')}
      if(!response.ok){const error=Error(value.error || 'HTTP '+response.status);error.status=response.status;throw error}
      return value;
    }
    registry(signal){return this.request('/api/engineering/registry',undefined,signal)}
    project(id,signal){this.id(id);return this.request('/api/engineering/projects/'+id,undefined,signal)}
    events(id,after=0,signal){this.id(id);if(!Number.isSafeInteger(after)||after<0)throw Error('Invalid event cursor');return this.request('/api/engineering/projects/'+id+'/events?after='+after,undefined,signal)}
    id(id){if(!/^[a-f0-9]{32}$/.test(id))throw Error('Use the 32-character PAOS project ID')}
    command(id,revision,command,args){this.id(id);if(!Number.isInteger(revision)||revision<1)throw Error('A real originating revision is required');if(!commands[command])throw Error('Unsupported PEE command');if(!args||typeof args!=='object'||Array.isArray(args)||JSON.stringify(Object.keys(args).sort())!==JSON.stringify([...commands[command]].sort()))throw Error('Unexpected or missing command arguments');return this.request('/api/engineering/projects/'+id+'/commands',{expected_revision:revision,command,arguments:args})}
    analyze(id,revision,kind,args={}){this.id(id);if(!['validate','simulate','circuit'].includes(kind))throw Error('Unsupported analysis');return this.request('/api/engineering/projects/'+id+'/'+kind,{expected_revision:revision,arguments:args})}
  }
  class Store {
    constructor(){this.listeners=new Set;this.state={mode:'prototype',status:'SIMULATED',revision:0,project:null,registry:null,results:[],events:[],error:null};}
    subscribe(fn){this.listeners.add(fn);return()=>this.listeners.delete(fn)}
    update(patch){this.state={...this.state,...patch};for(const fn of this.listeners)fn(this.state)}
    select(domain){if(this.state.mode==='prototype')return this.readPrototype?.(domain);const project=this.state.project;return {project,registry:this.state.registry,hardware:project?.model.hardware,circuit:project?.model.circuit,scenario:project?.model.behavior,simulation:project?.model.simulation,results:this.state.results,deployment:project?.model.deployment,workspace:project?.workspace}[domain]}
    result(result){if(!Number.isInteger(result.revision))throw Error('Result has no originating revision');this.update({results:[...this.state.results.slice(-49),{...result,stale:result.revision!==this.state.revision}]})}
    accept(project){if(!Number.isInteger(project.revision)||!project.model||!project.id)throw Error('Invalid PEE project snapshot');this.update({project,revision:project.revision,status:'READY',error:null,results:this.state.results.map(r=>({...r,stale:r.semantic_hash? r.semantic_hash!==project.semantic_hash : r.revision!==project.revision}))})}
  }
  class ProductionAdapter {
    constructor(gateway,store){this.gateway=gateway;this.store=store;this.cursor=0;this.generation=0}
    async connect(id){const generation=++this.generation;this.abort?.abort();this.abort=new AbortController;this.store.update({mode:'production',status:'DISCONNECTED',project:null,registry:null,results:[],error:null});try{const [registry,project]=await Promise.all([this.gateway.registry(this.abort.signal),this.gateway.project(id,this.abort.signal)]);if(generation!==this.generation)return;this.store.update({registry});this.store.accept(project);this.cursor=0;await this.sync()}catch(e){if(generation!==this.generation)return;this.store.update({status:'ERROR',error:e.message});throw e}}
    disconnect(){++this.generation;this.abort?.abort();this.store.update({mode:'prototype',status:'SIMULATED',project:null,registry:null,revision:0,results:[],events:[],error:null})}
    async dispatch(command,args){if(this.store.state.status!=='READY')throw Error('Connect a PEE project first');const generation=this.generation;try{const current=this.store.state.project;const result=await this.gateway.command(current.id,current.revision,command,args);if(generation!==this.generation)return;this.store.accept(result);return result}catch(e){if(generation===this.generation)this.store.update({status:e.status===409?'STALE':'ERROR',error:e.message});throw e}}
    async sync(){const current=this.store.state.project;if(!current)return;const generation=this.generation;const batch=await this.gateway.events(current.id,this.cursor,this.abort?.signal);if(generation!==this.generation)return;const events=batch.events||[];this.cursor=batch.cursor??this.cursor;this.store.update({events:[...this.store.state.events,...events].slice(-100)});if(events.some(e=>e.revision>current.revision)){const fresh=await this.gateway.project(current.id,this.abort?.signal);if(generation===this.generation)this.store.accept(fresh)}}
    async analyze(kind,args){const current=this.store.state.project;if(!current||this.store.state.status!=='READY')throw Error('Connect a PEE project first');const result=await this.gateway.analyze(current.id,current.revision,kind,args);this.store.result(result);return result}
  }
  const api={states,definitions,contracts,commands,Gateway,Store,ProductionAdapter};
  if(typeof module!=='undefined')module.exports=api;root.ParanodeEngineering=api;
})(typeof window==='undefined'?globalThis:window);
