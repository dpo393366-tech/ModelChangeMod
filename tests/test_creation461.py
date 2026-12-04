"""Exercise the repair's actual state machine with game/Unity boundary doubles.

These checks do not replace native game rendering verification.
Pass --csc and --refs for the installed Roslyn/.NET 6 reference packs.
"""
from pathlib import Path
import argparse,json,subprocess

def test(csc,refs,work):
 root=Path(__file__).resolve().parents[1];work=Path(work).resolve();work.mkdir(parents=True,exist_ok=True)
 source=(root/'model_support/CreationPreview461.cs').read_text()
 source=source.replace('static string ReadPortrait(object hero) { throw new NotImplementedException(); }','static string ReadPortrait(object hero) { return ((Hero461)hero).Portrait; }')
 source=source.replace('static object ReadInfo(object hero) { throw new NotImplementedException(); }','static object ReadInfo(object hero) { return ((Hero461)hero).Info; }')
 (work/'CreationPreview461.test.cs').write_text(source)
 references=['-r:'+str(p) for p in Path(refs).glob('*.dll')]
 if not references:raise ValueError('Missing .NET reference assemblies')
 output=work/'TestCreation461.dll'
 subprocess.run(['dotnet',str(csc),'-nologo','-target:exe','-out:'+str(output),*references,str(work/'CreationPreview461.test.cs'),str(root/'tests/TestCreation461.cs')],check=True)
 output.with_suffix('.runtimeconfig.json').write_text(json.dumps({'runtimeOptions':{'tfm':'net6.0','framework':{'name':'Microsoft.NETCore.App','version':'6.0.0'}}}))
 subprocess.run(['dotnet',str(output)],check=True)

if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--csc',required=True);p.add_argument('--refs',required=True);p.add_argument('--work',required=True)
 test(**vars(p.parse_args()))
