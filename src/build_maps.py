import argparse,json,pathlib,subprocess,urllib.request,zipfile,sys,shutil
ROOT=pathlib.Path.cwd(); OUT=ROOT/"build"; OUT.mkdir(exist_ok=True)
def run(cmd): print("+"," ".join(map(str,cmd)),flush=True); subprocess.run(list(map(str,cmd)),check=True)
def fetch(url,path): print("Downloading",url); urllib.request.urlretrieve(url,path)
def load_features(source):
 p=pathlib.Path(source)
 if str(source).startswith(("http://","https://")):
  p=OUT/("boundaries.zip" if str(source).lower().endswith(".zip") else "boundaries.geojson"); fetch(source,p)
 if p.suffix.lower()==".zip":
  d=OUT/"boundary-data"; shutil.rmtree(d,ignore_errors=True); d.mkdir()
  with zipfile.ZipFile(p) as z:z.extractall(d)
  # Prefer the OCHA COD-AB province layer; the ZIP also contains points,
  # ADM0, ADM2 and line layers that must not be used for province extraction.
  candidates=list(d.rglob("vnm_admin1.geojson"))
  if not candidates:
   raise RuntimeError("ZIP không có lớp vnm_admin1.geojson")
  p=candidates[0]
 data=json.loads(p.read_text(encoding="utf-8"))
 if data.get("type")!="FeatureCollection": raise RuntimeError("Cần GeoJSON FeatureCollection")
 return data.get("features",[])
def norm(s): return "".join(c.lower() for c in s if c.isalnum())
def fname(f):
 p=f.get("properties") or {}
 for k in ("adm1_name","name","NAME_1","shapeName","admin1Name","ten_tinh","TenTinh","province"):
  if p.get(k): return str(p[k]).strip()
 return ""
def walk(c,b):
 if isinstance(c,list) and len(c)>=2 and all(isinstance(v,(int,float)) for v in c[:2]):
  b[0]=min(b[0],c[0]);b[1]=min(b[1],c[1]);b[2]=max(b[2],c[0]);b[3]=max(b[3],c[1])
 elif isinstance(c,list):
  for v in c:walk(v,b)
def main():
 a=argparse.ArgumentParser();a.add_argument("--scope",choices=["national","all"],default="national");a.add_argument("--boundaries");x=a.parse_args()
 pbf=OUT/"vietnam-latest.osm.pbf";jar=OUT/"planetiler.jar"
 if not pbf.exists():fetch("https://download.geofabrik.de/asia/vietnam-latest.osm.pbf",pbf)
 if not jar.exists():fetch("https://github.com/onthegomap/planetiler/releases/latest/download/planetiler.jar",jar)
 national=OUT/"vietnam.pmtiles";run(["java","-Xmx10g","-jar",jar,f"--osm-path={pbf}",f"--output={national}"])
 if not national.exists() or not national.stat().st_size:raise RuntimeError("Không tạo được PMTiles toàn quốc")
 built=[]
 if x.scope=="all":
  if not x.boundaries:raise RuntimeError("Thiếu URL ranh giới ADM1")
  fs=load_features(x.boundaries)
  # OCHA COD-AB archive also contains two level-0 island features.
  # Keep only the 34 level-1 province/city features.
  fs=[f for f in fs if str((f.get("properties") or {}).get("level",""))=="1"
      or str((f.get("properties") or {}).get("adm1_pcode","")).startswith("VNM.")]
  if len(fs)!=34:raise RuntimeError(f"Cần đúng 34 feature cấp tỉnh (level 1), nhận {len(fs)}")
  by={norm(fname(f)):f for f in fs if fname(f)}
  # OCHA uses 'TP. Hồ Chí Minh'; repository config uses the full official name.
  by[norm("Thành phố Hồ Chí Minh")]=by.get(norm("TP. Hồ Chí Minh"),by.get(norm("Hồ Chí Minh")))
  cfg=json.loads((ROOT/"config/provinces.json").read_text(encoding="utf-8"))
  for it in cfg:
   f=by.get(norm(it["name"]))
   if not f:raise RuntimeError("Không khớp tên tỉnh/thành: "+it["name"])
   b=[float("inf"),float("inf"),float("-inf"),float("-inf")];walk((f.get("geometry") or {}).get("coordinates"),b)
   if b[0]>=b[2] or b[1]>=b[3]:raise RuntimeError("BBox lỗi "+it["name"])
   dest=OUT/"provinces"/it["slug"]/(it["slug"]+".pmtiles");dest.parent.mkdir(parents=True,exist_ok=True)
   run(["pmtiles","extract",str(national),str(dest),f"--bbox={b[0]},{b[1]},{b[2]},{b[3]}"])
   built.append({"slug":it["slug"],"name":it["name"],"bytes":dest.stat().st_size,"bbox":b})
 report={"schema_version":1,"source":"Geofabrik / OpenStreetMap","national":{"file":str(national),"bytes":national.stat().st_size},"provinces":built,"routing":"one nationwide package built separately"}
 (OUT/"build-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__":
 try:main()
 except Exception as e:print("BUILD FAILED:",e,file=sys.stderr);sys.exit(1)
