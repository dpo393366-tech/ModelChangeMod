"""Conservative name-only rebinder. Reads native/API metadata; never loads game code.
Only fixed-width identifiers in the mod's CLI string heaps are rewritten.
No vanilla file, native address, method body, field layout or asset is patched.
"""
from pathlib import Path
import sys,re,struct,json,hashlib,bisect,collections,gzip
from api_metadata import Metadata,compare
sys.path.insert(0,str(Path(__file__).resolve().parent/'vendor'))
import pefile
RX=re.compile(r'\b[A-Z]{11}\b')
def digest(p):return hashlib.sha256(Path(p).read_bytes()).hexdigest()
def schema(path):
 m=Metadata(path);out={};constants={m.row(11,i)[1]>>2:(m.row(11,i)[0],m.blob(m.row(11,i)[2]).hex()) for i in range(1,m.counts.get(11,0)+1) if m.row(11,i)[1]&3==0};pm={m.row(21,i)[0]:m.row(21,i)[1] for i in range(1,m.counts.get(21,0)+1)}
 starts=sorted(pm.values())+[m.counts.get(23,0)+1]
 for n,i in m.types.items():
  row=m.row(2,i);props=[]
  if i in pm:
   a=pm[i];b=starts[starts.index(a)+1]
   for k in range(a,b):
    p=m.row(23,k);props.append([m.string(p[1]),m.sig(m.blob(p[2]))])
  fa=row[4];fb=m.row(2,i+1)[4]if i<m.counts[2]else m.counts.get(4,0)+1
  literals=[[m.string(m.row(4,k)[1]),*constants[k]]for k in range(fa,fb)if k in constants]
  out[n]={'literals':literals,'base':m.token_name(row[3])if row[3]else '', 'properties':props,'methods':m.methods(n)}
 return out

def game_type_refs(path):
 m=Metadata(path);out=[]
 for i in range(1,m.counts.get(1,0)+1):
  row=m.row(1,i);scope=row[0]
  if scope&3==2 and m.string(m.row(35,scope>>2)[6])=='Assembly-CSharp':out.append(m.name(1,i))
 return out

def aligned_properties256(o,n):
 # Accept added fields only when every old field has exactly one ordered correspondence.
 # Earliest/latest embeddings detect ambiguity (e.g. inserted int among repeated ints).
 if o['base']!=n['base'] and RX.sub('?',o['base'])!=RX.sub('?',n['base']):return None
 op=o['properties'];np=n['properties'];shape=lambda p:RX.sub('?',p[1])
 a=list(map(shape,op));b=list(map(shape,np))
 if a==b:return np
 if len(b)<=len(a):return None
 earliest=[];at=0
 for sig in a:
  while at<len(b)and b[at]!=sig:at+=1
  if at==len(b):return None
  earliest.append(at);at+=1
 latest=[];at=len(b)-1
 for sig in reversed(a):
  while at>=0 and b[at]!=sig:at-=1
  if at<0:return None
  latest.append(at);at-=1
 latest.reverse()
 # Unused fields may be indistinguishable; they cannot supply a member binding.
 if any(np[x][1]!=np[y][1]for x,y in zip(earliest,latest)):return None
 return [np[i]for i in earliest]

def unique_property256(o,n,index):
 shape=lambda p:RX.sub('?',p[1]);a=[shape(p)for p in o['properties']];b=[shape(p)for p in n['properties']]
 if a==b:return n['properties'][index]
 lo=[];j=0
 for sig in a:
  while j<len(b)and b[j]!=sig:j+=1
  if j==len(b):raise ValueError('Required property removed')
  lo.append(j);j+=1
 hi=[];j=len(b)-1
 for sig in reversed(a):
  while j>=0 and b[j]!=sig:j-=1
  if j<0:raise ValueError('Required property removed')
  hi.append(j);j-=1
 hi.reverse()
 if lo[index]!=hi[index]:raise ValueError('Ambiguous required property: '+o['properties'][index][0])
 return n['properties'][lo[index]]

def map_types(old,new):
 M={n:n for n in old.keys()&new.keys() if not RX.fullmatch(n)}
 def shape(s):return RX.sub('?',s)
 def bind(a,b):
  if a not in old or b not in new:return
  if a in M:
   if M[a]!=b:raise ValueError('Conflicting type anchors: '+a)
  elif b in M.values():raise ValueError('Non-injective type mapping: '+a)
  else:M[a]=b
 def unify(a,b):
  if shape(a)==shape(b):
   for x,y in zip(RX.findall(a),RX.findall(b)):bind(x,y)
 # Stable enum names and values are additional type anchors, never ordinal-only matches.
 for a,t in old.items():
  if not t.get('literals'):continue
  c=[b for b,q in new.items()if t['base']==q['base'] and t['literals']==q.get('literals',[])]
  reverse=[k for k,q in old.items()if q['base']==t['base'] and q.get('literals',[])==t['literals']]
  if len(c)==1 and len(reverse)==1:bind(a,c[0])
 # Only globally unique complete layouts; ambiguous small records use named API anchors.
 oc=collections.Counter(tuple(shape(p[1])for p in t['properties'])for t in old.values()if len(t['properties'])>=3)
 nc=collections.defaultdict(list)
 for n,t in new.items():
  if len(t['properties'])>=3:nc[tuple(shape(p[1])for p in t['properties'])].append(n)
 for a,t in old.items():
  f=tuple(shape(p[1])for p in t['properties'])
  if len(f)>=3 and oc[f]==1 and len(nc.get(f,[]))==1:bind(a,nc[f][0])
 # Distinct large layouts can survive additive game updates. Never choose a best score.
 proposals={}
 for a,t in old.items():
  if a in M or len(t['properties'])<12:continue
  candidates=[b for b,q in new.items()if b not in M.values() and len(q['properties'])>len(t['properties']) and aligned_properties256(t,q)is not None]
  if len(candidates)==1:proposals[a]=candidates[0]
 counts=collections.Counter(proposals.values())
 for a,b in proposals.items():
  if counts[b]==1:bind(a,b)
 for _ in range(20):
  before=len(M)
  for a,b in list(M.items()):
   o,n=old[a],new[b];unify(o['base'],n['base'])
   for p in o['properties']:
    q=[v for v in n['properties']if v[0]==p[0]and not RX.fullmatch(p[0])]
    if len(q)==1:unify(p[1],q[0][1])
   aligned=aligned_properties256(o,n)
   if aligned is not None:
    for p,q in zip(o['properties'],aligned):unify(p[1],q[1])
   for name,sig in o['methods']:
    if RX.fullmatch(name)or name.startswith(('get_','set_','.')):continue
    c=[s for k,s in n['methods']if k==name and shape(s)==shape(sig)]
    if len(c)==1:unify(sig,c[0])
  if before==len(M):break
 return M

class Native:
 def __init__(self,interop,assembly,metadata):
  self.m=Metadata(interop);self.proxy=pefile.PE(str(interop),fast_load=True)
  self.data=Path(assembly).read_bytes();self.pe=pefile.PE(data=self.data,fast_load=True);self.base=self.pe.OPTIONAL_HEADER.ImageBase
  from metadata_strings import string_tables
  self.meta=Path(metadata).read_bytes();tables=string_tables(self.meta)
  self.lo,self.ls,self.do,self.ds=[tables[k] for k in ('lo','ls','do','ds')]
  so,ss=tables['so'],tables['ss'];self.names=set(self.meta[so:so+ss].split(b'\0'))
  B=self.data;mods=[];start=0
  while True:
   at=B.find(b'Assembly-CSharp.dll\0',start)
   if at<0:break
   start=at+1;ptr=struct.pack('<Q',self.base+self.pe.get_rva_from_offset(at));pos=0
   while True:
    x=B.find(ptr,pos)
    if x<0:break
    pos=x+1
    try:
     count,array=struct.unpack_from('<QQ',B,x+8)
     if 1000<count<1000000 and self.base<array<self.base+self.pe.OPTIONAL_HEADER.SizeOfImage:mods.append((count,array))
    except (ValueError,struct.error):pass
  if len(mods)!=1:raise ValueError('Ambiguous native code registration')
  count,arr=mods[0];offset=self.off(arr);pointers=struct.unpack_from('<'+'Q'*count,B,offset)
  m=self.m;gettokens=set()
  for i in range(1,m.counts.get(10,0)+1):
   if m.string(m.row(10,i)[1])=='GetIl2CppMethodByToken':gettokens.add(0x0a000000|i)
  self.methods=[]
  for typ,idx in m.types.items():
   a=m.row(2,idx)[5];end=m.row(2,idx+1)[5]if idx<m.counts[2]else m.counts[6]+1
   tokens={};bodies={}
   for i in range(a,end):
    row=m.row(6,i);name=m.string(row[3]);body=self.body(row[0]);bodies[i]=body
    if name!='.cctor':continue
    for j in range(5,len(body)-9):
     if body[j]!=0x28 or body[j-5]!=0x20 or body[j+5]!=0x80:continue
     target=struct.unpack_from('<I',body,j+1)[0]
     if target not in gettokens:continue
     native=struct.unpack_from('<I',body,j-4)[0];field=struct.unpack_from('<I',body,j+6)[0]
     if native>>24==6 and field>>24 in(4,10):tokens[field]=native
   for i,body in bodies.items():
    found={tokens[struct.unpack_from('<I',body,j+1)[0]] for j in range(len(body)-4) if body[j]==0x7e and struct.unpack_from('<I',body,j+1)[0]in tokens}
    if len(found)!=1:continue
    token=next(iter(found));ix=(token&0xffffff)-1
    if ix>=count:raise ValueError('Interop/native token mismatch')
    row=m.row(6,i);va=pointers[ix]
    if va:self.methods.append({'type':typ,'name':m.string(row[3]),'signature':m.sig(m.blob(row[4])),'va':va})
  self.addresses=sorted(set(x['va']for x in self.methods));self.byname=collections.defaultdict(list)
  for x in self.methods:self.byname[(x['type'],x['name'])].append(x)
 def off(self,va):return self.pe.get_offset_from_rva(va-self.base)
 def body(self,rva):
  if not rva:return b''
  h=self.proxy.get_data(rva,12)
  if h[0]&3==2:return self.proxy.get_data(rva+1,h[0]>>2)
  if h[0]&3==3:
   head=(struct.unpack_from('<H',h)[0]>>12)*4;n=struct.unpack_from('<I',h,4)[0];return self.proxy.get_data(rva+head,n)
  return b''
 def code(self,row):
  va=row['va'];i=bisect.bisect_right(self.addresses,va);end=self.addresses[i]if i<len(self.addresses)else va
  if end<=va or end-va>65536:raise ValueError('Unreviewed native method bounds')
  at=self.off(va);return self.data[at:at+end-va]
 def calls(self,row):
  b=self.code(row);return {row['va']+i+5+struct.unpack_from('<i',b,i+1)[0]for i in range(len(b)-4)if b[i]==0xe8}
 def literals(self,row):
  b=self.code(row);out=set()
  for i in range(len(b)-6):
   if b[i]not in(0x48,0x4c)or b[i+1]not in(0x8b,0x8d)or b[i+2]&0xc7!=5:continue
   va=row['va']+i+7+struct.unpack_from('<i',b,i+3)[0]
   try:
    v=struct.unpack_from('<Q',self.data,self.off(va))[0]
    if v>0xffffffff or v>>29!=5:continue
    idx=(v&0x1fffffff)>>1
    if idx*8>=self.ls:continue
    length,start=struct.unpack_from('<II',self.meta,self.lo+idx*8)
    if start+length<=self.ds:out.add(self.meta[self.do+start:self.do+start+length].decode('utf8'))
   except (ValueError,struct.error,UnicodeDecodeError):pass
  return out
 def choose(self,owner,sig,predicate,label):
  c=[r for r in self.methods if r['type']==owner and r['signature']==sig and predicate(r)]
  if len(c)!=1:raise ValueError('Ambiguous semantic anchor '+label+': '+str([(x['type'],x['name'])for x in c]))
  return c[0]
 def named_calls(self,typ,name):
  c=self.byname[(typ,name)]
  if len(c)!=1:raise ValueError('Missing named native caller '+typ+'.'+name)
  return self.calls(c[0])

def terminal_model_jump461(native,row):
 # Accept only a terminal x64 stack-restoring epilogue, not E9 bytes inside
 # immediates or an arbitrary branch in a method. INT3 alignment is at most 15.
 b=native.code(row);targets=set()
 epilogue=re.compile(rb'\x48\x83\xc4[\x08-\x7f](?:(?:\x41)?[\x58-\x5f])+\xe9....$',re.S)
 for padding in range(16):
  if padding and b[-padding:]!=b'\xcc'*padding:continue
  end=len(b)-padding
  if end<10:continue
  body=b[:end]
  if epilogue.search(body[-32:]):
   target=row['va']+end+struct.unpack_from('<i',body,end-4)[0]
   if not row['va']<=target<row['va']+len(b):targets.add(target)
 return targets

def resolve_model_loader461(native,owner,signature,hero_calls,equipment_va):
 # The live LoadHero caller and complete owner/signature remain mandatory.
 # Support both the original three direct loads and the updated combined
 # male/female load followed by a terminal transfer to the weapon loader.
 paths=('/EquipmentModelMale/','/EquipmentModelFemale/','/WeaponModel/')
 leaves=[r for r in native.methods if r['type']==owner and r['signature']=='32:0:void(string)']
 literal_sets={r['va']:native.literals(r) for r in leaves}
 matches=[]
 for root in native.methods:
  if root['type']!=owner or root['signature']!=signature or root['va'] not in hero_calls or root['va']==equipment_va:continue
  calls=native.calls(root)
  direct=[[r for r in leaves if r['va'] in calls and path in literal_sets[r['va']]]for path in paths]
  if all(len(rows)==1 for rows in direct) and len({rows[0]['va']for rows in direct})==3:
   matches.append((root,{'mode':'three-direct-loaders','loaders':[rows[0]for rows in direct]}));continue
  combined=[r for r in leaves if r['va'] in calls and set(paths[:2])<=literal_sets[r['va']]]
  if len(combined)!=1:continue
  # Reject competing male/female paths even if a combined candidate exists.
  if any(len(rows)!=1 or rows[0]['va']!=combined[0]['va'] for rows in direct[:2]):continue
  jumps=terminal_model_jump461(native,combined[0])
  weapons=[r for r in leaves if r['va'] in jumps and paths[2] in literal_sets[r['va']]]
  if len(weapons)==1 and not direct[2]:
   matches.append((root,{'mode':'combined-genders-terminal-weapon','loaders':[combined[0],weapons[0]]}))
 if len(matches)!=1:raise ValueError('Ambiguous live model loader call graph: '+str([(r['type'],r['name'])for r,_ in matches]))
 return matches[0]

def rebind(baseline,interop,assembly,metadata,dll,output):
 print('Checking API structure...',flush=True)
 old=dict(baseline['schema']);new=schema(interop);M=map_types(old,new);R={};proof=[]
 # Later runtime additions can refer to the same type under a newer name.
 # These aliases are release-time verified against the archived interop's
 # complete layout; they still undergo every current layout/API check below.
 for alias,canonical in baseline.get('type_aliases461',{}).items():
  if alias in old or canonical not in old or canonical not in M:raise ValueError('Invalid supplemental type alias: '+alias)
  old[alias]=old[canonical];M[alias]=M[canonical]
 def norm(s):return RX.sub(lambda x:M.get(x[0],x[0]),s)
 def bind(a,b,why):
  if a==b:return
  if len(a)!=11 or len(b)!=11 or not RX.fullmatch(a)or not RX.fullmatch(b):raise ValueError('Only fixed-width obfuscation renames supported')
  if a in R and R[a]!=b:raise ValueError('Name heap alias conflict: '+a)
  R[a]=b;proof.append({'from':a,'to':b,'proof':why})
 requirements=list(baseline['requirements'])
 known={(r['type'],r['member'],r['signature'])for r in requirements}
 for r in Metadata(dll).refs():
  if r['assembly']=='Assembly-CSharp' and (r['type'],r['member'],r['signature'])not in known:
   requirements.append(r);known.add((r['type'],r['member'],r['signature']))
 type_refs=game_type_refs(dll)
 needed={n for n in type_refs if n in old and RX.fullmatch(n)}
 for r in requirements:
  needed.update(x for x in RX.findall(r['type']+' '+r['signature'])if x in old)
 for a in sorted(needed):
  if a not in M:raise ValueError('Unresolved type: '+a)
  b=M[a]
  if old[a].get('literals',[])!=new[b].get('literals',[]):raise ValueError('Enum/literal constants changed: '+a)
  if norm(old[a]['base'])!=new[b]['base']:raise ValueError('Base changed: '+a)
  if aligned_properties256(old[a],new[b]) is None or [norm(p[1])for p in old[a]['properties']]!=[p[1]for p in aligned_properties256(old[a],new[b])]:raise ValueError('Field/property layout changed: '+a)
  bind(a,b,'complete property layout + type graph')
 print('Checking native caller and loader anchors...',flush=True)
 native=Native(interop,assembly,metadata)
 for a in needed:
  if M[a].encode()not in native.names:raise ValueError('Stale interop: native metadata lacks '+M[a])
 semantic={}
 roles=dict(baseline['roles'])
 for req in requirements:
  if req['type']=='EKEHGIJJNAB' and req['member']=='EBIOIHDGOHM':roles['editor_parts416']=req
 def target(role,predicate):
  req=roles[role];return native.choose(M.get(req['type'],req['type']),norm(req['signature']),predicate,role)
 for role,anchors in [('model_copy',[('UI_MakeNPCUI','Update'),('UI_MakeNPCUI','ButtonMakeModelPress')]),('save_portrait',[('UI_SaveUI','ShowSaveInfo'),('UI_LoadUI','ShowSaveInfo')]),('realm',[('UI_MakeNPCUI','ButtonBattleSoulPress'),('UI_MakeNPCUI','ButtonWarSoulPress')])]:
  callsets=[native.named_calls(*a)for a in anchors];semantic[role]=target(role,lambda r:all(r['va']in c for c in callsets))
 semantic['catalog_load']=target('catalog_load',lambda r:'初始化武将相关Json出错<'in native.literals(r))
 cats=native.calls(semantic['catalog_load']);equip={'/Equipment.json','/EquipmentEC.json'}
 semantic['equipment_load']=target('equipment_load',lambda r:r['va']in cats and equip<=native.literals(r))
 semantic['equipment_add']=target('equipment_add',lambda r:r['va']!=semantic['equipment_load']['va']and equip<=native.literals(r))
 owner=M.get(roles['model_load']['type'],roles['model_load']['type'])
 # Updated game contains a second lookalike model loader. Identify the live LoadHero path.
 hero_loaders=[r for r in native.methods if r['name']=='MoveNext' and any(p[0]=='strEndID'for p in new[r['type']]['properties']) and '加载MOD出错LoadHero()'in native.literals(r)]
 if len(hero_loaders)!=1:raise ValueError('Ambiguous live LoadHero coroutine')
 hero_calls=native.calls(hero_loaders[0])
 semantic['model_load'],model_path=resolve_model_loader461(native,owner,norm(roles['model_load']['signature']),hero_calls,semantic['equipment_load']['va'])
 if 'editor_parts416' in roles:
  calls416=native.named_calls('UI_HeroInfoUI','ButtonChangeModelPress')
  semantic['editor_parts416']=target('editor_parts416',lambda r:r['va'] in calls416)
 for role,row in semantic.items():bind(roles[role]['member'],row['name'],'native semantic anchors: '+role)
 rolekeys={(r['type'],r['member'])for r in roles.values()}
 for r in requirements:
  a=r['type'];b=M.get(a,a);member=r['member'];sig=norm(r['signature'])
  if b not in new:raise ValueError('Required type missing: '+b)
  if member.startswith(('get_','set_')) and RX.fullmatch(member[4:]):
   op=old[a]['properties'];np=aligned_properties256(old[a],new[b])
   if np is None:raise ValueError('Unreviewed property layout: '+a)
   if [norm(p[1])for p in op]!=[p[1]for p in np]:raise ValueError('Property layout drift: '+a)
   i=next(i for i,p in enumerate(op)if p[0]==member[4:]);bind(member[4:],unique_property256(old[a],new[b],i)[0],'unique required property in ordered additive layout: '+a)
  elif RX.fullmatch(member) and(a,member)not in rolekeys:
   c=[n for n,s in new[b]['methods']if s==sig and RX.fullmatch(n)]
   if len(c)!=1:raise ValueError('Ambiguous method signature: '+a+'.'+member)
   bind(member,c[0],'unique complete method signature')
 def replace(s):return RX.sub(lambda x:R.get(x[0],x[0]),s)
 def replace_member(s):return s[:4]+replace(s[4:])if s.startswith(('get_','set_'))else replace(s)
 mapped=[{'assembly':r['assembly'],'type':replace(r['type']),'member':replace_member(r['member']),'signature':replace(r['signature'])}for r in requirements]
 bad=compare(Metadata(interop),mapped)
 if bad:raise ValueError('Mapped API contract failed: '+str(bad[:3]))
 original=Path(dll).read_bytes();data=bytearray(original);md=Metadata(dll);pe=pefile.PE(data=original,fast_load=True)
 cli=pe.get_data(pe.OPTIONAL_HEADER.DATA_DIRECTORY[14].VirtualAddress,24);mdrva=struct.unpack_from('<I',cli,8)[0];mdstart=pe.get_offset_from_rva(mdrva)
 # Replace each heap in one pass so name cycles cannot cascade.
 for heap,encoding in [('#Strings','utf8'),('#US','utf-16le')]:
  start,size=md.streams[heap];start+=mdstart;chunk=bytes(data[start:start+size]);patterns={k.encode(encoding):v.encode(encoding)for k,v in R.items()}
  if patterns:chunk=re.compile(b'|'.join(re.escape(k)for k in patterns)).sub(lambda m:patterns[m[0]],chunk)
  if len(chunk)!=size:raise AssertionError('Heap size changed')
  data[start:start+size]=chunk
 Path(output).write_bytes(data)
 compiled=[r for r in Metadata(output).refs()if r['assembly']=='Assembly-CSharp']
 missing_types=[replace(n)for n in type_refs if replace(n)not in new]
 bad=compare(Metadata(interop),compiled)+[{'type':n,'reason':'type_reference_missing'}for n in missing_types]
 if bad:Path(output).unlink();raise ValueError('Patched DLL reference validation failed: '+str(bad[:3]))
 return {'schema':1,'source_dll_sha256':hashlib.sha256(original).hexdigest(),'output_dll_sha256':digest(output),'interop_sha256':digest(interop),'native':{'GameAssembly.dll':digest(assembly),'ThreeKingdom_Data/il2cpp_data/Metadata/global-metadata.dat':digest(metadata)},'mapping':R,'proof':proof,'requirements':mapped,'semantic':semantic,'model_loader_path461':model_path,'compiled_references':len(compiled),'game_type_references':len(type_refs),'limitations':'Conservative name-only structural/native-call matching; native semantic changes and game rendering still require review.'}
