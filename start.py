import json,httpx
from platinum.storage import Base,Repository,database_engine
from platinum.api import create_app,Trainer,SCENARIOS
engine=database_engine("sqlite:////planner/library.db")
trainers=tuple(Trainer.model_validate(t) for t in json.load(open("trainers.json")))
class BrowserRepository(Repository):
    def get_analysis(self, key):
        if key.startswith("practice-"):
            _, scenario, choice = key.split("-")
            with open(f"demo{int(scenario)}.json") as f:
                kind, request, result = json.load(f)[1][int(choice)]
            return dict(kind=kind,request=request,result=result,id=key)
        return super().get_analysis(key)
app=create_app(BrowserRepository(engine), trainers+tuple(s.trainer(i) for i,s in enumerate(SCENARIOS)))
client=httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url="http://planner")
async def request(method,path,payload):
    Base.metadata.create_all(engine)
    try:
        res=await client.request(method,path,content=payload if isinstance(payload,str) else bytes(payload.to_py()),headers={"content-type":"application/json" if isinstance(payload,str) else "application/octet-stream"})
        return json.dumps([res.status_code,res.json()])
    finally:
        engine.dispose()

