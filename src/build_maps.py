import argparse,json,pathlib,subprocess,urllib.request,zipfile,sys,shutil,re
import r2
ROOT=pathlib.Path.cwd();OUT=ROOT/"build";OUT.mkdir(exist_ok=True)
NATIONAL_KEY="v1/national/vietnam.pmtiles"
BOUNDARIES_KEY="source/vnm_admin_boundaries.geojson.zip"
def run(cmd):print("+"," ".join(map(str,cmd)),flush=True);subprocess.run(list(map(str,cmd)),check=True)
def fetch(url,path):print("Downloading",url);urllib.request.urlretrieve(url,path)
def load_features(source):
 p=pathlib.Path(source)
 if str(source).startswith(("http://","https://")):
  p=OUT/("boundaries.zip" if str(source).lower().endswith(".zip") else "boundaries.geojson");fetch(source,p)
 if p.suffix.lower()==".zip":
  d=OUT/"boundary-data";shutil.rmtree(d,ignore_errors=True);d.mkdir()
  with zipfile.ZipFile(p) as z:z.extractall(d)
  # Prefer the OCHA COD-AB province layer; the ZIP also contains points,
  # ADM0, ADM2 and line layers that must not be used for province extraction.
  candidates=list(d.rglob("vnm_admin1.geojson"))
  if not candidates:
   raise RuntimeError("ZIP không có lớp vnm_admin1.geojson")
  p=candidates[0]
 data=json.loads(p.read_text(encoding="utf-8"))
 if data.get("type")!="FeatureCollection":raise RuntimeError("Cần GeoJSON FeatureCollection")
 return data.get("features",[])
def norm(s):return "".join(c.lower() for c in s if c.isalnum())
def fname(f):
 p=f.get("properties") or {}
 for k in ("adm1_name","name","NAME_1","shapeName","admin1Name","ten_tinh","TenTinh","province"):
  if p.get(k):return str(p[k]).strip()
 return ""
def walk(c,b):
 if isinstance(c,list) and len(c)>=2 and all(isinstance(v,(int,float)) for v in c[:2]):
  b[0]=min(b[0],c[0]);b[1]=min(b[1],c[1]);b[2]=max(b[2],c[0]);b[3]=max(b[3],c[1])
 elif isinstance(c,list):
  for v in c:walk(v,b)
def matched(boundaries):
 """Ghép đúng 34 polygon ADM1 với config/provinces.json."""
 fs=load_features(boundaries)
 # OCHA COD-AB archive also contains two level-0 island features.
 # Keep only the 34 level-1 province/city features.
 fs=[f for f in fs if str((f.get("properties") or {}).get("level",""))=="1"
     or str((f.get("properties") or {}).get("adm1_pcode","")).startswith("VNM.")]
 if len(fs)!=34:raise RuntimeError(f"Cần đúng 34 feature cấp tỉnh (level 1), nhận {len(fs)}")
 by={norm(fname(f)):f for f in fs if fname(f)}
 # OCHA uses 'TP. Hồ Chí Minh'; repository config uses the full official name.
 by[norm("Thành phố Hồ Chí Minh")]=by.get(norm("TP. Hồ Chí Minh"),by.get(norm("Hồ Chí Minh")))
 cfg=json.loads((ROOT/"config/provinces.json").read_text(encoding="utf-8"))
 out=[]
 for it in cfg:
  f=by.get(norm(it["name"]))
  if not f:raise RuntimeError("Không khớp tên tỉnh/thành: "+it["name"])
  out.append((it,f))
 return out
def header_bounds(path):
 """Bounds mà gói vừa cắt khai báo, đọc từ pmtiles show."""
 text=subprocess.run(["pmtiles","show",str(path)],capture_output=True,text=True).stdout
 m=re.search(r"bounds:\s*\(long:\s*(-?\d+(?:\.\d+)?),\s*lat:\s*(-?\d+(?:\.\d+)?)\)"
             r"\s*\(long:\s*(-?\d+(?:\.\d+)?),\s*lat:\s*(-?\d+(?:\.\d+)?)\)",text)
 if not m:raise RuntimeError("Không đọc được bounds của "+path.name)
 return [float(m.group(i)) for i in (1,2,3,4)]
def cut_regions(national,pairs,min_bytes=100000):
 """Cắt gói tỉnh theo polygon ADM1 bằng pmtiles extract --region.

 Tile ở đường biên vẫn có thể chứa dữ liệu của tỉnh lân cận: PMTiles chọn tile
 theo polygon nhưng không cắt hình học bên trong từng tile.
 """
 built=[]
 regions=OUT/"regions";regions.mkdir(exist_ok=True)
 for it,f in pairs:
  slug=it["slug"]
  region=regions/(slug+".geojson")
  region.write_text(json.dumps({"type":"FeatureCollection","features":[
   {"type":"Feature","properties":{"slug":slug,"pcode":(f.get("properties") or {}).get("adm1_pcode")},
    "geometry":f.get("geometry")}]},ensure_ascii=False),encoding="utf-8")
  dest=OUT/"provinces"/slug/(slug+".pmtiles");dest.parent.mkdir(parents=True,exist_ok=True)
  run(["pmtiles","extract",str(national),str(dest),f"--region={region}"])
  if not dest.exists() or not dest.stat().st_size:raise RuntimeError("Không cắt được gói "+slug)
  size=dest.stat().st_size
  # Gói rỗng hoặc gần rỗng là dấu hiệu cắt sai: dừng trước khi tải lên.
  if size<min_bytes:raise RuntimeError(f"Gói {slug} quá nhỏ ({size} B)")
  b=[float("inf"),float("inf"),float("-inf"),float("-inf")];walk((f.get("geometry") or {}).get("coordinates"),b)
  # Bounds của gói phải trùng khung polygon của chính tỉnh đó, nếu không là
  # đã cắt nhầm tỉnh (sai tên, sai lớp dữ liệu).
  got=header_bounds(dest)
  if any(abs(got[i]-b[i])>0.75 for i in range(4)):
   raise RuntimeError(f"Gói {slug} có bounds {got} lệch polygon {[round(x,4) for x in b]}")
  built.append({"slug":slug,"name":it["name"],"bytes":size,"bbox":b,"clip":"region"})
  print(f"CUT {slug} bytes={size}")
 return built
def build_national():
 pbf=OUT/"vietnam-latest.osm.pbf";jar=OUT/"planetiler.jar"
 if not pbf.exists():fetch("https://download.geofabrik.de/asia/vietnam-latest.osm.pbf",pbf)
 if not jar.exists():fetch("https://github.com/onthegomap/planetiler/releases/latest/download/planetiler.jar",jar)
 national=OUT/"vietnam.pmtiles";run(["java","-Xmx10g","-jar",jar,f"--osm-path={pbf}",f"--output={national}"])
 if not national.exists() or not national.stat().st_size:raise RuntimeError("Không tạo được PMTiles toàn quốc")
 return national
def main():
 a=argparse.ArgumentParser();a.add_argument("--scope",choices=["national","all","provinces"],default="national");a.add_argument("--boundaries");x=a.parse_args()
 if x.scope=="provinces":
  # Cắt lại 34 gói tỉnh từ bản đồ toàn quốc đã có trên R2: không dựng lại toàn quốc.
  endpoint,bucket=r2.configuration()
  national=OUT/"vietnam.pmtiles"
  if not national.exists() or not national.stat().st_size:
   r2.download(endpoint,bucket,NATIONAL_KEY,str(national))
  if not x.boundaries:
   x.boundaries=str(OUT/"boundaries.zip");r2.download(endpoint,bucket,BOUNDARIES_KEY,x.boundaries)
  built=cut_regions(national,matched(x.boundaries))
  report={"schema_version":2,"source":"Geofabrik / OpenStreetMap","clip":"region",
          "national":{"file":str(national),"bytes":national.stat().st_size},"provinces":built}
  (OUT/"build-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2),encoding="utf-8")
  print(json.dumps(report,ensure_ascii=False,indent=2));return
 national=build_national()
 built=[]
 if x.scope=="all":
  if not x.boundaries:raise RuntimeError("Thiếu URL ranh giới ADM1")
  built=cut_regions(national,matched(x.boundaries))
 report={"schema_version":2,"source":"Geofabrik / OpenStreetMap","clip":"region" if built else None,
         "national":{"file":str(national),"bytes":national.stat().st_size},"provinces":built}
 (OUT/"build-report.json").write_text(json.dumps(report,ensure_ascii=False,indent=2));print(json.dumps(report,ensure_ascii=False,indent=2))
if __name__=="__main__":
 try:main()
 except Exception as e:print("BUILD FAILED:",e,file=sys.stderr);sys.exit(1)
