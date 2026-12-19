import {readFileSync as read,writeFileSync as write,existsSync,mkdirSync} from 'node:fs'
import {resolve} from 'node:path'
import {pathToFileURL} from 'node:url'
import {chromium} from 'playwright'
import assert from 'node:assert/strict'
import {execFileSync} from 'node:child_process'
const n=process.argv[2],w='workshop/',txt=p=>read(w+p,'utf8'),info=JSON.parse(txt('orders.json'))[n]
assert.equal(read('SAIG_CURRENT.txt','utf8'),n)
const dir='deliverables/order-'+n+'/',entry=dir+'index.html',demo=pathToFileURL(resolve(entry)).href
mkdirSync(dir+'screenshots',{recursive:true})
const [body,script]=txt(n+'.html').split('<!--logic-->')
const context={body,script:(['29','22'].includes(n)?txt('press.js')+'\n':'')+script,n,title:info.title,red:info.red.replaceAll('\n',' · ')}
let source=txt('base.html').replace(/\{\{(\w+)\}\}/g,(_,k)=>context[k])
if(n==='25')source=(await import('../workshop/ocr-build.mjs')).pack(source)
write(entry,source)
const browser=await chromium.launch({headless:true})
try{
 const p=await browser.newPage({viewport:n==='28'?{width:410,height:890}:{width:1480,height:990},deviceScaleFactor:1})
 const errors=[],shots=[],docs=[],products=[]
 p.on('pageerror',e=>(console.log(e.message),errors.push(e.message)));p.on('request',r=>{if(/^https?:/.test(r.url()))errors.push(r.url())})
 p.setDefaultTimeout(15000)
 const click=s=>p.getByText(s,{exact:true}).first().click()
 const shot=async name=>{await p.waitForTimeout(180);const path=dir+'screenshots/0'+(shots.length+1)+'-'+name+'.png';await p.screenshot({path,fullPage:true});shots.push(path)}
 const download=async (action,file)=>{let wait=p.waitForEvent('download');await action();let d=await wait;const path=dir+(file||d.suggestedFilename());await d.saveAs(path);products.push(path);return path}
 const start=Date.now()
 await p.goto(demo)
 const result=await (await import('../workshop/'+n+'.mjs')).run({p,shot,click,dir,download,assert,read,write,products,execFileSync,start})
 assert.deepEqual(errors,[]);assert.equal(shots.length,5)
 const {summary,tests,limits,steps,guide,status='ready'}=result
 const page='# #'+n+' '+info.title+'\n\n**本机离线 · '+info.red.replaceAll('\n',' · ')+'**\n\n双击同目录 [index.html](index.html)，使用 Chrome 或 Edge。'+summary+'\n\n'+guide+'\n\n| 官方验收 | 分值 | 复核方法 |\n|---|---:|---|\n'+info.checks.map(([label,score],i)=>'| '+label+' | '+score+' | '+result.checks[i]+' |').join('\n')+'\n\n**本机实测**　'+tests+'\n\n**边界**　'+limits+'\n\n'+shots.map((s,i)=>'[图 '+(i+1)+']('+s.slice(dir.length)+')').join(' · ')+'\n\n'+products.map(s=>'['+s.slice(dir.length)+']('+s.slice(dir.length)+')').join(' · ')
 const talk='# #'+n+' 五分钟演示\n\n'+steps.map((s,i)=>'## '+i+':00–'+(i+1)+':00\n\n'+s).join('\n\n')+'\n\n## 红线清单\n\n'+info.red.split('\n').map(s=>'- [ ] '+s).join('\n')+'\n- [ ] '+result.safety+'\n- [ ] 全程使用授权样例，演示结束关闭页面，妥善保管导出件。\n'
 for(let [file,content] of [['一页说明.md',page],['现场5分钟演示与红线清单.md',talk]]){write(dir+file,content);docs.push(dir+file)}
 for(const f of [...shots,...docs,...products])assert(read(f).length>100,f)
 const manifest={order:n,title:info.title,status,demo,start:'.\\'+entry.replaceAll('/','\\'),summary,tests,limits,screenshots:shots,docs:[...docs,...products]}
 write(dir+'dispatch.json',JSON.stringify(manifest,null,2),{flag:'wx'})
 console.log(n,status,tests,'elapsed ms',Date.now()-start)
}finally{await browser.close()}