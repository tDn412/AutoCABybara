const {chromium}=require(process.env.PLAYWRIGHT_MODULE||'playwright');
(async()=>{
const browser=await chromium.launch({executablePath:process.env.CHROMIUM_PATH,headless:true,args:['--no-sandbox']});const page=await browser.newPage();const errors=[];page.on('pageerror',e=>errors.push(e.message));
await page.setContent('<div id="autocab-progress"></div>');await page.addScriptTag({path:require('node:path').resolve(__dirname,'../app/static/cab/autocab-ui.js')});
await page.evaluate(()=>{
 let polls=0;const events=[];const now=()=>new Date().toISOString();
 const fixture=()=>({job_id:'job-qa',created_at:now(),attempts:1,status:polls>=5?'COMPLETE':'RUNNING',progress:AutoCABProgress.steps.map(([step,title],position)=>({step,title,status:polls>=5?'COMPLETE':position===3?'RUNNING':position<3?'COMPLETE':'PENDING',outcome:polls>=5?'COMPLETE':null,started_at:now(),finished_at:polls>=5?now():null})),advisory:polls>=5?{status:'COMPLETE',summary:{scope:'QA'},policy_evaluation:{clauses:[]}}:null});
 const request=async url=>{
  if(url.endsWith('/jobs'))return {jobs:[fixture()]};
  if(url.includes('/events?')){const seq=events.length+1;events.push({seq,step:'MOP',timestamp:now(),level:'INFO',code:'QA_PROGRESS',message:'QA update '+seq});return {events:events.slice(-1),next_seq:seq,has_more:false};}
  polls++;return fixture();
 };
 window.qa=AutoCABProgress.create({context:()=>({cr:'QA_CR',data:{autocab:{configured:true,latest:null}},busy:false}),request,onComplete:()=>{}});qa.mount();
});
await page.locator('.autocab-log tbody tr button').first().waitFor();await page.locator('.autocab-data summary').click();await page.locator('[name=actor]').fill('Keep actor');await page.locator('[name=reason]').fill('Keep reason');await page.locator('[name=file]').setInputFiles({name:'keep.json',mimeType:'application/json',buffer:Buffer.from('{}')});
await page.evaluate(()=>{window.originalForm=document.querySelector('.autocab-data form');window.originalFile=document.querySelector('[name=file]');});
await page.locator('[data-ac=detail]').first().click();await page.waitForFunction(()=>document.querySelector('.autocab-flow-heading h3').textContent.includes('Hoàn tất'),{timeout:15000});
const result=await page.evaluate(()=>({sameForm:originalForm===document.querySelector('.autocab-data form'),sameFile:originalFile===document.querySelector('[name=file]'),actor:originalForm.elements.actor.value,file:originalFile.files[0].name,dialogOpen:document.querySelector('dialog').open,rows:document.querySelectorAll('.autocab-log tbody tr').length,submitEnabled:!originalForm.querySelector('button').disabled}));
console.log(JSON.stringify({...result,errors}));if(!result.sameForm||!result.sameFile||result.actor!=='Keep actor'||result.file!=='keep.json'||!result.dialogOpen||result.rows<5||!result.submitEnabled||errors.length)throw Error('Live form regression');await browser.close();
})().catch(e=>{console.error(e.message);process.exit(1)});
