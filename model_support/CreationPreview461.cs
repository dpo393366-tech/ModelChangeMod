using System;
using System.Collections;
using System.Reflection;
using HarmonyLib;
using Il2CppInterop.Runtime.InteropTypes;
using UnityEngine;

namespace Laevat.Preview {
 // Creation previews can bypass MakeNPCDisplayManager.Refresh's native detour.
 // Register the existing viewer; retain the normal sliced build and cleanup paths.
 public static class CreationPreview461 {
  const BindingFlags All=BindingFlags.Public|BindingFlags.NonPublic|BindingFlags.Static|BindingFlags.Instance;
  static bool initialized, failed, editorWasOpen;
  static long next, lastHero, lastInfo, lastManager;
  static string lastPortrait;
  static UI_MakeNPCUI screen;
  static PropertyInfo currentHero;
  static FieldInfo editorOpen, enabled, viewersField, targetHero, targetInfo;
  static MethodInfo track, refreshed, closed;
  public static int Registrations, Errors;
  public static string Status="pending";

  // Replaced with exact canonical game accessors by the build tool. The existing
  // compatibility worker then maps these references for each supported game build.
  static string ReadPortrait(object hero) { throw new NotImplementedException(); }
  static object ReadInfo(object hero) { throw new NotImplementedException(); }
  static long Pointer(object value) { return value is Il2CppObjectBase b ? b.Pointer.ToInt64() : 0; }
  static void Enter(UI_MakeNPCUI __instance) { screen=__instance; next=0; }
  static void Init() {
   initialized=true;
   var a=typeof(CreationPreview461).Assembly;
   var world=a.GetType("Laevat.Preview.WorldModels",true);
   var target=a.GetType("Laevat.Preview.ModelTarget",true);
   currentHero=typeof(UI_MakeNPCUI).GetProperty("m_curHero",All);
   editorOpen=a.GetType("Laevat.Preview.PreviewDriver",true).GetField("EditorOpen",All);
   enabled=a.GetType("Laevat.Preview.ModSwitch423",true).GetField("Enabled",All);
   viewersField=world.GetField("Viewers",All);
   targetHero=target.GetField("Hero",All); targetInfo=target.GetField("ViewerInfo",All);
   track=world.GetMethod("TrackViewer",All); refreshed=world.GetMethod("ViewerRefreshed",All); closed=world.GetMethod("ViewerClosed",All);
   if(currentHero==null||editorOpen==null||enabled==null||viewersField==null||targetHero==null||targetInfo==null||track==null||refreshed==null||closed==null)
    throw new MissingMemberException("Creation preview registration API");
   var h=new Harmony("laevat.preview.creation461");
   var post=new HarmonyMethod(typeof(CreationPreview461).GetMethod("Enter",All));
   h.Patch(typeof(UI_MakeNPCUI).GetMethod("Start"),postfix:post);
   h.Patch(typeof(UI_MakeNPCUI).GetMethod("ButtonSwitch3DPress"),postfix:post);
   Status="ready";
  }
  public static void Tick() {
   if(failed||Environment.TickCount64<next)return;
   next=Environment.TickCount64+250;
   try {
    if(!initialized)Init();
    if(!(bool)enabled.GetValue(null))return;
    if((bool)editorOpen.GetValue(null)){editorWasOpen=true;return;}
    if(screen==null||!screen.gameObject.activeInHierarchy)return;
    var manager=UI_MakeNPCUI.m_displayInstance;
    if(manager==null||!manager.gameObject.activeInHierarchy)return;
    var hero=currentHero.GetValue(null); if(hero==null)return;
    var info=ReadInfo(hero); if(info==null)return;
    var portrait=ReadPortrait(hero);
    long mp=Pointer(manager), hp=Pointer(hero), ip=Pointer(info);
    var viewers=(IDictionary)viewersField.GetValue(null);
    var existing=viewers[mp];
    bool same=existing!=null&&Pointer(targetHero.GetValue(existing))==hp&&Pointer(targetInfo.GetValue(existing))==ip;
    bool changed=lastManager!=mp||lastHero!=hp||lastInfo!=ip||lastPortrait!=portrait||editorWasOpen;
    if(!same||changed) {
     track.Invoke(null,new object[]{manager,info,hero});
     refreshed.Invoke(null,new object[]{manager});
     Registrations++;
     lastManager=mp;lastHero=hp;lastInfo=ip;lastPortrait=portrait;editorWasOpen=false;
    }
   } catch(Exception e) {
    // One isolated failure must not break the existing editor or create a log loop.
    Errors++;failed=true;Status="failed: "+e;
    Console.WriteLine("[ModelChangeMod R461 creation preview] "+Status);
   }
  }
 }
}
