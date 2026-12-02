// Run with the documented CUA browser API against an already selected local tab.
export async function runWorkspaceAcceptance(tab) {
  const results=[];
  const assert=(name,ok,detail)=>{results.push({name,status:ok?'PASS':'FAIL',detail});if(!ok)throw Error(name+': '+detail)};
  const started=new Date().toISOString();
  await tab.playwright.locator('#openApplications').click();
  assert('29 discoverable Studios',(await tab.playwright.locator('#studio-launcher .studio-launch-list button').count())===29);
  const entries=[
    ['Project Manager','#studio-projects'],['Board Manager','#w5'],['Component Manager','#studio-components'],
    ['Wiring Studio','[id="circuitView-Engineering"]'],['Breadboard Studio','#w2'],['Guided Build','[id="circuitView-Guided Build"]'],
    ['Schematic Studio','#studio-schematic'],['PCB Studio','#studio-pcb'],['Scenario Studio','#w3'],['Simulation Studio','#studio-simulation'],
    ['Power Studio','[id="circuitView-Electronics"]'],['Digital Logic Studio','#studio-logic'],['FPGA Studio','#studio-fpga'],
    ['Embedded IDE','#studio-ide'],['Build Center','#studio-build'],['Deploy Center','#studio-deploy'],['Debug Studio','#studio-debug'],
    ['Logic Analyzer','#studio-analyzer'],['Diagnostic Center','#studio-diagnostics'],['Commissioning Center','#studio-commission'],
    ['Display Designer','#w0'],['GPS Studio','#w1'],['IoT Studio','#studio-iot'],['Mechanical Studio','#studio-mechanical'],
    ['Manufacturing Studio','#studio-manufacturing'],['Engineering Package Manager','#studio-packages'],['Module Store','#w4'],
    ['Scenario Store','#studio-scenarios'],['System Settings','#studio-settings'],
  ];
  for(const [name,selector]of entries){
    await tab.playwright.locator('#openApplications').click();
    await tab.playwright.locator('#studio-launcher input').fill(name);
    await tab.playwright.locator('#studio-launcher .studio-launch-list button').click();
    await tab.playwright.locator(selector).waitFor({state:'visible'});
    assert('Open '+name,(await tab.playwright.locator(selector).count())===1,'One shared Workspace window');
    await tab.playwright.locator(selector+' .titlebar button').filter({hasText:'—'}).click();
  }
  await tab.playwright.locator('#openApplications').click();
  await tab.playwright.locator('#studio-launcher input').fill('System Settings');
  await tab.playwright.locator('#studio-launcher .studio-launch-list button').click();
  await tab.playwright.locator('#engineeringTheme').selectOption('light');
  assert('Light theme',(await tab.playwright.locator('body').getAttribute('data-theme'))==='light');
  await tab.playwright.locator('#engineeringTheme').selectOption('dark');
  await tab.playwright.locator('#openPalette').press('Control+k');
  await tab.playwright.locator('#studio-palette input').fill('Tile windows');
  assert('Keyboard command palette filters actions',(await tab.playwright.locator('#studio-palette .studio-launch-list button').count())===1);
  await tab.playwright.locator('#studio-palette .studio-launch-list button').click();
  await tab.playwright.locator('#wmArrange').selectOption('desktop');
  assert('Show Desktop',(await tab.playwright.locator('.window:not(.hidden)').count())===0);
  await tab.playwright.locator('#wmArrange').selectOption('desktop');
  await tab.playwright.locator('[data-wm=saveall]').click();
  assert('Save All succeeded',(await tab.playwright.locator('#wmState').innerText())==='Saved');
  await tab.reload();
  await tab.playwright.locator('#openApplications').waitFor({state:'visible'});
  assert('Extension layout restored',(await tab.playwright.locator('#studio-settings').count())===1);
  const errors=(await tab.dev.logs({levels:['error'],limit:100})).filter(e=>e.timestamp>=started&&!/404|Failed to load resource/.test(e.message));
  assert('No JavaScript errors',errors.length===0,JSON.stringify(errors));
  return{started,finished:new Date().toISOString(),results};
}
