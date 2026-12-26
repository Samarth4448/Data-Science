// Functional smoke test against actual offline report (Node DOM stub; not visual QA).
const fs=require('fs'), vm=require('vm'), assert=require('assert');
const html=fs.readFileSync(process.argv[2]||'reports/dashboard.html','utf8');
const code=html.match(/<script>([\s\S]*?)<\/script>/)[1];
const elements={};
const document={getElementById:id=>elements[id]??=( {innerHTML:'',value:'all',addEventListener(type,callback){this.callback=callback}} )};
vm.runInNewContext(code,{document,console});
assert(elements.kpis.innerHTML.includes('156,246'));
assert.equal((elements.heat.innerHTML.match(/class="cell"/g)||[]).length,168);
assert(elements.zones.innerHTML.includes('East Harlem North'));
elements.month.value='2024-02';elements.month.callback();
assert(elements.kpis.innerHTML.includes('49,910'));
assert(!elements.kpis.innerHTML.includes('156,246'));
assert.equal((elements.heat.innerHTML.match(/class="cell"/g)||[]).length,168);
assert(elements.manifest.innerHTML.includes('53,577'));
assert(!elements.manifest.innerHTML.includes('56,551'));
console.log('Offline dashboard JS smoke test PASS: all-month KPIs; February month switch; 168-cell heatmap; source counts.');
