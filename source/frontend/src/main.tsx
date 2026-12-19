import {useState,useEffect,useRef} from 'react'
import {createRoot} from 'react-dom/client'
import {PanelsTopLeft,ShieldCheck,EyeOff,Eye,FileSpreadsheet,Printer,ArrowUpFromLine,Download,
  WandSparkles,RefreshCcw,FlaskConical,Table2,MapPinned,Tags,Check,ScanLine,
  ChevronRight,CircleCheck, Radar, X, Plus, Trash2, CircleAlert, LockKeyhole, ReceiptText} from 'lucide-react'
import './style.css'

if(location.pathname==='/') history.replaceState(null,'','/order/27')
const api='/api/27/'
const note='本机离线运行 · 历史报价单不外传 · 当前为自拟示例数据'
const labels:Record<string,string>={point:'点位号',sku:'物料编码',name:'物料名称',place:'点位名称',width:'宽/长(m)',height:'高(m)',count:'数量',unit:'单位',price:'单价',basis:'计价量',subtotal:'未税小计',net:'未税合计',rate:'报价税率',tax:'税额',total:'含税总计',upper:'人民币大写',agreed_rate:'约定税率'}
const sheets=[
  {key:'lines',name:'物料报价单',icon:Table2,fields:['point','sku','name','width','height','count','unit','price','basis','subtotal']},
  {key:'points',name:'点位清单',icon:MapPinned,fields:['point','place','sku','width','height','count']},
  {key:'prices',name:'标准价格表',icon:Tags,fields:['sku','name','unit','price']}
] as const
const rules=['计价量与尺寸','价格与单位','行小计','未税汇总','税率与税额','人民币大写','点位完整性','重复与幽灵项','公式与有效值']
type Row=Record<string,string>
type Sheet=typeof sheets[number]['key']
type Book=Record<Sheet,Row[]> & {agreed_rate:string,totals:Row,deviations:Row}
type Issue={rule:string,sheet:string,field:string,row:number,actual:string,expected:string,reason:string,point:string}
type Report={book:Book,findings:Issue[],calculated:Row,revised:Row|null,expected_upper:string}
const filenames=['示例报价单_正确基准版.xlsx','示例报价单_含5处典型错漏演练版.xlsx','物料报价单_标准修订版.xlsx']
function currency(v:string){
  if(!v||!/^[-]?\d+(\.\d+)?$/.test(v)) return '—'
  const [a,b='']=v.split('.')
  return '¥ '+a.replace(/\B(?=(\d{3})+(?!\d))/g,',')+'.'+b.padEnd(2,'0')
}
// Percent conversion is a decimal point shift; financial math stays on the server.
function shift(v:string,n:number){
  if(!/^\d+(\.\d*)?$/.test(v))return v
  const [a,b='']=v.split('.'), s='00'+a+b+'00', cut=a.length+2+n
  return s.slice(0,cut).replace(/^0+(?=\d)/,'')+('.'+s.slice(cut)).replace(/0+$/,'').replace(/^\.$/,'')
}
async function request(url:string,data?:Book|FormData){
  const r=await fetch(api+url,data?{method:'POST',...(data instanceof FormData?{body:data}:{headers:{'Content-Type':'application/json'},body:JSON.stringify(data)})}:{})
  if(!r.ok){
    const d=(await r.json()).detail
    throw Error(typeof d==='string'?d:'请检查输入长度和行数')
  }
  return r
}
function App(){
  const [data,setData]=useState<Report>(),[tab,setTab]=useState(0),[mask,setMask]=useState(false)
  const [status,setStatus]=useState('正在连接本机…'),[err,setErr]=useState(''),[drag,setDrag]=useState(false)
  const [preview,setPreview]=useState(''),[busy,setBusy]=useState(false)
  const file=useRef<HTMLInputElement>(null), frame=useRef<HTMLIFrameElement>(null)
  const seq=useRef(0),timer=useRef<number>(0)
  const b=data?.book, issues=data?.findings||[], current=sheets[tab]
  const show=(s:string)=>mask?'••••':s
  const fault=(e:unknown)=>setErr(e instanceof Error&&e.message!=='Failed to fetch'?e.message:'无法连接本机服务，请检查 8002 端口')
  async function load(url:string,body?:Book|FormData,label='基准示例'){
    const id=++seq.current
    window.clearTimeout(timer.current)
    setBusy(true);setErr('')
    try{
      const report:Report=await (await request(url,body)).json()
      if(seq.current===id){setData(report);setStatus(label);setTab(0)}
    }catch(e){if(seq.current===id)fault(e)}
    finally{if(seq.current===id)setBusy(false)}
  }
  useEffect(()=>{void load('sample')},[])
  function upload(f?:File){
    if(!f)return
    const form=new FormData(); form.append('file',f)
    void load('upload',form,'本机 Excel 已导入')
  }
  function edit(change:(q:Book)=>void){
    if(!data||mask)return
    const book=structuredClone(data.book)
    change(book)
    const id=++seq.current
    setData({...data,book});setBusy(true);setErr('');setStatus('正在核算…')
    window.clearTimeout(timer.current)
    timer.current=window.setTimeout(async()=>{
      try{
        const report=await (await request('audit',book)).json()
        if(seq.current===id){setData(report);setStatus('在线编辑 · 已重算')}
      }catch(e){if(seq.current===id){fault(e);setStatus('重算失败')}}
      finally{if(seq.current===id)setBusy(false)}
    },180)
  }
  async function save(i:number){
    try{
      const blob=await (await request(i===2?'repair.xlsx':'sample.xlsx?drill='+(i===1),i===2?b:undefined)).blob()
      const a=document.createElement('a')
      a.href=URL.createObjectURL(blob);a.download=filenames[i];a.click()
      setTimeout(()=>URL.revokeObjectURL(a.href),2000)
    }catch(e){fault(e)}
  }
  async function print(){
    try{setPreview(await (await request('print?mask='+mask,b)).text())}catch(e){fault(e)}
  }
  const bad=(sheet:string,row:number,key:string)=>issues.some(i=>i.sheet===sheet&&i.row===row&&i.field===key)
  function jump(i:Issue){
    const target=sheets.findIndex(s=>s.name===i.sheet)
    setTab(target)
    window.setTimeout(()=>{
      const el=document.getElementById([target,i.row,i.field].join('-'))
      el?.scrollIntoView({behavior:'smooth',block:'center',inline:'center'})
      el?.focus({preventScroll:true})
    },40)
  }
  function rateInput(agreed:boolean){
    if(!b)return null
    const rate=agreed?b.agreed_rate:b.totals.rate,key=agreed?'agreed_rate':'rate'
    return <label className={'rate '+(issues.some(i=>i.field===key)?'wrong':'')}>{labels[key]}
      <input id={agreed?'2-3-agreed_rate':'0-'+(6+b.lines.length)+'-rate'} key={mask?'masked':status+':'+rate}
       readOnly={mask} list="rates" aria-label={labels[key]} defaultValue={show(shift(rate,2))}
       onBlur={e=>{const v=shift(e.target.value,-2);if(v!==rate&&!mask)edit(q=>{if(agreed)q.agreed_rate=v;else q.totals.rate=v})}}
       onKeyDown={e=>{if(e.key==='Enter')e.currentTarget.blur()}}/>%</label>
  }
  const canRun=!busy&&!!data?.revised
  const upper=b?.totals.upper||'',expected=data?.expected_upper||''
  return <div className="tabular-nums" onDragOver={e=>{e.preventDefault();setDrag(true)}} onDragLeave={e=>{if(!e.relatedTarget)setDrag(false)}}
    onDrop={e=>{e.preventDefault();setDrag(false);upload(e.dataTransfer.files[0])}}>
    <header><div className="wrap flex items-center justify-between gap-3 flex-wrap">
      <div className="flex items-center gap-3"><span className="brand"><PanelsTopLeft size={23}/></span><strong>蜂鸟创意</strong><span className="sep"/>报价核算工作台 <small>＃27</small></div>
      <div className="notice"><ShieldCheck size={16}/>{note}</div>
      <button className="quiet" aria-pressed={mask} onClick={()=>setMask(!mask)}>{mask?<EyeOff/>:<Eye/>}脱敏掩码展示<span className={'toggle '+(mask?'on':'')}/></button>
    </div></header>
    <main className="wrap">
      <div className="top flex items-center justify-between gap-3 flex-wrap">
        <div><h1>活动物料报价核算</h1><div className="sub">江岸区活动布置　/　{status}</div></div>
        <div className="flex gap-2 flex-wrap">
          <input type="file" hidden accept=".xlsx" ref={file} onChange={e=>{upload(e.target.files?.[0]);e.target.value=''}}/>
          <button onClick={()=>file.current?.click()} title="也可将 .xlsx 文件拖至页面"><ArrowUpFromLine/>导入 Excel</button>
          <button disabled={!canRun} onClick={print}><Printer/>打印预览</button>
          <button className="primary" disabled={!canRun||mask} onClick={()=>save(2)}><Download/>导出修复版 Excel</button>
        </div>
      </div>
      {err&&<div role="alert" className="warning">{err}<button onClick={()=>setErr('')}><X/></button></div>}
      {mask&&<div className="warning"><LockKeyhole/>已隐藏明细、金额与打印数据。关闭脱敏后可编辑及导出修复版。</div>}
      <section className="tools flex items-center flex-wrap">
        <button onClick={()=>load('sample')}><RefreshCcw/>加载基准示例</button>
        <button onClick={()=>save(0)}><FileSpreadsheet/>下载基准 Excel</button>
        <button onClick={()=>save(1)}><Download/>下载 5 处错漏演练 Excel</button>
        <button className="simulate" disabled={!canRun} onClick={()=>load('inject',b,'演练模式 · 从清单重建后注入')}><FlaskConical/>模拟注入 5 处错漏</button>
        <span className="ml-auto text-xs pr-3">支持拖放 .xlsx 至页面</span>
      </section>
      {b&&data&&<>
        <datalist id="rates">{['0','1','3','6','9','13'].map(n=><option key={n} value={n}/>)}</datalist>
        <section className="stats">
          <article><span>原单实算 · 未税合计</span><b>{show(currency(data.calculated.net))}</b></article>
          <article><span>税额 <small>{show(shift(b.totals.rate,2))}%</small></span><b>{show(currency(data.calculated.tax))}</b></article>
          <article><span>原单实算 · 含税总计</span><b>{show(currency(data.calculated.total))}</b></article>
          <article className="hero"><span>按标准修订 · 含税总计<ReceiptText size={20}/></span><b>{data.revised?show(currency(data.revised.total)):'待核实清单'}</b></article>
        </section>
        <div className="layout">
          <div className="min-w-0">
            <section className="panel">
              <nav>{sheets.map(({name,key,icon:Icon},i)=><button key={key} onClick={()=>setTab(i)} className={i===tab?'selected':''}><Icon/>{name}<small>{key==='points'?new Set(b.points.map(p=>p.point)).size:b[key].length}</small></button>)}</nav>
              <div className="controls flex items-center justify-between flex-wrap gap-2">
                <div className="flex flex-wrap gap-3">{rateInput(true)}{rateInput(false)}</div>
                <button className="quiet" disabled={mask||b[current.key].length>=500} onClick={()=>{edit(q=>q[current.key].push(Object.fromEntries(current.fields.map(k=>[k,'']))));requestAnimationFrame(()=>{const el=document.querySelector('.gridwrap')!;el.scrollTop=el.scrollHeight})}}><Plus/>新增一行</button>
              </div>
              <div className="gridwrap" key={tab}>
                <table className={'sheet '+current.key}><thead><tr><th>#</th>{current.fields.map(k=><th key={k} className={k}>{labels[k]}</th>)}<th/></tr></thead>
                  <tbody>{b[current.key].map((row,i)=><tr key={i}><td>{i+5}</td>
                  {current.fields.map(k=><td key={k} className={k}><input id={[tab,i+5,k].join('-')} aria-label={labels[k]+(i+5)} maxLength={100} readOnly={mask}
                    className={bad(current.name,i+5,k)?'wrong':''} value={show(row[k])} title={show(row[k])}
                    onChange={e=>edit(q=>q[current.key][i][k]=e.target.value)}/></td>)}
                  <td><button className="delete" disabled={mask} aria-label={'删除第'+(i+5)+'行'} onClick={()=>edit(q=>q[current.key].splice(i,1))}><Trash2 size={14}/></button></td></tr>)}</tbody>
                </table>
              </div>
              <div className="foot flex justify-between flex-wrap gap-2"><span>直接编辑单元格 · 尺寸单位为米 · 非适用尺寸填 1</span><span>金额单位　CNY 元</span></div>
            </section>
            <section className="panel upper">
              <h2><ScanLine/>人民币大小写逐字核对栏 <em className={upper===expected?'pass':'fail'}>{upper===expected?'逐字相符':'存在差异'}</em></h2>
              <div className="summary">{['net','tax','total'].map((key,i)=><label key={key}>填报{labels[key]}
                <input id={'0-'+(5+b.lines.length+[0,2,3][i])+'-'+key} className={issues.some(x=>x.field===key)?'wrong':''} readOnly={mask} value={show(b.totals[key])} onChange={e=>edit(q=>q.totals[key]=e.target.value)}/></label>)}</div>
              <label>手填大写<input id={'0-'+(9+b.lines.length)+'-upper'} readOnly={mask} value={show(upper)} className={upper!==expected?'wrong':''} onChange={e=>edit(q=>q.totals.upper=e.target.value)}/></label>
              {[upper,expected].map((v,i)=><div className="chars" key={i}>{i?'标准大写':'原单大写'}<div>{mask?'••••':Array.from({length:Math.max(upper.length,expected.length)},(_,j)=><span className={upper[j]===expected[j]?'':i?'good':'different'} key={j}>{v[j]||'∅'}</span>)}</div></div>)}
            </section>
          </div>
          <aside className="panel">
            <h2><Radar/>错漏体检雷达报告 <small className="ml-auto">R1 – R10</small></h2>
            <div className={'overview '+(issues.length?'alert':'')}><div className="radar">{issues.length?<CircleAlert/>:<Check/>}</div>
              <div><strong>{issues.length?'发现 '+issues.length+' 项错漏':'未发现错漏'}</strong><p>{issues.length?'点击报告定位原始单元格':'9 类规则已核对 · 0 项待修复'}</p></div></div>
            {!!issues.length&&<div className="results">{issues.map((it,i)=><button className="result" key={i} onClick={()=>jump(it)}>
              <div><em className="fail">{it.rule}</em><b>{labels[it.field]}</b><ChevronRight className="ml-auto"/></div>
              <p>{it.sheet} · 第 {it.row} 行 {it.point?' · '+show(it.point):''}</p>
              <div className="values">当前 <s>{show(it.actual||'空白')}</s> 应为 <b>{show(it.expected||'空白')}</b></div><p>{it.reason}</p>
            </button>)}</div>}
            {!issues.length&&<div className="checks">{rules.map((r,i)=><div key={r}><span>R{i+1}</span>{r}<CircleCheck size={16}/></div>)}</div>}
            <div className="fix"><button className="primary" disabled={!canRun||!issues.length||mask} onClick={()=>load('repair',b,'R10 · 已全部修复')}><WandSparkles/>一键全部修复</button>
            <p>{data.revised?'R10 按点位、标准价格与约定税率重建':'请先修正价格表或点位清单中的异常'}</p></div>
          </aside>
        </div>
      </>}
    </main>
    {drag&&<div className="drop">松开以审计本机 .xlsx 文件</div>}
    {preview&&<div className="overlay"><section className="dialog"><div className="flex items-center gap-3"><b>正式报价单 · 修订预览</b>
      <button className="primary ml-auto" onClick={()=>frame.current?.contentWindow?.print()}><Printer/>打印</button><button onClick={()=>setPreview('')}><X/>关闭</button></div>
      <iframe ref={frame} title="正式报价单" srcDoc={preview}/></section></div>}
  </div>
}
createRoot(document.getElementById('root')!).render(<App/>)
