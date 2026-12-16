const base="https://cdn.jsdelivr.net/pyodide/v0.29.3/full/";
async function load(){
  importScripts(base+"pyodide.js");
  const py=await loadPyodide({indexURL:base});
  const read=async file=>{const r=await fetch(file);if(!r.ok)throw Error(file);return r};
  await Promise.all([py.loadPackage(["sqlalchemy","fastapi"]),read("engine.zip").then(async r=>py.unpackArchive(await r.arrayBuffer(),"zip"))]);
  py.FS.mkdir("/planner");
  py.FS.mount(py.FS.filesystems.IDBFS,{},"/planner");
  py.runPython(await (await read("start.py")).text());
  return py;
}
const ready=load();
const sync=(py,restore)=>new Promise((resolve,reject)=>py.FS.syncfs(restore,e=>e?reject(e):resolve()));
onmessage=async ({data:{id,method,path,body}})=>{
 try {
  const py=await ready;
  const match=path.match(/^\/api\/v1\/demos\/(\d+)$/);
  if(match){
    const file="demo"+match[1]+".json";
    const r=await fetch(file);
    if(r.ok)py.FS.writeFile(file,await r.text());
  }
  await navigator.locks.request("pokeplanner-db",async()=>{
    await sync(py,true);
    const result=JSON.parse(await py.globals.get("request")(method,path,body));
    if(method!=="GET")await sync(py,false);
    postMessage({id,result});
  });
 } catch(e){console.error(e);postMessage({id,error:String(e)})}
}
