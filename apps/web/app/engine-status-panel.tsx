"use client";

import { useCallback, useEffect, useState } from "react";
import type { Locale } from "../lib/i18n/locales";

type Provider = { provider_id: string; display_name: string; tier: "primary" | "standby"; modalities: string[]; enabled: boolean; commercial_use_verified: boolean };
type Snapshot = { providers: Provider[]; registered_count: number; capacity: { primary_target: number; standby_target: number; registered: { primary: number; standby: number }; max_concurrent_generation_jobs: number }; runtime_observability?: { health_probe_supported: boolean; health_probe_note: string; registered_primary: number; registered_standby: number; unfilled_primary_slots: number; unfilled_standby_slots: number }; failover: { implemented_in_code: boolean; connected_to_generation_jobs: boolean }; notice: string };
const labels: Record<Locale, { title:string; intro:string; refresh:string; loading:string; error:string; primary:string; standby:string; active:string; inactive:string; target:string; registered:string; concurrency:string; failover:string; codeReady:string; notConnected:string; empty:string; verified:string; unverified:string }> = {
 fa:{title:"وضعیت موتورهای هوش مصنوعی",intro:"نمایش زندهٔ تعداد اتصال‌های ثبت‌شده در برنامه؛ ظرفیت هدف با اتصال واقعی اشتباه گرفته نمی‌شود.",refresh:"به‌روزرسانی",loading:"در حال دریافت وضعیت…",error:"وضعیت موتور‌ها دریافت نشد.",primary:"موتور اصلی",standby:"موتور پشتیبان",active:"فعال",inactive:"غیرفعال",target:"ظرفیت هدف",registered:"ثبت‌شده",concurrency:"حداکثر کار هم‌زمان",failover:"سامانهٔ جایگزینی",codeReady:"منطق جایگزینی در کد پیاده‌سازی شده",notConnected:"هنوز به صف تولید متصل نیست",empty:"هنوز هیچ موتور واقعی ثبت یا فعال نشده است.",verified:"مجوز تجاری بررسی شده",unverified:"مجوز تجاری تأیید نشده"},
 en:{title:"AI engine status",intro:"Live registry counts. Target capacity is never presented as a real connection.",refresh:"Refresh",loading:"Loading status…",error:"Engine status could not be loaded.",primary:"Primary engines",standby:"Standby engines",active:"Enabled",inactive:"Disabled",target:"Target capacity",registered:"Registered",concurrency:"Max concurrent jobs",failover:"Failover system",codeReady:"Failover logic implemented in code",notConnected:"Not connected to generation jobs yet",empty:"No real engines are registered or enabled yet.",verified:"Commercial use checked",unverified:"Commercial use not verified"},
 ar:{title:"حالة محركات الذكاء الاصطناعي",intro:"أعداد التسجيل الفعلية؛ لا تُعرض السعة المستهدفة كاتصال حقيقي.",refresh:"تحديث",loading:"جارٍ تحميل الحالة…",error:"تعذر تحميل حالة المحركات.",primary:"المحركات الرئيسية",standby:"المحركات الاحتياطية",active:"مفعّل",inactive:"غير مفعّل",target:"السعة المستهدفة",registered:"مسجّل",concurrency:"الحد الأقصى للمهام المتزامنة",failover:"نظام التحويل",codeReady:"منطق التحويل مطبق برمجياً",notConnected:"غير متصل بمهام التوليد بعد",empty:"لا توجد محركات حقيقية مسجلة أو مفعلة بعد.",verified:"تم التحقق من الاستخدام التجاري",unverified:"لم يتم التحقق من الاستخدام التجاري"},
 tr:{title:"Yapay zekâ motoru durumu",intro:"Canlı kayıt sayıları. Hedef kapasite gerçek bağlantı olarak gösterilmez.",refresh:"Yenile",loading:"Durum yükleniyor…",error:"Motor durumu alınamadı.",primary:"Birincil motorlar",standby:"Yedek motorlar",active:"Etkin",inactive:"Devre dışı",target:"Hedef kapasite",registered:"Kayıtlı",concurrency:"Azami eşzamanlı iş",failover:"Yedekleme sistemi",codeReady:"Yedekleme mantığı kodda uygulandı",notConnected:"Henüz üretim işlerine bağlı değil",empty:"Henüz gerçek motor kaydedilmedi veya etkinleştirilmedi.",verified:"Ticari kullanım kontrol edildi",unverified:"Ticari kullanım doğrulanmadı"},
 de:{title:"KI-Engine-Status",intro:"Live-Registrierungszahlen. Zielkapazität wird nicht als echte Verbindung dargestellt.",refresh:"Aktualisieren",loading:"Status wird geladen…",error:"Engine-Status konnte nicht geladen werden.",primary:"Primäre Engines",standby:"Standby-Engines",active:"Aktiviert",inactive:"Deaktiviert",target:"Zielkapazität",registered:"Registriert",concurrency:"Maximale parallele Jobs",failover:"Ausfallsicherung",codeReady:"Failover-Logik im Code implementiert",notConnected:"Noch nicht mit Generierungsjobs verbunden",empty:"Noch sind keine echten Engines registriert oder aktiviert.",verified:"Kommerzielle Nutzung geprüft",unverified:"Kommerzielle Nutzung nicht bestätigt"},
 fr:{title:"État des moteurs IA",intro:"Comptages réels du registre. La capacité cible n’est jamais présentée comme une connexion réelle.",refresh:"Actualiser",loading:"Chargement de l’état…",error:"Impossible de charger l’état des moteurs.",primary:"Moteurs principaux",standby:"Moteurs de secours",active:"Activé",inactive:"Désactivé",target:"Capacité cible",registered:"Enregistré",concurrency:"Tâches simultanées max.",failover:"Basculement",codeReady:"Logique de basculement implémentée",notConnected:"Pas encore relié aux tâches de génération",empty:"Aucun moteur réel n’est encore enregistré ou activé.",verified:"Usage commercial vérifié",unverified:"Usage commercial non vérifié"}
};

export default function EngineStatusPanel({ locale }: { locale: Locale }) {
 const [data,setData]=useState<Snapshot|null>(null); const [loading,setLoading]=useState(true); const [failed,setFailed]=useState(false); const t=labels[locale];
 const refresh=useCallback(async()=>{setLoading(true);setFailed(false);try{const response=await fetch("/api/capabilities/providers",{cache:"no-store"});if(!response.ok)throw new Error("status");setData(await response.json() as Snapshot);}catch{setFailed(true);}finally{setLoading(false);}},[]);
 useEffect(()=>{
  let active=true;
  fetch("/api/capabilities/providers",{cache:"no-store"})
   .then(async response=>{if(!response.ok)throw new Error("status");return await response.json() as Snapshot;})
   .then(snapshot=>{if(active)setData(snapshot);})
   .catch(()=>{if(active)setFailed(true);})
   .finally(()=>{if(active)setLoading(false);});
  return ()=>{active=false;};
 },[]);
 return <section className="engine-panel" aria-labelledby="engine-status-title">
  <div className="engine-panel-head"><div><p className="eyebrow">ENGINE OPERATIONS</p><h2 id="engine-status-title">{t.title}</h2><p className="muted">{t.intro}</p></div><button type="button" className="secondary-button" onClick={()=>void refresh()} disabled={loading}>{t.refresh}</button></div>
  {loading&&!data?<p className="engine-message" role="status">{t.loading}</p>:failed&&!data?<p className="engine-message" role="alert">{t.error}</p>:data?<>
   <div className="engine-stats">
    <article className="engine-stat"><span>{t.primary}</span><strong>{data.capacity.registered.primary} / {data.capacity.primary_target}</strong><small>{t.registered} / {t.target}</small></article>
    <article className="engine-stat"><span>{t.standby}</span><strong>{data.capacity.registered.standby} / {data.capacity.standby_target}</strong><small>{t.registered} / {t.target}</small></article>
    <article className="engine-stat"><span>{t.concurrency}</span><strong>{data.capacity.max_concurrent_generation_jobs}</strong></article>
   </div>
   {data.runtime_observability&&<div className="engine-observability" aria-label="Provider capacity and health reporting"><strong>ظرفیت و پایش موتور‌ها</strong><div><span>جای خالی موتور اصلی: <b>{data.runtime_observability.unfilled_primary_slots}</b></span><span>جای خالی موتور پشتیبان: <b>{data.runtime_observability.unfilled_standby_slots}</b></span></div><p>{data.runtime_observability.health_probe_supported?"بررسی سلامت زنده فعال است.":"بررسی سلامت زنده هنوز فعال نیست؛ هیچ درخواست آزمایشی به سرویس‌های خارجی ارسال نمی‌شود."}</p></div>}
   <div className="engine-state"><span className={data.failover.implemented_in_code?"state-dot ready":"state-dot"} />{data.failover.implemented_in_code?t.codeReady:t.inactive}<span className="muted"> · </span>{data.failover.connected_to_generation_jobs?t.active:t.notConnected}</div>
   {data.providers.length? <div className="engine-provider-list">{data.providers.map(p=><article className="engine-provider" key={p.provider_id}><div><strong>{p.display_name}</strong><small>{p.tier==="primary"?t.primary:t.standby} · {p.modalities.join(", ")}</small></div><span className={p.enabled?"provider-enabled":"provider-disabled"}>{p.enabled?t.active:t.inactive}</span><small>{p.commercial_use_verified?t.verified:t.unverified}</small></article>)}</div>:<p className="engine-empty">{t.empty}</p>}
   {failed&&<p className="muted" role="status">{t.error}</p>}
  </>:null}
 </section>;
}
