import React,{useState,useEffect,useRef} from "react"
import "./style-board.css"
const blank=()=>({name:"",art_direction:"",geometry_style:"简洁轮廓",material_style:"哑光",negative_constraints:["无商标"],palette:["#21334a","#739895","#e9daba","#efaaa8","#ac525a"],character_heads:null as number|null,camera:{pitch_degrees:45,yaw_degrees:0,projection:"orthographic"},target:"godot4",unit:"m",reference_images:[],budgets:[{category:"prop",max_triangles:1500,max_texture_edge:1024,lod_required:false}]})
const categories="building vegetation prop infrastructure vehicle character ground other".split(" ")
export function Style({pid,csrf}:{pid:string,csrf:string}){
 const url="/api/v1/projects/"+pid+"/styles"
 const [s,set]=useState<any>(),[d,edit]=useState(blank),[ref,pick]=useState<any>(null),[reason,note]=useState(""),[err,error]=useState(""),[busy,wait]=useState(false)
 const pending=useRef<any>(null)
 function open(x?:any){pick(x?.ref??null);edit(x?.record.payload??blank());note("")}
 async function load(last=false){
  const r=await fetch(url)
  if(!r.ok)throw Error("读取失败，请检查会话")
  const data=await r.json();set(data)
  if(last)open(data.history.filter((x:any)=>x.ref.kind==="style_profile").at(-1))
 }
 useEffect(()=>{load().catch(e=>error(e.message))},[])
 async function send(path:string,command:string,payload:any,confirmation=""){
  if(busy)return
  const body=JSON.stringify({command,payload})
  if(pending.current && pending.current.body!==body){error("请先核对未决操作");return}
  const key=pending.current?.key??crypto.randomUUID()
  pending.current={body,key};wait(true);error("")
  try{
   const r=await fetch(url+"/"+path,{method:"POST",headers:{"Content-Type":"application/json","X-CSRF-Token":csrf,"Idempotency-Key":key,"X-Confirm":confirmation},body})
   if(r.status>=500)throw Error()
   pending.current=null
   if(!r.ok){error(r.status===409?"版本或审批冲突，请核对最新修订":"未保存，请检查内容与权限");return}
   await load(path==="records")
  }catch{error("请刷新核对结果，未自动重发")}finally{wait(false)}
 }
 if(!s)return <p>{err||"正在读取风格…"}</p>
 const version={expected_row_version:s.version},head=ref&&s.heads[ref.entity_id],old=ref&&head.revision_id!==ref.revision_id
 const approved=ref&&!old&&s.reviews[ref.entity_id]?.decision==="approve"
 const patch=(x:Partial<typeof d>)=>edit({...d,...x})
 const original=s.history.find((x:any)=>x.ref.revision_id===ref?.revision_id)
 const dirty=original&&JSON.stringify(original.record.payload)!==JSON.stringify(d)
 function review(decision:string){
  if(decision==="approve"&&!confirm("确认该修订的分类预算及来源，并同意用于后续资产生产？"))return
  send("reviews","submit_review",{...version,gate:"style",decision,reason,target_ref:ref,evidence_refs:[],waived_advisory_codes:[]},"budget-production-"+ref.content_sha256)
 }
 return <div className="direction">
 <h2>美术风格</h2><p>当前生效 · {s.history.find((x:any)=>x.ref.revision_id===s.current?.revision_id)?.record.payload.name??"尚未选定或需重新批准"}</p>
 {err&&<p role="alert">{err} <button onClick={()=>load().catch(e=>error(e.message))}>重新读取</button></p>}
 <fieldset disabled={busy}>
 <div><button onClick={()=>open()}>＋ 新方向</button>
 {s.history.map((x:any,i:number)=>x.ref.kind==="style_profile"&&<button key={i} onClick={()=>open(x)}>{x.record.payload.name} · #{i+1}</button>)}</div>
 <fieldset disabled={!!old}>
 <label>风格名称<input value={d.name} onChange={e=>patch({name:e.target.value})}/></label>
 <label>美术方向<textarea value={d.art_direction} onChange={e=>patch({art_direction:e.target.value})}/></label>
 <div className="swatches">{d.palette.map((c,i)=><label key={i}><input aria-label={"色彩"+i} type="color" value={c} onChange={e=>patch({palette:d.palette.map((v,j)=>i===j?e.target.value:v)})}/>{c}</label>)}</div>
 <button disabled={d.palette.length>=24} onClick={()=>patch({palette:[...d.palette,"#ffffff"]})}>＋ 色彩</button>
 <button disabled={d.palette.length===1} onClick={()=>patch({palette:d.palette.slice(0,-1)})}>移除末色</button>
 <div className="strip">
 <label>几何<input value={d.geometry_style} onChange={e=>patch({geometry_style:e.target.value})}/></label>
 <label>材质<input value={d.material_style} onChange={e=>patch({material_style:e.target.value})}/></label>
 <label>头身<input type="number" value={d.character_heads??""} onChange={e=>patch({character_heads:e.target.value?+e.target.value:null})}/></label>
 <label>投影<select value={d.camera.projection} onChange={e=>patch({camera:{...d.camera,projection:e.target.value}})}><option>orthographic</option><option>perspective</option></select></label>
 {(["pitch_degrees","yaw_degrees"] as const).map((k,i)=><label key={k}>{i?"水平":"俯视"} °<input type="number" value={d.camera[k]} onChange={e=>patch({camera:{...d.camera,[k]:+e.target.value}})}/></label>)}
 </div>
 <label>负约束 · 每行一项<textarea value={d.negative_constraints.join("\n")} onChange={e=>patch({negative_constraints:e.target.value.split("\n")})}/></label>
 <h3>性能预算 · Godot 4 / m</h3>
 {d.budgets.map((b,i)=>{
 const update=(x:Partial<typeof b>)=>patch({budgets:d.budgets.map((a,j)=>i===j?{...b,...x}:a)})
 return <div className="strip" key={i}><select value={b.category} onChange={e=>update({category:e.target.value})}>{categories.map(c=><option key={c}>{c}</option>)}</select>
 <label>三角面<input type="number" value={b.max_triangles} onChange={e=>update({max_triangles:+e.target.value})}/></label>
 <label>贴图边长<input type="number" value={b.max_texture_edge} onChange={e=>update({max_texture_edge:+e.target.value})}/></label>
 <label>LOD<input type="checkbox" checked={b.lod_required} onChange={e=>update({lod_required:e.target.checked})}/></label>
 <button disabled={d.budgets.length===1} onClick={()=>patch({budgets:d.budgets.filter((_,j)=>j!==i)})}>移除</button></div>})}
 <button disabled={d.budgets.length>=8} onClick={()=>patch({budgets:[...d.budgets,{...d.budgets[0],category:categories.find(c=>!d.budgets.some(b=>b.category===c))!}]})}>＋ 分类</button>
 <button disabled={!d.name||!d.art_direction} onClick={()=>send("records","new_revision",{...version,kind:"style_profile",base_ref:ref,entity_id:ref?.entity_id??null,input_refs:[],payload:d})}>保存草稿</button>
 </fieldset>
 {ref&&<><small>{old?"只读历史":"当前修订"} · {ref.content_sha256}</small>
 {!old&&!dirty&&<><input placeholder="审核理由" value={reason} onChange={e=>note(e.target.value)}/>
 {Object.entries(approved?{revoke:"撤销批准"}:{approve:"批准此版本",reject:"拒绝",request_changes:"退回"}).map(([k,v])=><button disabled={!reason.trim()} key={k} onClick={()=>review(k)}>{v}</button>)}
 {approved&&<button onClick={()=>send("select","select_style",{...version,target_ref:ref})}>设为项目风格</button>}</>}</>}
 </fieldset></div>
}
