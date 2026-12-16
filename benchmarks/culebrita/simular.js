// Simula ui/culebrita/index.html sin navegador: node benchmarks/culebrita/simular.js ui/culebrita/index.html reposo:3 buscando:4 … > sec.json
const fs=require('fs');
const code=fs.readFileSync(process.argv[2],'utf8').split('<script>')[1].split('</script>')[0];
let now=0,cb=null;
const ctx=new Proxy({},{get:(o,k)=>k in o?o[k]:()=>{},set:(o,k,v)=>(o[k]=v,true)});
global.document={getElementById:()=>({getContext:()=>ctx}),body:{classList:{add(){}}}};
global.innerWidth=300;global.innerHeight=200;global.devicePixelRatio=1;
global.addEventListener=()=>{};global.matchMedia=()=>({matches:false});
global.performance={now:()=>now};global.location={search:''};
global.requestAnimationFrame=f=>{cb=f};global.setInterval=()=>{};global.window=global;
eval(code.replace('const N=','globalThis.__get=()=>pts;const N='));
const out=[];
for(const tramo of process.argv.slice(3)){const [e,sg]=tramo.split(':');culebrita.recibir({estado:e});
 for(let f=0;f<+sg*60;f++){now+=1000/60;const c=cb;cb=null;c(now);out.push({e,p:__get().map(p=>[+p.x.toFixed(2),+p.y.toFixed(2)])})}}
console.log(JSON.stringify(out));
