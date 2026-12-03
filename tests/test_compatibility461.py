"""Run with COMPAT_ENGINE pointing to an extracted public compatibility engine."""
from pathlib import Path
import os,sys,struct,unittest
sys.path[:0]=[str(Path(__file__).resolve().parents[1]/'compatibility'),os.environ['COMPAT_ENGINE']]
from api_rebind166 import resolve_model_loader461,terminal_model_jump461

OWNER='ModelOwner';SIG='32:0:void(string)';ROOT='0:0:void(string)'
PATHS=('/EquipmentModelMale/','/EquipmentModelFemale/','/WeaponModel/')
def row(va,sig=SIG):return {'type':OWNER,'name':'method'+str(va),'signature':sig,'va':va}
class Native:
 def __init__(self):self.methods=[];self.edges={};self.strings={};self.codes={}
 def add(self,va,sig=SIG,paths=(),calls=()):
  r=row(va,sig);self.methods.append(r);self.edges[va]=set(calls);self.strings[va]=set(paths);self.codes[va]=b'\xc3';return r
 def calls(self,r):return self.edges[r['va']]
 def literals(self,r):return self.strings[r['va']]
 def code(self,r):return self.codes[r['va']]
def jump(source,target,padding=13):
 prefix=b'\x48\x83\xc4\x30\x41\x5e\xe9';return prefix+struct.pack('<i',target-source-len(prefix)-4)+b'\xcc'*padding
class Tests(unittest.TestCase):
 def fixture(self,combined=True):
  n=Native();n.add(100,ROOT,calls=[200] if combined else [200,300,400])
  n.add(200,paths=PATHS[:2] if combined else PATHS[:1]);n.add(300,paths=PATHS[1:2]);n.add(400,paths=PATHS[2:])
  if combined:n.codes[200]=jump(200,400)
  return n
 def resolve(self,n,heroes={100}):return resolve_model_loader461(n,OWNER,ROOT,heroes,999)
 def test_old_three_direct_loads(self):self.assertEqual(self.resolve(self.fixture(False))[1]['mode'],'three-direct-loaders')
 def test_new_combined_with_unused_lookalikes(self):
  n=self.fixture();n.add(500,paths=PATHS[:1]);self.assertEqual(self.resolve(n)[1]['mode'],'combined-genders-terminal-weapon')
 def test_live_caller_required(self):
  with self.assertRaises(ValueError):self.resolve(self.fixture(),set())
 def test_two_live_roots_rejected(self):
  n=self.fixture();n.add(600,ROOT,calls=[200])
  with self.assertRaises(ValueError):self.resolve(n,{100,600})
 def test_missing_weapon_rejected(self):
  n=self.fixture();n.strings[400]=set()
  with self.assertRaises(ValueError):self.resolve(n)
 def test_competing_gender_path_rejected(self):
  n=self.fixture();n.edges[100].add(300)
  with self.assertRaises(ValueError):self.resolve(n)
 def test_mid_method_jump_rejected(self):
  n=self.fixture();n.codes[200]=jump(200,400,0)+b'\x90\xc3'
  with self.assertRaises(ValueError):self.resolve(n)
 def test_jump_without_epilogue_rejected(self):
  n=self.fixture();n.codes[200]=b'\xe9'+struct.pack('<i',195)
  with self.assertRaises(ValueError):self.resolve(n)
 def test_padding_and_signed_displacement(self):
  for pad in range(16):
   for target in [50,400]:
    n=self.fixture();n.codes[200]=jump(200,target,pad);self.assertEqual(terminal_model_jump461(n,row(200)),{target})
 def test_wrong_signature_rejected(self):
  n=self.fixture();n.methods[0]['signature']='32:0:void(string)'
  with self.assertRaises(ValueError):self.resolve(n)
if __name__=='__main__':unittest.main()
