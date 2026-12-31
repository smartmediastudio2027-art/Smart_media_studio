"use client";

import { useEffect, useState } from "react";
import type { Locale } from "../lib/i18n/locales";

type TourStep = { target: string; title: string; body: string };
type Copy = {
  button: string; title: string; intro: string; introTitle: string; introBody: string;
  learningTitle: string; learningBody: string; featuresTitle: string; featuresBody: string;
  startTitle: string; steps: string[]; active: string; developing: string; connected: string;
  project: string; library: string; ideas: string; characters: string; video: string; audio: string;
  close: string; honest: string; tourStart: string; tourNext: string; tourPrevious: string;
  tourFinish: string; tourSkip: string; tourStep: string; tour: TourStep[];
};

const copy: Record<Locale, Copy> = {
  fa: {
    button:"راهنما و آموزش",title:"مرکز راهنما و آموزش",intro:"استودیو را بشناسید و قدم‌به‌قدم یاد بگیرید چگونه با آن کار کنید.",
    introTitle:"معرفی استودیو",introBody:"استودیوی هوشمند برای مدیریت مسیر تولید محتوای چندرسانه‌ای طراحی می‌شود؛ از ایده و سناریو تا شخصیت‌ها، تصویر، ویدیو، صدا، تدوین و خروجی.",
    learningTitle:"آموزش قدم‌به‌قدم",learningBody:"برای شروع، این مسیر کوتاه را دنبال کنید. آموزش‌های تعاملی و ویدیویی در مراحل بعدی به همین بخش اضافه می‌شوند.",
    featuresTitle:"آشنایی با امکانات",featuresBody:"وضعیت هر قابلیت شفاف نمایش داده می‌شود تا امکانات برنامه‌ریزی‌شده با ابزارهای فعال اشتباه گرفته نشوند.",
    startTitle:"شروع سریع: ساخت اولین پروژه",steps:["در صورت نیاز یک حساب کاربری بسازید یا وارد شوید.","از بخش «ساخت پروژه جدید»، نام و توضیح پروژه را وارد کنید.","زبان سناریو، گفتار و زیرنویس را جداگانه انتخاب کنید.","روی «ایجاد پروژه» بزنید؛ پروژه در فهرست پروژه‌های شما ظاهر می‌شود.","فایل‌های مجاز را از بخش کتابخانه رسانه‌ای بارگذاری و مدیریت کنید."],
    active:"فعال",developing:"در حال توسعه",connected:"نیازمند اتصال موتور",project:"حساب و پروژه‌ها",library:"کتابخانه رسانه‌ای",ideas:"ایده و سناریو",characters:"شخصیت‌ها و صحنه‌ها",video:"تولید تصویر و ویدیو",audio:"صدا و دوبله",close:"بستن راهنما",
    honest:"توجه: ایجاد و مدیریت حساب، پروژه و فایل در نسخه فعلی پیاده‌سازی شده است. تولید واقعی متن، تصویر، صدا و ویدیو هنوز به تکمیل ماژول‌ها و اتصال موتورهای تأییدشده نیاز دارد.",
    tourStart:"شروع راهنمای عملی",tourNext:"مرحله بعد",tourPrevious:"مرحله قبل",tourFinish:"پایان آموزش",tourSkip:"رد کردن آموزش",tourStep:"مرحله",tour:[
      {target:"auth-panel",title:"ورود یا ساخت حساب",body:"از این بخش وارد حساب شوید یا حساب جدید بسازید. برای ادامه، ابتدا ورود لازم است."},
      {target:"project-form",title:"ساخت پروژه",body:"نام پروژه را وارد کنید و در صورت تمایل توضیحی بنویسید. زبان متن، گفتار و زیرنویس را مستقل انتخاب کنید."},
      {target:"media-upload",title:"کتابخانه رسانه‌ای",body:"فایل‌های پشتیبانی‌شده را از این قسمت بارگذاری کنید. فایل‌ها در فضای خصوصی حساب شما نگهداری می‌شوند."},
      {target:"module-grid",title:"ماژول‌های استودیو",body:"این قسمت مسیر قابلیت‌های در حال توسعه را نشان می‌دهد؛ وضعیت هر قابلیت را پیش از استفاده بررسی کنید."}
    ]
  },
  en: {
    button:"Help & tutorials",title:"Help and learning center",intro:"Explore the studio and learn how to use it step by step.",
    introTitle:"Introducing the studio",introBody:"Smart Media Studio is being built to manage the multimedia workflow: ideas and scripts, characters, images, video, audio, editing and export.",
    learningTitle:"Step-by-step learning",learningBody:"Follow this quick path to get started. Interactive and video lessons will be added here in later stages.",
    featuresTitle:"Explore features",featuresBody:"Every feature has a clear status so planned capabilities are not mistaken for available tools.",
    startTitle:"Quick start: create your first project",steps:["Create an account or sign in.","Enter a project name and optional description in New Project.","Choose script, speech and subtitle languages independently.","Select Create Project; it will appear in your project list.","Upload and manage supported files in the media library."],
    active:"Available",developing:"In development",connected:"Engine connection required",project:"Account and projects",library:"Media library",ideas:"Ideas and scripts",characters:"Characters and scenes",video:"Image and video generation",audio:"Audio and dubbing",close:"Close guide",
    honest:"Note: account, project and file management are implemented in the current preview. Actual text, image, audio and video generation still requires completed modules and approved engine connections.",
    tourStart:"Start interactive tour",tourNext:"Next",tourPrevious:"Previous",tourFinish:"Finish tour",tourSkip:"Skip tour",tourStep:"Step",tour:[
      {target:"auth-panel",title:"Sign in or create an account",body:"Use this area to sign in or create an account. Sign-in is needed to continue."},
      {target:"project-form",title:"Create a project",body:"Enter a project name and optional description. Choose text, speech and subtitle languages independently."},
      {target:"media-upload",title:"Media library",body:"Upload supported files here. Your files are stored in your private account space."},
      {target:"module-grid",title:"Studio modules",body:"This area shows the development roadmap. Check each feature's status before expecting it to be usable."}
    ]
  },
  ar: {
    button:"المساعدة والتدريب",title:"مركز المساعدة والتعلّم",intro:"تعرّف على الاستوديو وتعلّم استخدامه خطوة بخطوة.",
    introTitle:"التعريف بالاستوديو",introBody:"يجري تطوير الاستوديو لإدارة إنتاج الوسائط المتعددة من الفكرة والسيناريو إلى الشخصيات والصور والفيديو والصوت والتحرير والتصدير.",
    learningTitle:"التعلّم خطوة بخطوة",learningBody:"اتبع هذا المسار السريع للبدء. ستضاف الدروس التفاعلية والمرئية لاحقًا.",
    featuresTitle:"استكشاف الميزات",featuresBody:"تظهر حالة كل ميزة بوضوح حتى لا تختلط الميزات المخطط لها بالأدوات المتاحة.",
    startTitle:"البدء السريع: إنشاء أول مشروع",steps:["أنشئ حسابًا أو سجّل الدخول.","أدخل اسم المشروع ووصفه الاختياري.","اختر لغات النص والكلام والترجمة كلًّا على حدة.","اضغط إنشاء المشروع ليظهر في قائمة مشاريعك.","ارفع الملفات المدعومة وأدرها في مكتبة الوسائط."],
    active:"متاح",developing:"قيد التطوير",connected:"يتطلب اتصال محرك",project:"الحساب والمشاريع",library:"مكتبة الوسائط",ideas:"الأفكار والسيناريو",characters:"الشخصيات والمشاهد",video:"إنشاء الصور والفيديو",audio:"الصوت والدبلجة",close:"إغلاق الدليل",
    honest:"ملاحظة: إدارة الحسابات والمشاريع والملفات متاحة في النسخة الحالية. يتطلب التوليد الفعلي للنصوص والصور والصوت والفيديو استكمال الوحدات وربط المحركات المعتمدة.",
    tourStart:"بدء الجولة التفاعلية",tourNext:"التالي",tourPrevious:"السابق",tourFinish:"إنهاء الجولة",tourSkip:"تخطي الجولة",tourStep:"الخطوة",tour:[
      {target:"auth-panel",title:"تسجيل الدخول أو إنشاء حساب",body:"استخدم هذا القسم لتسجيل الدخول أو إنشاء حساب. يلزم تسجيل الدخول للمتابعة."},
      {target:"project-form",title:"إنشاء مشروع",body:"أدخل اسم المشروع ووصفًا اختياريًا، واختر لغات النص والصوت والترجمة بشكل مستقل."},
      {target:"media-upload",title:"مكتبة الوسائط",body:"ارفع الملفات المدعومة هنا. تُحفظ ملفاتك في مساحة حسابك الخاصة."},
      {target:"module-grid",title:"وحدات الاستوديو",body:"يعرض هذا القسم الميزات قيد التطوير. تحقق من حالة كل ميزة قبل استخدامها."}
    ]
  },
  tr: {
    button:"Yardım ve eğitim",title:"Yardım ve öğrenme merkezi",intro:"Stüdyoyu keşfedin ve adım adım kullanmayı öğrenin.",
    introTitle:"Stüdyoyu tanıyın",introBody:"Stüdyo; fikir ve senaryodan karakter, görsel, video, ses, kurgu ve dışa aktarmaya kadar çoklu ortam iş akışını yönetmek için geliştiriliyor.",
    learningTitle:"Adım adım eğitim",learningBody:"Başlamak için bu kısa yolu izleyin. Etkileşimli ve videolu dersler sonraki aşamalarda eklenecek.",
    featuresTitle:"Özellikleri keşfedin",featuresBody:"Planlanan özelliklerle kullanılabilir araçları karıştırmamak için her özelliğin durumu açıkça gösterilir.",
    startTitle:"Hızlı başlangıç: ilk projenizi oluşturun",steps:["Hesap oluşturun veya giriş yapın.","Yeni Proje bölümüne ad ve isteğe bağlı açıklama girin.","Senaryo, konuşma ve altyazı dillerini ayrı seçin.","Proje Oluştur'a basın; projeniz listede görünür.","Medya kitaplığında desteklenen dosyaları yükleyip yönetin."],
    active:"Kullanılabilir",developing:"Geliştiriliyor",connected:"Motor bağlantısı gerekli",project:"Hesap ve projeler",library:"Medya kitaplığı",ideas:"Fikir ve senaryo",characters:"Karakterler ve sahneler",video:"Görsel ve video üretimi",audio:"Ses ve dublaj",close:"Kılavuzu kapat",
    honest:"Not: Hesap, proje ve dosya yönetimi mevcut önizlemede uygulanmıştır. Gerçek metin, görsel, ses ve video üretimi için modüllerin tamamlanması ve onaylı motor bağlantıları gerekir.",
    tourStart:"Etkileşimli turu başlat",tourNext:"İleri",tourPrevious:"Geri",tourFinish:"Turu bitir",tourSkip:"Turu atla",tourStep:"Adım",tour:[
      {target:"auth-panel",title:"Giriş yapın veya hesap oluşturun",body:"Giriş yapmak ya da hesap oluşturmak için bu alanı kullanın. Devam etmek için giriş gerekir."},
      {target:"project-form",title:"Proje oluşturun",body:"Proje adını ve isteğe bağlı açıklamayı girin. Metin, konuşma ve altyazı dillerini ayrı seçin."},
      {target:"media-upload",title:"Medya kitaplığı",body:"Desteklenen dosyaları buradan yükleyin. Dosyalar özel hesap alanınızda saklanır."},
      {target:"module-grid",title:"Stüdyo modülleri",body:"Bu alan geliştirme yol haritasını gösterir. Bir özelliği kullanmadan önce durumunu kontrol edin."}
    ]
  },
  de: {
    button:"Hilfe und Schulungen",title:"Hilfe- und Lernzentrum",intro:"Entdecken Sie das Studio und lernen Sie die Nutzung Schritt für Schritt.",
    introTitle:"Das Studio kennenlernen",introBody:"Das Studio wird zur Verwaltung des Multimedia-Workflows entwickelt: von Ideen und Skripten bis zu Figuren, Bildern, Video, Audio, Schnitt und Export.",
    learningTitle:"Schritt-für-Schritt-Lernen",learningBody:"Folgen Sie diesem kurzen Einstieg. Interaktive und Video-Lektionen werden später ergänzt.",
    featuresTitle:"Funktionen entdecken",featuresBody:"Der Status jeder Funktion wird klar angezeigt, damit geplante Funktionen nicht mit verfügbaren Werkzeugen verwechselt werden.",
    startTitle:"Schnellstart: Erstes Projekt erstellen",steps:["Erstellen Sie ein Konto oder melden Sie sich an.","Geben Sie unter Neues Projekt einen Namen und eine optionale Beschreibung ein.","Wählen Sie Skript-, Sprach- und Untertitelsprache getrennt aus.","Klicken Sie auf Projekt erstellen; es erscheint in Ihrer Projektliste.","Laden Sie unterstützte Dateien in der Medienbibliothek hoch und verwalten Sie sie."],
    active:"Verfügbar",developing:"In Entwicklung",connected:"Engine-Verbindung erforderlich",project:"Konto und Projekte",library:"Medienbibliothek",ideas:"Ideen und Skripte",characters:"Figuren und Szenen",video:"Bild- und Videogenerierung",audio:"Audio und Synchronisation",close:"Hilfe schließen",
    honest:"Hinweis: Konto-, Projekt- und Dateiverwaltung sind in der aktuellen Vorschau implementiert. Die tatsächliche Text-, Bild-, Audio- und Videogenerierung benötigt fertige Module und genehmigte Engine-Verbindungen.",
    tourStart:"Interaktive Tour starten",tourNext:"Weiter",tourPrevious:"Zurück",tourFinish:"Tour beenden",tourSkip:"Tour überspringen",tourStep:"Schritt",tour:[
      {target:"auth-panel",title:"Anmelden oder Konto erstellen",body:"Melden Sie sich hier an oder erstellen Sie ein Konto. Zum Fortfahren ist eine Anmeldung erforderlich."},
      {target:"project-form",title:"Projekt erstellen",body:"Geben Sie einen Projektnamen und eine optionale Beschreibung ein. Wählen Sie Text-, Sprach- und Untertitelsprache getrennt."},
      {target:"media-upload",title:"Medienbibliothek",body:"Laden Sie hier unterstützte Dateien hoch. Ihre Dateien bleiben in Ihrem privaten Kontobereich."},
      {target:"module-grid",title:"Studio-Module",body:"Dieser Bereich zeigt die Entwicklungsplanung. Prüfen Sie den Status, bevor Sie eine Funktion erwarten."}
    ]
  },
  fr: {
    button:"Aide et tutoriels",title:"Centre d’aide et d’apprentissage",intro:"Découvrez le studio et apprenez à l’utiliser étape par étape.",
    introTitle:"Présentation du studio",introBody:"Le studio est conçu pour gérer le flux multimédia, des idées et scénarios aux personnages, images, vidéos, sons, montage et exportation.",
    learningTitle:"Apprentissage pas à pas",learningBody:"Suivez ce parcours rapide pour commencer. Des leçons interactives et vidéo seront ajoutées ultérieurement.",
    featuresTitle:"Découvrir les fonctionnalités",featuresBody:"L’état de chaque fonctionnalité est clairement indiqué afin de distinguer les outils disponibles de ceux qui sont prévus.",
    startTitle:"Démarrage rapide : créer votre premier projet",steps:["Créez un compte ou connectez-vous.","Saisissez le nom du projet et une description facultative.","Choisissez séparément les langues du scénario, de la voix et des sous-titres.","Cliquez sur Créer le projet ; il apparaîtra dans votre liste.","Importez et gérez les fichiers compatibles dans la bibliothèque multimédia."],
    active:"Disponible",developing:"En développement",connected:"Connexion à un moteur requise",project:"Compte et projets",library:"Bibliothèque multimédia",ideas:"Idées et scénarios",characters:"Personnages et scènes",video:"Génération d’images et de vidéos",audio:"Audio et doublage",close:"Fermer le guide",
    honest:"Remarque : la gestion des comptes, projets et fichiers est disponible dans l’aperçu actuel. La génération réelle de texte, d’images, d’audio et de vidéo nécessite des modules finalisés et des connexions approuvées.",
    tourStart:"Lancer la visite interactive",tourNext:"Suivant",tourPrevious:"Précédent",tourFinish:"Terminer la visite",tourSkip:"Ignorer la visite",tourStep:"Étape",tour:[
      {target:"auth-panel",title:"Connexion ou création de compte",body:"Utilisez cette zone pour vous connecter ou créer un compte. La connexion est nécessaire pour continuer."},
      {target:"project-form",title:"Créer un projet",body:"Saisissez un nom et une description facultative. Choisissez séparément les langues du texte, de la voix et des sous-titres."},
      {target:"media-upload",title:"Bibliothèque multimédia",body:"Importez ici les fichiers pris en charge. Ils sont conservés dans votre espace privé."},
      {target:"module-grid",title:"Modules du studio",body:"Cette zone présente la feuille de route. Vérifiez l’état d’une fonction avant de compter sur sa disponibilité."}
    ]
  }
};

export default function GuidePanel({ locale, isAuthenticated }: { locale: Locale; isAuthenticated: boolean }) {
  const [open, setOpen] = useState(false);
  const [tourIndex, setTourIndex] = useState<number | null>(null);
  const t = copy[locale];
  const tour = isAuthenticated ? t.tour.slice(1) : [t.tour[0], t.tour[3]];
  const current = tourIndex === null ? null : tour[Math.min(tourIndex, tour.length - 1)];

  useEffect(() => {
    if (!current) return;
    const target = document.querySelector<HTMLElement>(`[data-guide="${current.target}"]`);
    target?.scrollIntoView({ behavior: "smooth", block: "center" });
    target?.classList.add("guide-target-active");
    return () => target?.classList.remove("guide-target-active");
  }, [current]);

  function startTour() {
    setOpen(true);
    setTourIndex(0);
  }

  return <>
    <button className="guide-toggle" type="button" aria-expanded={open} aria-controls="studio-guide" onClick={() => { setOpen((value) => !value); setTourIndex(null); }}>
      <span aria-hidden="true">?</span> {t.button}
    </button>
    {open && <section className="guide-panel" id="studio-guide" aria-labelledby="guide-title">
      <div className="guide-panel-head"><div><p className="eyebrow">SMART MEDIA STUDIO · HELP</p><h2 id="guide-title">{t.title}</h2><p>{t.intro}</p></div><button className="secondary-button" type="button" onClick={() => { setOpen(false); setTourIndex(null); }}>{t.close}</button></div>
      {current && <div className="guide-tour-card" aria-live="polite">
        <p className="eyebrow">{t.tourStep} {tourIndex! + 1} / {tour.length}</p>
        <h3>{current.title}</h3><p>{current.body}</p>
        <div className="guide-tour-actions">
          <button className="secondary-button" type="button" onClick={() => setTourIndex((value) => Math.max(0, (value ?? 0) - 1))} disabled={tourIndex === 0}>{t.tourPrevious}</button>
          {tourIndex! < tour.length - 1
            ? <button type="button" onClick={() => setTourIndex((value) => (value ?? 0) + 1)}>{t.tourNext}</button>
            : <button type="button" onClick={() => setTourIndex(null)}>{t.tourFinish}</button>}
          <button className="text-button" type="button" onClick={() => setTourIndex(null)}>{t.tourSkip}</button>
        </div>
      </div>}
      {!current && <button className="guide-tour-start" type="button" onClick={startTour}>{t.tourStart}</button>}
      <div className="guide-grid">
        <article className="guide-card"><span className="guide-symbol" aria-hidden="true">01</span><h3>{t.introTitle}</h3><p>{t.introBody}</p></article>
        <article className="guide-card"><span className="guide-symbol" aria-hidden="true">02</span><h3>{t.learningTitle}</h3><p>{t.learningBody}</p></article>
        <article className="guide-card"><span className="guide-symbol" aria-hidden="true">03</span><h3>{t.featuresTitle}</h3><p>{t.featuresBody}</p></article>
      </div>
      <div className="guide-tutorial"><h3>{t.startTitle}</h3><ol>{t.steps.map((step, index) => <li key={index}>{step}</li>)}</ol></div>
      <div className="guide-status-list">
        <div><strong>{t.project}</strong><span className="guide-status available">{t.active}</span></div>
        <div><strong>{t.library}</strong><span className="guide-status available">{t.active}</span></div>
        <div><strong>{t.ideas}</strong><span className="guide-status planned">{t.developing}</span></div>
        <div><strong>{t.characters}</strong><span className="guide-status planned">{t.developing}</span></div>
        <div><strong>{t.video}</strong><span className="guide-status pending">{t.connected}</span></div>
        <div><strong>{t.audio}</strong><span className="guide-status pending">{t.connected}</span></div>
      </div>
      <p className="guide-note">{t.honest}</p>
    </section>}
  </>;
}
