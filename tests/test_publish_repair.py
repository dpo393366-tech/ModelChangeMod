"""No network: signed fixture plus fake GitHub verifies promotion and rollback."""
from pathlib import Path
import base64,hashlib,io,json,sys,tempfile,types,unittest,zipfile
from unittest.mock import patch
from cryptography.hazmat.primitives.asymmetric import rsa,padding
from cryptography.hazmat.primitives import hashes
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'release_tools'))
import publish_repair as p
def digest(data):return hashlib.sha256(data).hexdigest()
class Response(io.BytesIO):
 status=200
class Repair(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.folder=self.root/'new';self.folder.mkdir();self.previous=self.root/'old';self.previous.mkdir()
  key=rsa.generate_private_key(public_exponent=65537,key_size=3072);pub=key.public_key().public_numbers();cfg={'public_key':{'n':format(pub.n,'x'),'e':pub.e}}
  files={'runtime/Laevat.Compat166.zip':b'fixture-runtime','runtime/Laevat.Compat166.manifest.json':b'{}'}
  with zipfile.ZipFile(self.folder/'modelchange-update.zip','w') as z:
   for n,b in files.items():z.writestr(n,b)
  manifest={'schema':2,'product':'ModelChangeMod','sequence':462,'tag':'modelchange-461','zip_sha256':p.sha(self.folder/'modelchange-update.zip'),'files':{n:digest(b) for n,b in files.items()},'remove':[]}
  raw=json.dumps(manifest).encode();(self.folder/'modelchange-update.json').write_bytes(raw);(self.folder/'modelchange-update.sig').write_bytes(base64.b64encode(key.sign(raw,padding.PKCS1v15(),hashes.SHA256())))
  with zipfile.ZipFile(self.folder/'ModelChangeMod-R461-install.zip','w') as z:z.writestr('ModelChangeMod/설치자료/필수효과/update_config420.json',json.dumps(cfg))
  self.names=['modelchange-update.zip','ModelChangeMod-R461-install.zip','modelchange-update.sig','modelchange-update.json']
  audit={'sequence':462,'release_version':461,'assets':{n:{'bytes':(self.folder/n).stat().st_size,'sha256':p.sha(self.folder/n)} for n in self.names}}
  (self.folder/'build-audit.json').write_text(json.dumps(audit));(self.previous/'modelchange-update.json').write_text(json.dumps({'sequence':461,'tag':'modelchange-461'}))
  originals={n:{'id':i+1,'name':n,'digest':'sha256:old','size':1} for i,n in enumerate(self.names)}
  staged={n:{'id':i+101,'name':'repair-462-'+n,'digest':'sha256:'+audit['assets'][n]['sha256'],'size':audit['assets'][n]['bytes'],'browser_download_url':'https://github.com/example/'+n} for i,n in enumerate(self.names)}
  self.assets={a['id']:dict(a) for a in [*originals.values(),*staged.values()]};self.calls=[];self.failure=None
  state={'release_id':1,'sequence':462,'originals':originals,'staged':staged}
  (self.folder/'replacement-state.json').write_text(json.dumps(state));(self.root/'release_history.json').write_text('{"last_sequence":461}');(self.root/'release_history.pending.json').write_text('{"last_sequence":462}');(self.root/'notes.txt').write_text('repair notes')
 def tearDown(self):self.tmp.cleanup()
 def urlopen(self,request,**kw):
  path=request.full_url;method=request.get_method();body=None if request.data is None else json.loads(request.data);self.calls.append((method,path,body))
  if path.endswith('/releases/tags/modelchange-461'):result={'id':1,'draft':False,'prerelease':False,'html_url':'https://github.com/example/releases/tag/modelchange-461'}
  elif path.endswith('/assets?per_page=100'):result=list(self.assets.values())
  elif path.endswith('/commits/main'):result={'sha':'source-commit'}
  elif '/releases/assets/' in path:
   aid=int(path.rsplit('/',1)[1])
   if method=='PATCH':
    if self.failure==body['name']:self.failure=None;raise RuntimeError('injected rename failure')
    if any(a['name']==body['name'] and a['id']!=aid for a in self.assets.values()):raise RuntimeError('duplicate asset name')
    self.assets[aid]['name']=body['name'];result=self.assets[aid]
   elif method=='DELETE':del self.assets[aid];result={}
   else:raise AssertionError(method)
  elif path.endswith('/releases/1') and method=='PATCH':result={}
  else:raise AssertionError((method,path))
  return Response(json.dumps(result).encode())
 def run_publish(self):
  def run(args,**kw):return types.SimpleNamespace(stdout='password=fake-credential\n' if 'credential' in args[0] else 'source-commit\n')
  with patch.object(p.subprocess,'run',side_effect=run),patch.object(p.urllib.request,'urlopen',side_effect=self.urlopen):
   p.main('promote',self.folder,self.previous,'owner/repo',self.root/'key.pem',self.root/'notes.txt')
 def test_success_promotes_manifest_last_and_keeps_tag(self):
  self.run_publish();self.assertEqual(json.loads((self.root/'release_history.json').read_bytes())['last_sequence'],462)
  self.assertEqual(set(a['name'] for a in self.assets.values()),set(self.names));self.assertTrue((self.folder/'published.json').exists())
  promotions=[b['name'] for m,u,b in self.calls if m=='PATCH' and '/releases/assets/' in u and b['name'] in self.names]
  self.assertEqual(promotions,self.names);self.assertFalse(any('/git/refs/' in u for m,u,b in self.calls))
 def test_mid_promotion_failure_restores_all_old_names(self):
  self.failure='modelchange-update.sig'
  with self.assertRaisesRegex(RuntimeError,'injected'):self.run_publish()
  self.assertEqual(json.loads((self.root/'release_history.json').read_bytes())['last_sequence'],461)
  for i,n in enumerate(self.names):self.assertEqual(self.assets[i+1]['name'],n);self.assertEqual(self.assets[i+101]['name'],'repair-462-'+n)
  self.assertFalse(any(m=='DELETE' for m,u,b in self.calls));self.assertFalse((self.folder/'published.json').exists())
 def test_changed_remote_asset_stops_before_mutation(self):
  self.assets[1]['digest']='sha256:changed'
  with self.assertRaisesRegex(ValueError,'changed since backup'):self.run_publish()
  self.assertTrue(all(m=='GET' for m,u,b in self.calls))
if __name__=='__main__':unittest.main(verbosity=2)
