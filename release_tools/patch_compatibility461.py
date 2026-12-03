"""Patch an extracted, verified R460 package; leave all runtime instructions intact."""
from pathlib import Path
import argparse,sys,zipfile,io,json,gzip,hashlib,subprocess
R=Path(__file__).resolve().parents[1]
def patch(package,work,embed_tool):
 package=Path(package).resolve();work=Path(work).resolve();work.mkdir(parents=True,exist_ok=True)
 sys.path.insert(0,str(package/'scripts'))
 from extract_resources import extract
 aliases=json.loads((R/'compatibility/type_aliases461.json').read_bytes())
 receipts=[]
 for mode,relative in [('production','payload/BepInEx/plugins/LaevatPreview/Laevat.Preview.dll'),('developer','진단도구/자료/Laevat.Preview.dll')]:
  host=package/relative;raw=host.read_bytes();resources=extract(raw);original=work/(mode+'-R460.dll');original.write_bytes(raw)
  before=json.loads(resources['Laevat.Compat166.manifest.json']);assert before['runtime_revision']==460
  dest=work/(mode+'-embed');dest.mkdir(exist_ok=True);changes=[]
  with zipfile.ZipFile(io.BytesIO(resources['Laevat.Compat166.zip'])) as old,zipfile.ZipFile(dest/'Laevat.Compat166.zip','w',zipfile.ZIP_DEFLATED) as new:
   for name in old.namelist():
    data=old.read(name);previous=data
    if name=='api_rebind166.py':data=(R/'compatibility/api_rebind166.py').read_bytes()
    elif name=='api_baseline166.json.gz':
     b=json.loads(gzip.decompress(data));b['type_aliases461']=aliases;data=gzip.compress(json.dumps(b,separators=(',',':')).encode(),mtime=0)
    if data!=previous:changes.append(name)
    new.writestr(name,data)
  assert sorted(changes)==['api_baseline166.json.gz','api_rebind166.py']
  manifest=dict(before);manifest.update(runtime_revision=461,compatibility_revision=461)
  with zipfile.ZipFile(dest/'Laevat.Compat166.zip') as z:
   manifest['files']={n:hashlib.sha256(z.read(n)).hexdigest() for n in before['files']}
   assert manifest['files']['Laevat.Preview.Runtime.dll']==before['runtime_sha256']
  (dest/'Laevat.Compat166.manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
  subprocess.run(['dotnet',str(embed_tool),'embed',str(original),str(dest),str(host)],check=True)
  checked=extract(host.read_bytes());assert checked['Laevat.Compat166.zip']==(dest/'Laevat.Compat166.zip').read_bytes()
  receipts.append({'mode':mode,'changed_engine_files':changes,'runtime_byte_identical':True,'host_sha256':hashlib.sha256(host.read_bytes()).hexdigest()})
 pm=json.loads((package/'package_manifest.json').read_bytes());pm.update(release='R461-Patched',basis='Verified GitHub R460 with compatibility-only changes for game build 27116065',compatibility_revision=461)
 (package/'package_manifest.json').write_text(json.dumps(pm,ensure_ascii=False,indent=2),encoding='utf-8')
 (package/'진단도구/자료/versions.json').write_text(json.dumps({r['mode']+'_sha256':r['host_sha256'] for r in receipts}),encoding='utf-8')
 (work/'patch-receipt.json').write_text(json.dumps(receipts,indent=2))
 print('Patched both loaders; exact R460 runtime, support, models, textures and CG retained.')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--package',required=True);p.add_argument('--work',required=True);p.add_argument('--embed-tool',required=True);a=p.parse_args();patch(a.package,a.work,a.embed_tool)
