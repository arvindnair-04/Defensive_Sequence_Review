const fs=require('fs'),vm=require('vm'),assert=require('assert');
for(const mid of [1886347,1899585,2015213,2017461]){
 const html=fs.readFileSync(`outputs/${mid}_4177/Tracking_Review.html`,'utf8');
 const scripts=[...html.matchAll(/<script[^>]*>([\s\S]*?)<\/script>/g)].map(x=>x[1]);
 const els={};let draws=0;
 const canvas=new Proxy({},{get:()=>()=>{draws++}});
 function element(id){return els[id]??=( {textContent:id==='data'?scripts[0]:'',_value:id==='filter'?'sample':'0',options:[],selectedIndex:-1,
 get value(){return id==='choice'?(this.options[this.selectedIndex]?.value??''):this._value},set value(v){v=String(v);if(id==='choice')this.selectedIndex=this.options.findIndex(o=>o.value===v);else this._value=v},
 set innerHTML(v){this.options=[];this.selectedIndex=-1},add(o){this.options.push(o);if(this.selectedIndex<0)this.selectedIndex=0},getContext:()=>canvas,addEventListener:()=>{}})}
 const ctx=vm.createContext({document:{getElementById:element},Option:function(t,v){this.text=String(t);this.value=String(v)},localStorage:{getItem:()=>null,setItem:()=>{}},setInterval:()=>{},setTimeout:()=>{},console});
 vm.runInContext(scripts[1],ctx);
 for(const mode of ['sample','demo','central','uncertain','all']){
 element('filter').value=mode;vm.runInContext('filter()',ctx);
 for(let i=0;i<element('choice').options.length;i++){
 element('choice').selectedIndex=i;vm.runInContext('select();jump(current().release_frame);save()',ctx);
 assert(element('timeline').textContent.startsWith('Frame '));assert(!element('selectionInfo').textContent.includes('undefined'));
 }
 }
 assert(draws>0);console.log(mid+': every selectable clip resolves, draws, jumps and saves across all filters');
}
