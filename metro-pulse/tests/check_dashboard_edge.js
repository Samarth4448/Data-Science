// Smoke test synthetic no-accepted-day and identical zone labels on different keys.
const fs=require('fs'),vm=require('vm'),assert=require('assert');
const code=fs.readFileSync(process.argv[2],'utf8').match(/<script>([\s\S]*?)<\/script>/)[1];
const elements={};const document={getElementById:id=>elements[id]??={innerHTML:'',value:'all',addEventListener(t,cb){this.callback=cb}}};
vm.runInNewContext(code,{document,console});
assert(elements.kpis.innerHTML.includes('$44.68'));
assert.equal((elements.daily.innerHTML.match(/<circle /g)||[]).length,31);
assert(elements.daily.innerHTML.includes('2024-01-01: 0 accepted trips'));
assert(elements.zones.innerHTML.includes('Same · Queens (#1)'));
assert(elements.zones.innerHTML.includes('Same · Queens (#2)'));
assert(elements.manifest.innerHTML.includes('Verified'));
assert(elements.version.innerHTML.includes('v0.4.1'));
console.log('Synthetic dashboard edge smoke PASS.');
