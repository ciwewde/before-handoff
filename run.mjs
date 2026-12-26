// A small host for two pinned SparkACEHarness modules. No npm install or network is used.
import { readFile, stat, lstat } from 'node:fs/promises';
import { resolve, dirname, join } from 'node:path';
import { fileURLToPath, pathToFileURL } from 'node:url';
import { createHash } from 'node:crypto';
const dir = dirname(fileURLToPath(import.meta.url));
const tools = resolve(dir, '../official/packages/core/src/skills');
const out = resolve(dir,'../evidence');
const frozen = {
  'python-process.js':'c86ab540e9bebfdd37128531e2e8051851a549b150b0b4a2d72d73681820947b',
  'structured-executor.js':'225a1b5a67388ac3cb0a435f94062f0280c988cb456fede7ab915012737bcc92'
};
const op = process.argv[2];
const py = process.argv[3];
if (!['classify','deliver','test-gate'].includes(op) || !py?.startsWith('/')) throw Error('Usage: node run.mjs classify|deliver|test-gate /absolute/path/to/python3');
for (const [name,signature] of Object.entries(frozen)){
  const path=join(tools,name);
  if (!(await lstat(path)).isFile() || createHash('sha256').update(await readFile(path)).digest('hex')!==signature) throw Error('Unexpected Harness module: '+name);
}
if (!(await lstat(out)).isDirectory()) throw Error('Use a dedicated output directory.');
const {StructuredSkillExecutor}=await import(pathToFileURL(join(tools,'structured-executor.js')));
const engine=new StructuredSkillExecutor({directory:dir});
const operation=op==='test-gate'?'classify':op;
const allowed = {
  classify:{read:[join(dir,'cases.json')],write:[join(out,'trace.json')]},
  deliver:{read:[join(dir,'cases.json'),join(out,'trace.json'),join(dir,'review-template.html')],write:['review.html','queue.csv','checks.json'].map(n=>join(out,n))}
}[operation];
const authorize=async({tool,targets,skill,operation:requested})=>{
  if (skill!=='handoff-review'||requested!==operation||!Object.hasOwn(allowed,tool)||!targets.length) throw Error('Unexpected skill access');
  for (const target of targets) {
    if(!allowed[tool].includes(target)|| (tool==='write' && op==='test-gate')) throw Error('DENIED: '+tool);
    try{
      const s=await lstat(target);
      if(!s.isFile()||s.nlink!==1) throw Error('Refusing links and special files');
    }catch(e){if(e.code!=='ENOENT'||tool!=='write')throw e;}
  }
  console.log('Authorized',tool,targets.map(t=>t.split('/').at(-1)).join(', '));
};
const env={PATH:'/usr/bin:/bin',LC_ALL:'en_US.UTF-8',LANG:'en_US.UTF-8',HOME:resolve(dir,'../sandbox_tmp'),TMPDIR:resolve(dir,'../sandbox_tmp'),PYTHONDONTWRITEBYTECODE:'1',VECLIB_MAXIMUM_THREADS:'2',OMP_NUM_THREADS:'2',HF_HUB_OFFLINE:'1',GGML_METAL_DISABLE:'1',HOST_NODE:process.version};
const started=Date.now();
try{
  const answer=await engine.execute({
    skill:{id:'handoff-review',executor:'manifest.json'},baseDirectory:dir,runtimeDirectory:dir,
    operation,parameters:{},directory:dir,python:py,signal:AbortSignal.timeout(1200000),environment:env,authorize
  });
  if(op==='test-gate') throw Error('Write block failed');
  for (const target of allowed.write){
    const s=await stat(target);
    if (!s.isFile()||s.size<80||s.mtimeMs+1000<started) throw Error('Output absent or stale');
  }
  console.log('Harness complete',operation,answer,Date.now()-started,'ms');
}catch(error){
  if(op==='test-gate' && error.message==='DENIED: write')console.log('PASS: simulated write refusal reached before inference');
  else throw error;
}
