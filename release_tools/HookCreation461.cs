using System;
using System.Linq;
using Mono.Cecil;
using Mono.Cecil.Cil;
class HookCreation461 {
 static void Main(string[] args) {
  using var m=ModuleDefinition.ReadModule(args[0]);
  var helper=m.Types.Single(t=>t.Name=="CreationPreview461");
  var world=m.Types.Single(t=>t.Name=="WorldModels");
  var target=m.Types.Single(t=>t.Name=="ModelTarget");
  var hero=target.Fields.Single(f=>f.Name=="Hero").FieldType;
  var candidate=world.Methods.Single(x=>x.Name=="Candidate");
  var cg=candidate.Body.Instructions.Select(i=>i.Operand).OfType<MethodReference>()
   .First(x=>x.DeclaringType.FullName==hero.FullName&&x.ReturnType.FullName=="System.String");
  var info=target.Methods.Single(x=>x.Name=="get_Info").Body.Instructions.Select(i=>i.Operand).OfType<MethodReference>()
   .Single(x=>x.DeclaringType.FullName==hero.FullName);
  foreach(var pair in new[]{("ReadPortrait",cg),("ReadInfo",info)}) {
   var method=helper.Methods.Single(x=>x.Name==pair.Item1);
   method.Body=new MethodBody(method);var il=method.Body.GetILProcessor();
   il.Append(Instruction.Create(OpCodes.Ldarg_0));il.Append(Instruction.Create(OpCodes.Castclass,hero));
   il.Append(Instruction.Create(OpCodes.Callvirt,pair.Item2));il.Append(Instruction.Create(OpCodes.Ret));
  }
  var update=m.Types.Single(t=>t.Name=="PreviewDriver").Methods.Single(x=>x.Name=="Update"&&x.Parameters.Count==0);
  var tick=helper.Methods.Single(x=>x.Name=="Tick");
  if(update.Body.Instructions.Any(i=>i.Operand is MethodReference r&&r.FullName==tick.FullName))throw new Exception("Already patched");
  update.Body.GetILProcessor().InsertBefore(update.Body.Instructions[0],Instruction.Create(OpCodes.Call,tick));
  m.Write(args[1]);Console.WriteLine("Creation viewer repair: "+cg.FullName+" / "+info.FullName);
 }
}
