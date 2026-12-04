using System;
using System.Collections;
using System.Reflection;
namespace Il2CppInterop.Runtime.InteropTypes { public class Il2CppObjectBase { public IntPtr Pointer; } }
namespace UnityEngine {
 public class GameObject { public bool activeInHierarchy=true; }
 public class MonoBehaviour:Il2CppInterop.Runtime.InteropTypes.Il2CppObjectBase { public GameObject gameObject=new(); }
}
namespace HarmonyLib {
 public class Harmony { public Harmony(string id){} public void Patch(MethodInfo m,HarmonyMethod postfix){if(m==null)throw new Exception("Missing hook");} }
 public class HarmonyMethod { public HarmonyMethod(MethodInfo m){if(m==null)throw new Exception("Missing callback");} }
}
public class UI_MakeNPCUI:UnityEngine.MonoBehaviour {
 public static MakeNPCDisplayManager m_displayInstance;
 public static Hero461 m_curHero {get;set;}
 public void Start(){} public void ButtonSwitch3DPress(){}
}
public class MakeNPCDisplayManager:UnityEngine.MonoBehaviour {}
public class Hero461:Il2CppInterop.Runtime.InteropTypes.Il2CppObjectBase { public string Portrait; public Info461 Info; }
public class Info461:Il2CppInterop.Runtime.InteropTypes.Il2CppObjectBase {}
namespace Laevat.Preview {
 public static class PreviewDriver { public static bool EditorOpen; }
 public static class ModSwitch423 { public static bool Enabled=true; }
 public class ModelTarget { public object Hero,ViewerInfo; }
 public static class WorldModels {
  public static Hashtable Viewers=new();public static int Tracks,Queues;
  public static void TrackViewer(MakeNPCDisplayManager m,object info,object hero){Tracks++;Viewers[m.Pointer.ToInt64()]=new ModelTarget{Hero=hero,ViewerInfo=info};}
  public static void ViewerRefreshed(MakeNPCDisplayManager m){Queues++;}
  public static void ViewerClosed(MakeNPCDisplayManager m){Viewers.Remove(m.Pointer.ToInt64());}
 }
 class TestCreation461 {
  static Type T=typeof(CreationPreview461);
  static void Set(string n,object v)=>T.GetField(n,BindingFlags.Static|BindingFlags.NonPublic).SetValue(null,v);
  static void Tick(){Set("next",0L);CreationPreview461.Tick();if(CreationPreview461.Errors!=0)throw new Exception(CreationPreview461.Status);}
  static void Expect(int n,string why){if(WorldModels.Tracks!=n||WorldModels.Queues!=n)throw new Exception(why+" "+WorldModels.Tracks);Console.WriteLine("PASS "+why);}
  static void Main(){
   CreationPreview461.Tick();Expect(0,"startup without creation UI");
   var screen=new UI_MakeNPCUI();Set("screen",screen);
   var manager=new MakeNPCDisplayManager{Pointer=new IntPtr(10)};UI_MakeNPCUI.m_displayInstance=manager;
   var hero=new Hero461{Pointer=new IntPtr(20),Portrait="laevatain",Info=new Info461{Pointer=new IntPtr(30)}};UI_MakeNPCUI.m_curHero=hero;
   Tick();Expect(1,"missing native Refresh registration recovered");
   for(int i=0;i<10000;i++)CreationPreview461.Tick();Expect(1,"per-frame fast path never rebuilds");
   for(int i=0;i<20;i++)Tick();Expect(1,"unchanged preview and 2D/3D toggles retain session");
   hero.Portrait="carlotta";Tick();Expect(2,"CG change on the same hero rebinds");
   PreviewDriver.EditorOpen=true;Tick();Expect(2,"editor owns its own preview");
   PreviewDriver.EditorOpen=false;Tick();Expect(3,"editor return rebinds exactly once");
   hero.Info=new Info461{Pointer=new IntPtr(31)};Tick();Expect(4,"replacement model info rebinds");
   WorldModels.Viewers.Clear();Tick();Expect(5,"lost viewer registry recovers");
   var other=new Hero461{Pointer=new IntPtr(21),Portrait="native",Info=hero.Info};UI_MakeNPCUI.m_curHero=other;
   Tick();Expect(6,"hero switch replaces stale association");
   ModSwitch423.Enabled=false;WorldModels.Viewers.Clear();Tick();Expect(6,"disabled mod does not apply a model");
   ModSwitch423.Enabled=true;screen.gameObject.activeInHierarchy=false;Tick();Expect(6,"closed creation screen does no work");
   screen.gameObject.activeInHierarchy=true;Tick();Expect(7,"reopening restores registration");
   UI_MakeNPCUI.m_curHero=null;Tick();Expect(7,"missing hero is harmless");
   UI_MakeNPCUI.m_curHero=other;other.Info=null;Tick();Expect(7,"missing native model info is harmless");
  }
 }
}
