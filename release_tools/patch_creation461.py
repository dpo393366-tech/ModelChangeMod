"""Repair a verified R461 package, preserving its compatibility worker and assets.

Requires .NET 6 reference assemblies, Roslyn csc.dll, current game interop,
the existing Insert458 type-merger, and Support459 resource embedding tool.
The resulting canonical runtime still goes through the normal compatibility worker.
"""
from pathlib import Path
import argparse,hashlib,io,json,subprocess,sys,zipfile

ROOT=Path(__file__).resolve().parents[1]
def patch(package,work,game,csc,refs,insert_tool,embed_tool):
 package=Path(package).resolve();work=Path(work).resolve();game=Path(game).resolve()
 work.mkdir(parents=True,exist_ok=True)
 sys.path.insert(0,str(package/'scripts'))
 from extract_resources import extract
 sha=lambda p:hashlib.sha256(Path(p).read_bytes()).hexdigest()
 common=list(Path(refs).glob('*.dll'))
 if not common:raise ValueError('Missing .NET reference assemblies')
 def compile(output,source,extra,exe=False):
  subprocess.run(['dotnet',str(csc),'-nologo','-optimize+','-target:'+('exe' if exe else 'library'),'-out:'+str(output),*['-r:'+str(p) for p in [*common,*extra]],str(source)],check=True)
  if exe:output.with_suffix('.runtimeconfig.json').write_text(json.dumps({'runtimeOptions':{'tfm':'net6.0','framework':{'name':'Microsoft.NETCore.App','version':'6.0.0'}}}))
 helper=work/'CreationPreview461.dll';hook=work/'HookCreation461.dll'
 compile(helper,ROOT/'model_support/CreationPreview461.cs',[game/'BepInEx/core/0Harmony.dll',game/'BepInEx/core/Il2CppInterop.Runtime.dll',*[game/'BepInEx/interop'/n for n in ['Assembly-CSharp.dll','UnityEngine.CoreModule.dll','Il2Cppmscorlib.dll']]])
 cecil=game/'BepInEx/core/Mono.Cecil.dll';(work/cecil.name).write_bytes(cecil.read_bytes())
 compile(hook,ROOT/'release_tools/HookCreation461.cs',[cecil],True)
 receipts=[]
 for mode,rel in [('production','payload/BepInEx/plugins/LaevatPreview/Laevat.Preview.dll'),('diagnostic','진단도구/자료/Laevat.Preview.dll')]:
  host=package/rel;resources=extract(host.read_bytes());manifest=json.loads(resources['Laevat.Compat166.manifest.json'])
  if manifest.get('runtime_revision')!=461 or manifest.get('creation_preview_revision'):raise ValueError('Expected unrepaired R461 input')
  original=work/(mode+'-host.dll');original.write_bytes(host.read_bytes())
  runtime=work/(mode+'-canonical.dll');merged=work/(mode+'-merged.dll');patched=work/(mode+'-patched.dll')
  with zipfile.ZipFile(io.BytesIO(resources['Laevat.Compat166.zip'])) as z:runtime.write_bytes(z.read('Laevat.Preview.Runtime.dll'))
  if sha(runtime)!=manifest['runtime_sha256']:raise ValueError('Canonical runtime hash mismatch')
  subprocess.run(['dotnet',str(insert_tool),str(runtime),str(helper),str(runtime),str(merged),'CreationPreview461'],check=True)
  subprocess.run(['dotnet',str(hook),str(merged),str(patched)],check=True)
  embed=work/(mode+'-embed');embed.mkdir(exist_ok=True)
  with zipfile.ZipFile(io.BytesIO(resources['Laevat.Compat166.zip'])) as z,zipfile.ZipFile(embed/'Laevat.Compat166.zip','w',zipfile.ZIP_DEFLATED) as out:
   for name in z.namelist():out.writestr(name,patched.read_bytes() if name=='Laevat.Preview.Runtime.dll' else z.read(name))
  manifest.update(runtime_sha256=sha(patched),creation_preview_revision='461.1')
  manifest['files']['Laevat.Preview.Runtime.dll']=sha(patched)
  (embed/'Laevat.Compat166.manifest.json').write_text(json.dumps(manifest),encoding='utf-8')
  subprocess.run(['dotnet',str(embed_tool),'embed',str(original),str(embed),str(host)],check=True)
  checked=extract(host.read_bytes())
  if checked['Laevat.Compat166.zip']!=(embed/'Laevat.Compat166.zip').read_bytes():raise ValueError('Embedded engine verification failed')
  receipts.append({'mode':mode,'host_sha256':sha(host),'runtime_sha256':sha(patched)})
 pm=json.loads((package/'package_manifest.json').read_bytes())
 pm.update(creation_preview_revision='461.1',runtime_sha256=receipts[0]['runtime_sha256'],basis='R461 creation 2D/3D viewer registration repair; R460 assets retained')
 (package/'package_manifest.json').write_text(json.dumps(pm,ensure_ascii=False,indent=2),encoding='utf-8')
 (package/'진단도구/자료/versions.json').write_text(json.dumps({r['mode']+'_sha256':r['host_sha256'] for r in receipts}),encoding='utf-8')
 (work/'creation-patch-receipt.json').write_text(json.dumps(receipts,indent=2))
 return receipts

if __name__=='__main__':
 p=argparse.ArgumentParser()
 for name in ['package','work','game','csc','refs','insert-tool','embed-tool']:p.add_argument('--'+name,required=True)
 print(json.dumps(patch(**vars(p.parse_args())),indent=2))
