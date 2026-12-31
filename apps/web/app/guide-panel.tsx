"use client";

import { useState } from "react";
import type { Locale } from "../lib/i18n/locales";

type Copy = {
  button: string; title: string; intro: string; introTitle: string; introBody: string;
  learningTitle: string; learningBody: string; featuresTitle: string; featuresBody: string;
  startTitle: string; steps: string[]; active: string; developing: string; connected: string;
  project: string; library: string; ideas: string; characters: string; video: string; audio: string;
  close: string; honest: string;
};

const copy: Record<Locale, Copy> = {
  fa: {
    button:"راهنما و آموزش",title:"مرکز راهنما و آموزش",intro:"استودیو را بشناسید و قدم‌به‌قدم یاد بگیرید چگونه با آن کار کنید.",
    introTitle:"معرفی استودیو",introBody:"استودیوی هوشمند برای مدیریت مسیر تولید محتوای چندرسانه‌ای طراحی می‌شود؛ از ایده و سناریو تا شخصیت‌ها، تصویر، ویدیو، صدا، تدوین و خروجی.",
    learningTitle:"آموزش قدم‌به‌قدم",learningBody:"برای شروع، این مسیر کوتاه را دنبال کنید. آموزش‌های تعاملی و ویدیویی در مراحل بعدی به همین بخش اضافه می‌شوند.",
    featuresTitle:"آشنایی با امکانات",featuresBody:"وضعیت هر قابلیت شفاف نمایش داده می‌شود تا امکانات برنامه‌ریزی‌شده با ابزارهای فعال اشتباه گرفته نشوند.",
    startTitle:"شروع سریع: ساخت اولین پروژه",steps:["در صورت نیاز یک حساب کاربری بسازید یا وارد شوید.","از بخش «ساخت پروژه جدید»، نام و توضیح پروژه را وارد کنید.","زبان سناریو، گفتار و زیرنویس را جداگانه انتخاب کنید.","روی «ایجاد پروژه» بزنید؛ پروژه در فهرست پروژه‌های شما ظاهر می‌شود.","فایل‌های مجاز را از بخش کتابخانه رسانه‌ای بارگذاری و مدیریت کنید."],
    active:"فعال",developing:"در حال توسعه",connected:"نیازمند اتصال موتور",project:"حساب و پروژه‌ها",library:"کتابخانه رسانه‌ای",ideas:"ایده و سناریو",characters:"شخصیت‌ها و صحنه‌ها",video:"تولید تصویر و ویدیو",audio:"صدا و دوبله",close:"بستن راهنما",
    honest:"توجه: ایجاد و مدیریت حساب، پروژه و فایل در نسخه فعلی پیاده‌سازی شده است. تولید واقعی متن، تصویر، صدا و ویدیو هنوز به تکمیل ماژول‌ها و اتصال موتورهای تأییدشده نیاز دارد."
  },
  en: {
    button:"Help & tutorials",title:"Help and learning center",intro:"Explore the studio and learn how to use it step by step.",
    introTitle:"Introducing the studio",introBody:"Smart Media Studio is being built to manage the multimedia workflow: ideas and scripts, characters, images, video, audio, editing and export.",
    learningTitle:"Step-by-step learning",learningBody:"Follow this quick path to get started. Interactive and video lessons will be added here in later stages.",
    featuresTitle:"Explore features",featuresBody:"Every feature has a clear status so planned capabilities are not mistaken for available tools.",
    startTitle:"Quick start: create your first project",steps:["Create an account or sign in.","Enter a project name and optional description in New Project.","Choose script, speech and subtitle languages independently.","Select Create Project; it will appear in your project list.","Upload and manage supported files in the media library."],
    active:"Available",developing:"In development",connected:"Engine connection required",project:"Account and projects",library:"Media library",ideas:"Ideas and scripts",characters:"Characters and scenes",video:"Image and video generation",audio:"Audio and dubbing",close:"Close guide",
    honest:"Note: account, project and file management are implemented in the current preview. Actual text, image, audio and video generation still requires completed modules and approved engine connections."
  },
  ar: {
    button:"المساعدة والتدريب",title:"مركز المساعدة والتعلّم",intro:"تعرّف على الاستوديو وتعلّم استخدامه خطوة بخطوة.",
    introTitle:"التعريف بالاستوديو",introBody:"يجري تطوير الاستوديو لإدارة إنتاج الوسائط المتعددة من الفكرة والسيناريو إلى الشخصيات والصور والفيديو والصوت والتحرير والتصدير.",
    learningTitle:"التعلّم خطوة بخطوة",learningBody:"اتبع هذا المسار السريع للبدء. ستضاف الدروس التفاعلية والمرئية لاحقًا.",
    featuresTitle:"استكشاف الميزات",featuresBody:"تظهر حالة كل ميزة بوضوح حتى لا تختلط الميزات المخطط لها بالأدوات المتاحة.",
    startTitle:"البدء السريع: إنشاء أول مشروع",steps:["أنشئ حسابًا أو سجّل الدخول.","أدخل اسم المشروع ووصفه الاختياري.","اختر لغات النص والكلام والترجمة كلًّا على حدة.","اضغط إنشاء المشروع ليظهر في قائمة مشاريعك.","ارفع الملفات المدعومة وأدرها في مكتبة الوسائط."],
    active:"متاح",developing:"قيد التطوير",connected:"يتطلب اتصال محرك",project:"الحساب والمشاريع",library:"مكتبة الوسائط",ideas:"الأفكار والسيناريو",characters:"الشخصيات والمشاهد",video:"إنشاء الصور والفيديو",audio:"الصوت والدبلجة",close:"إغلاق الدليل",
    honest:"ملاحظة: إدارة الحسابات والمشاريع والملفات متاحة في النسخة الحالية. يتطلب التوليد الفعلي للنصوص والصور والصوت والفيديو استكمال الوحدات وربط المحركات المعتمدة."
  },
  tr: {
    button:"Yardım ve eğitim",title:"Yardım ve öğrenme merkezi",intro:"Stüdyoyu keşfedin ve adım adım kullanmayı öğrenin.",
    introTitle:"Stüdyoyu tanıyın",introBody:"Stüdyo; fikir ve senaryodan karakter, görsel, video, ses, kurgu ve dışa aktarmaya kadar çoklu ortam iş akışını yönetmek için geliştiriliyor.",
    learningTitle:"Adım adım eğitim",learningBody:"Başlamak için bu kısa yolu izleyin. Etkileşimli ve videolu dersler sonraki aşamalarda eklenecek.",
    featuresTitle:"Özellikleri keşfedin",featuresBody:"Planlanan özelliklerle kullanılabilir araçları karıştırmamak için her özelliğin durumu açıkça gösterilir.",
    startTitle:"Hızlı başlangıç: ilk projenizi oluşturun",steps:["Hesap oluşturun veya giriş yapın.","Yeni Proje bölümüne ad ve isteğe bağlı açıklama girin.","Senaryo, konuşma ve altyazı dillerini ayrı seçin.","Proje Oluştur'a basın; projeniz listede görünür.","Medya kitaplığında desteklenen dosyaları yükleyip yönetin."],
    active:"Kullanılabilir",developing:"Geliştiriliyor",connected:"Motor bağlantısı gerekli",project:"Hesap ve projeler",library:"Medya kitaplığı",ideas:"Fikir ve senaryo",characters:"Karakterler ve sahneler",video:"Görsel ve video üretimi",audio:"Ses ve dublaj",close:"Kılavuzu kapat",
    honest:"Not: Hesap, proje ve dosya yönetimi mevcut önizlemede uygulanmıştır. Gerçek metin, görsel, ses ve video üretimi için modüllerin tamamlanması ve onaylı motor bağlantıları gerekir."
  },
  de: {
    button:"Hilfe und Schulungen",title:"Hilfe- und Lernzentrum",intro:"Entdecken Sie das Studio und lernen Sie die Nutzung Schritt für Schritt.",
    introTitle:"Das Studio kennenlernen",introBody:"Das Studio wird zur Verwaltung des Multimedia-Workflows entwickelt: von Ideen und Skripten bis zu Figuren, Bildern, Video, Audio, Schnitt und Export.",
    learningTitle:"Schritt-für-Schritt-Lernen",learningBody:"Folgen Sie diesem kurzen Einstieg. Interaktive und Video-Lektionen werden später ergänzt.",
    featuresTitle:"Funktionen entdecken",featuresBody:"Der Status jeder Funktion wird klar angezeigt, damit geplante Funktionen nicht mit verfügbaren Werkzeugen verwechselt werden.",
    startTitle:"Schnellstart: Erstes Projekt erstellen",steps:["Erstellen Sie ein Konto oder melden Sie sich an.","Geben Sie unter Neues Projekt einen Namen und eine optionale Beschreibung ein.","Wählen Sie Skript-, Sprach- und Untertitelsprache getrennt aus.","Klicken Sie auf Projekt erstellen; es erscheint in Ihrer Projektliste.","Laden Sie unterstützte Dateien in der Medienbibliothek hoch und verwalten Sie sie."],
    active:"Verfügbar",developing:"In Entwicklung",connected:"Engine-Verbindung erforderlich",project:"Konto und Projekte",library:"Medienbibliothek",ideas:"Ideen und Skripte",characters:"Figuren und Szenen",video:"Bild- und Videogenerierung",audio:"Audio und Synchronisation",close:"Hilfe schließen",
    honest:"Hinweis: Konto-, Projekt- und Dateiverwaltung sind in der aktuellen Vorschau implementiert. Die tatsächliche Text-, Bild-, Audio- und Videogenerierung benötigt fertige Module und genehmigte Engine-Verbindungen."
  },
  fr: {
    button:"Aide et tutoriels",title:"Centre d’aide et d’apprentissage",intro:"Découvrez le studio et apprenez à l’utiliser étape par étape.",
    introTitle:"Présentation du studio",introBody:"Le studio est conçu pour gérer le flux multimédia, des idées et scénarios aux personnages, images, vidéos, sons, montage et exportation.",
    learningTitle:"Apprentissage pas à pas",learningBody:"Suivez ce parcours rapide pour commencer. Des leçons interactives et vidéo seront ajoutées ultérieurement.",
    featuresTitle:"Découvrir les fonctionnalités",featuresBody:"L’état de chaque fonctionnalité est clairement indiqué afin de distinguer les outils disponibles de ceux qui sont prévus.",
    startTitle:"Démarrage rapide : créer votre premier projet",steps:["Créez un compte ou connectez-vous.","Saisissez le nom du projet et une description facultative.","Choisissez séparément les langues du scénario, de la voix et des sous-titres.","Cliquez sur Créer le projet ; il apparaîtra dans votre liste.","Importez et gérez les fichiers compatibles dans la bibliothèque multimédia."],
    active:"Disponible",developing:"En développement",connected:"Connexion à un moteur requise",project:"Compte et projets",library:"Bibliothèque multimédia",ideas:"Idées et scénarios",characters:"Personnages et scènes",video:"Génération d’images et de vidéos",audio:"Audio et doublage",close:"Fermer le guide",
    honest:"Remarque : la gestion des comptes, projets et fichiers est disponible dans l’aperçu actuel. La génération réelle de texte, d’images, d’audio et de vidéo nécessite des modules finalisés et des connexions approuvées."
  }
};

export default function GuidePanel({ locale }: { locale: Locale }) {
  const [open, setOpen] = useState(false);
  const t = copy[locale];
  return <>
    <button className="guide-toggle" type="button" aria-expanded={open} aria-controls="studio-guide" onClick={() => setOpen((value) => !value)}>
      <span aria-hidden="true">?</span> {t.button}
    </button>
    {open && <section className="guide-panel" id="studio-guide" aria-labelledby="guide-title">
      <div className="guide-panel-head"><div><p className="eyebrow">SMART MEDIA STUDIO · HELP</p><h2 id="guide-title">{t.title}</h2><p>{t.intro}</p></div><button className="secondary-button" type="button" onClick={() => setOpen(false)}>{t.close}</button></div>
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
