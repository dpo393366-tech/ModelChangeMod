"""Explicitly authorized same-version repair: stage verified assets, then promote.

Original public assets must already be backed up locally. Never moves the Git tag.
Manifest/signature are promoted last; mismatched downloads fail closed in updater.
"""
from pathlib import Path
import argparse,base64,http.client,json,os,subprocess,sys,time,urllib.parse,urllib.request,zipfile
from publish_github import sha

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'updater'))
from auto_update import signed,verify_zip

def main(mode,folder,previous,repository,key,notes):
 folder=Path(folder).resolve();previous=Path(previous).resolve();key=Path(key).resolve()
 audit=json.loads((folder/'build-audit.json').read_bytes());sequence=audit['sequence'];version=audit['release_version'];tag='modelchange-'+str(version)
 names=['modelchange-update.zip','ModelChangeMod-R'+str(version)+'-install.zip','modelchange-update.sig','modelchange-update.json']
 for n in names:
  p=folder/n;expected=audit['assets'][n]
  if p.stat().st_size!=expected['bytes'] or sha(p)!=expected['sha256']:raise ValueError('Build changed: '+n)
 with zipfile.ZipFile(folder/names[1]) as z:
  cfg=json.loads(z.read('ModelChangeMod/설치자료/필수효과/update_config420.json'))
  for n in z.namelist():
   if Path(n).suffix.lower() in {'.pem','.key','.lvp','.fbx','.dae','.pmx','.pmd','.blend','.obj','.gltf','.glb'} or 'CreationProbe' in n:raise ValueError('Private/model/diagnostic payload: '+n)
 raw=(folder/'modelchange-update.json').read_bytes()
 manifest=signed(raw,base64.b64decode((folder/'modelchange-update.sig').read_bytes()),cfg)
 verify_zip(folder/'modelchange-update.zip',manifest)
 if manifest['tag']!=tag or manifest['sequence']!=sequence:raise ValueError('Version mismatch')
 old_manifest=json.loads((previous/'modelchange-update.json').read_bytes())
 if old_manifest['sequence']>=sequence or old_manifest['tag']!=tag:raise ValueError('Repair must increase internal sequence within the same public version')
 env=dict(os.environ,GCM_INTERACTIVE='never',GIT_TERMINAL_PROMPT='0')
 result=subprocess.run(['C:/Program Files/Git/mingw64/bin/git-credential-manager-core.exe','get'],input='protocol=https\nhost=github.com\n\n',text=True,capture_output=True,env=env,check=True,timeout=30)
 token=dict(x.split('=',1) for x in result.stdout.splitlines() if '=' in x).get('password')
 if not token:raise RuntimeError('No GitHub credential')
 headers={'Authorization':'Bearer '+token,'User-Agent':'ModelChangeMod-Repair','Accept':'application/vnd.github+json','X-GitHub-Api-Version':'2022-11-28'}
 def api(path,method='GET',body=None):
  req=urllib.request.Request('https://api.github.com'+path,data=None if body is None else json.dumps(body).encode(),method=method,headers={**headers,'Content-Type':'application/json'})
  with urllib.request.urlopen(req,timeout=60) as r:return None if r.status==204 else json.load(r)
 base='/repos/'+repository;release=api(base+'/releases/tags/'+tag);rid=release['id']
 if release['draft'] or release['prerelease']:raise ValueError('Expected existing public stable release')
 def assets():return {a['name']:a for a in api(base+'/releases/'+str(rid)+'/assets?per_page=100')}
 def match(asset,n):return asset['size']==audit['assets'][n]['bytes'] and asset.get('digest')=='sha256:'+audit['assets'][n]['sha256']
 state_path=folder/'replacement-state.json'
 if mode=='stage':
  current=assets()
  if state_path.exists():state=json.loads(state_path.read_bytes())
  else:
   originals={}
   for n in names:
    a=current[n];p=previous/n
    if p.stat().st_size!=a['size'] or a.get('digest')!='sha256:'+sha(p):raise ValueError('Old public backup mismatch: '+n)
    originals[n]=a
   state={'release_id':rid,'tag':tag,'sequence':sequence,'originals':originals,'body':release['body'],'staged':{}}
   state_path.write_text(json.dumps(state,indent=2),encoding='utf-8')
  if state['release_id']!=rid or state['sequence']!=sequence:raise ValueError('Stage state mismatch')
  for n in names:
   temp='repair-'+str(sequence)+'-'+n;a=current.get(temp)
   if a:
    if not match(a,n):raise ValueError('Conflicting staged asset: '+temp)
   else:
    p=folder/n;conn=http.client.HTTPSConnection('uploads.github.com',timeout=180)
    try:
     conn.putrequest('POST',base+'/releases/'+str(rid)+'/assets?name='+urllib.parse.quote(temp))
     for k,v in {**headers,'Content-Type':'application/octet-stream','Content-Length':str(p.stat().st_size)}.items():conn.putheader(k,v)
     conn.endheaders();sent=0;last=time.monotonic()
     with p.open('rb') as f:
      for chunk in iter(lambda:f.read(1024*1024),b''):
       conn.send(chunk);sent+=len(chunk)
       if time.monotonic()-last>15:print('UPLOADING '+n+' '+str(round(100*sent/p.stat().st_size))+'%',flush=True);last=time.monotonic()
     response=conn.getresponse();payload=response.read()
     if response.status!=201:raise RuntimeError('Upload HTTP '+str(response.status))
     a=json.loads(payload)
    finally:conn.close()
    if not match(a,n):raise ValueError('Upload digest mismatch: '+n)
   state['staged'][n]=a;state_path.write_text(json.dumps(state,indent=2),encoding='utf-8')
   print('STAGED '+n,flush=True)
  print('ALL_ASSETS_STAGED_AND_VERIFIED',flush=True);return
 state=json.loads(state_path.read_bytes());current=assets()
 if state['release_id']!=rid or state['sequence']!=sequence:raise ValueError('Promotion state mismatch')
 pending=key.with_name('release_history.pending.json')
 if json.loads(pending.read_bytes())['last_sequence']!=sequence:raise ValueError('Publisher history mismatch')
 if json.loads(key.with_name('release_history.json').read_bytes())['last_sequence']!=old_manifest['sequence']:raise ValueError('Another release changed publisher history')
 for n in names:
  if current[n]['id']!=state['originals'][n]['id'] or current[n].get('digest')!=state['originals'][n].get('digest'):raise ValueError('Public asset changed since backup: '+n)
  a=current['repair-'+str(sequence)+'-'+n]
  if a['id']!=state['staged'][n]['id'] or not match(a,n):raise ValueError('Staged asset changed: '+n)
 commit=subprocess.run(['git','-C',str(ROOT),'rev-parse','HEAD'],capture_output=True,text=True,check=True).stdout.strip()
 if api(base+'/commits/main')['sha']!=commit:raise ValueError('Repair source not pushed to main')
 body=Path(notes).read_text(encoding='utf-8-sig')+'\n\n보완 소스: https://github.com/'+repository+'/commit/'+commit+'\n'
 promoted=[];renamed=[]
 try:
  for n in names:
   old=state['originals'][n];new=state['staged'][n]
   api(base+'/releases/assets/'+str(old['id']),'PATCH',{'name':'previous-'+str(old_manifest['sequence'])+'-'+n});renamed.append(n)
   api(base+'/releases/assets/'+str(new['id']),'PATCH',{'name':n});promoted.append(n)
  current=assets()
  for n in names:
   if not match(current[n],n):raise ValueError('Promoted asset mismatch: '+n)
  api(base+'/releases/'+str(rid),'PATCH',{'body':body,'make_latest':'true'})
 except Exception:
  for n in reversed(promoted):api(base+'/releases/assets/'+str(state['staged'][n]['id']),'PATCH',{'name':'repair-'+str(sequence)+'-'+n})
  for n in reversed(renamed):api(base+'/releases/assets/'+str(state['originals'][n]['id']),'PATCH',{'name':n})
  raise
 os.replace(pending,key.with_name('release_history.json'))
 receipt={'release':release['html_url'],'sequence':sequence,'public_version':version,'commit':commit,'assets':{n:{'id':current[n]['id'],'sha256':audit['assets'][n]['sha256'],'url':current[n]['browser_download_url']} for n in names},'live_rendering_verified':False}
 (folder/'published.json').write_text(json.dumps(receipt,indent=2),encoding='utf-8')
 for n in names:api(base+'/releases/assets/'+str(state['originals'][n]['id']),'DELETE')
 print('PUBLISHED '+release['html_url']+' source '+commit,flush=True)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--mode',choices=['stage','promote'],required=True)
 for n in ['folder','previous','repository','key','notes']:p.add_argument('--'+n,required=True)
 main(**vars(p.parse_args()))
