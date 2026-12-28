# metu-mcp

<p>
  <img alt="Version" src="https://img.shields.io/badge/version-0.11.0-111827">
  <img alt="Campuses" src="https://img.shields.io/badge/campus-Ankara%20%26%20NCC%20(Cyprus)-A3162D">
  <img alt="SAIS Firewall" src="https://img.shields.io/badge/SAIS-Read--Only%20Firewall-16a34a">
  <img alt="License" src="https://img.shields.io/badge/license-MIT-2563eb">
  <a href="README.en.md"><img alt="Full English README" src="https://img.shields.io/badge/README-English-0f172a"></a>
</p>

**Türkçe:** ODTÜ Ankara ve Kuzey Kıbrıs (KKK / NCC) öğrencileri ile akademisyenleri için yerel çalışan, resmi olmayan bir Model Context Protocol (MCP) sunucusu. ODTÜClass, ODTÜ Mail, NCC CET, NCC Intranet, salt-okunur SAIS + çakışmasız ders programı planlayıcı, akademik takvim (`.ics`), canlı ringler, Mediko, yemekhane, otopark, derslik bulucu, katalog/müfredat/önkoşul ağacı, OpenMETU tez araması + atıf üretici ve ODTÜ GPA hesaplayıcıyı Cursor, Claude, Antigravity ve Cherry Studio'da doğrudan kullanabilirsin.

**English:** An unofficial, 100% local Model Context Protocol (MCP) server for **METU (ODTÜ) Ankara & Northern Cyprus Campus (NCC)** students and faculty. Connect Cursor, Claude (Desktop/Code), Antigravity, or Cherry Studio to ODTUClass, METU Mail, NCC CET exams, NCC Intranet, read-only SAIS course sections & conflict-free schedule planner, academic calendars (`.ics`), live Ankara GPS ring buses / NCC shuttles, Mediko doctors, dining, parking rules, classroom finder, 8-semester curricula, prerequisite trees, OpenMETU theses (with abstracts, PDFs & APA/IEEE/BibTeX citations), and a regulation-compliant METU GPA calculator. *(See the full [English README](README.en.md) for complete setup and tool docs.)*

> Bu proje Orta Doğu Teknik Üniversitesi (ODTÜ / METU) veya ODTÜ Bilgi İşlem Daire Başkanlığı (BİDB) ile ilişkili değildir. Bağımsız, açık kaynaklı bir öğrenci projesidir. Kamuya açık sayfalardan gelen her yanıtta resmi kaynak bağlantısı ve son kontrol saati yer alır; kritik tarih ve kuralları mutlaka resmi bağlantıdan teyit et.

![metu-mcp tanıtımı](docs/demo.gif)

[Tam çözünürlüklü tanıtım videosu (MP4)](docs/demo.mp4)

## Tüm Özellikler (v0.11.0)

| Kategori | Özellikler |
| :--- | :--- |
| **Çift Kampüs Profili (Ankara & Kıbrıs / NCC)** | Kurulumda (`metu-mcp setup`) kampüsün sorulur. Kıbrıs seçersen tüm araçlar aksi belirtilmedikçe otomatik NCC kaynaklarını, Ankara seçersen Ankara kaynaklarını kullanır (`metu-mcp campus ankara\|ncc`). |
| **ODTÜClass (Moodle REST)** | Kayıtlı dersler, materyaller, PDF/DOCX/kod dosyası okuma, ödev/teslim durumu, quizler, not defteri, forumlar, haftalık özet, değişiklik özeti (`get_digest`) ve açık onaylı (`confirm=True`) yazma araçları. |
| **ODTÜ Mail (IMAP & SMTP)** | Gelen kutusu okuma/arama, ek listeleme, ekli mail gönderme (önizleme + açık onay zorunlu; Türkçe/İngilizce minik imza). |
| **Salt-Okunur SAIS + Güvenlik Duvarı** | `Program 64` (207 Ankara & NCC bölümü, açılan dersler, şubeler, hocalar, saatler) ve `Program 178` (MUST / Elective ders kategorileri). **Kayıt dondurma, kayıt silme (`269`), ders ekle-sil/çekilme (`60`) ve başvurular kod seviyesinde kalıcı engellidir.** |
| **Çakışmasız Ders Programı Planlayıcı** | SAIS şubelerinden *"Cuma boş olsun, 09:40 öncesi ders olmasın"* kurallarıyla çakışmasız tüm şube kombinasyonlarını hesaplar. |
| **ODTÜ KKK CET & NCC Intranet** | CET vize/final sınav tarihleri, derslikler ve haftalık program + `intranet.ncc.metu.edu.tr` salt-okunur servisleri (Libcal oda rezervasyonu, Telefon Rehberi, Yurtlar, Teknik Hizmetler, Yaz Stajı, Sinerji, Bilişim/VPN SSS ve PDF el kitapçıkları). |
| **Akademik Takvim & Birleşik `.ics`** | Ankara (ÖİDB) ve Kıbrıs (NCC) akademik takvimleri + ödev, quiz ve CET sınavlarını tek `.ics` dosyasıyla Google/Apple Takvim'e aktarma. |
| **Kampüs Yaşamı (Canlı Kaynaklı)** | Ankara canlı GPS ring (`ring.metu.edu.tr`) / NCC ulaşım & KİBHAŞ, Ankara canlı Mediko doktor listesi (`srm.metu.edu.tr`) / NCC Mediko saat & acil numaralar, yemekhane & kantinler, Ankara taşıt pulu saat/gün otopark kontrolü, duyurular, derslik/bina bulucu (`MM-25`, `TZ-11`, `SFL-104`). |
| **Katalog, Müfredat, Kütüphane & GPA** | `catalog.metu.edu.tr` ders sorgu, **8 dönemlik bölüm müfredatı**, özyinelemeli **önkoşul ağacı & uygunluk kontrolü**, `open.metu.edu.tr` tez arama + **APA / IEEE / BibTeX** atıf üretici, Koha kütüphane kataloğu + VPN rehberi, ODTÜ 4.00 yönetmeliğine uygun GPA/CGPA (repeat + hedef ortalama) hesaplayıcı. |
| **Akademisyenler & Asistanlar İçin** | CET gözetmenlik takvimi + `.ics`, not giriş/danışman onay takvimi filtresi, `avesis.metu.edu.tr` akademisyen araması, ODTÜClass eğitmen özeti ve ödev/quiz + çözüm anahtarı PDF taslağı. |
| **Unslop Minimal A4 PDF Şablonu** | Beyaz kağıt zemini, `1px` nötr çerçeveler, KaTeX formüller, kesikli çözüm alanı, sayfa altı cevap anahtarı (mor gradyan, glow veya emoji süslemesi yok). |
| **Yerel LLM Harness (Ollama / LM Studio / vLLM)** | Herhangi bir yerel (sansürsüz dahil) OpenAI-uyumlu modeli doğrudan `metu-mcp` araçlarına bağlar (`metu-mcp harness`, `metu-mcp serve --transport streamable-http\|sse`, `tools-schema`). Yazma araçları kod seviyesinde `[e/H]` terminal onayıyla kilitlidir. |
| **Tek Komutla Kurulum & Güncelleme** | `uv run metu-mcp setup` + `uv run metu-mcp install cursor\|claude\|antigravity` + şifre/kampüs silinmeden tek komutla `uv run metu-mcp update`. |

> [!TIP]
> **Başka bir üniversite için kendi MCP'ni oluşturmak ister misin?** İTÜ, Harvard, Boğaziçi, Stanford veya herhangi bir üniversite için aynı güvenlik duvarıyla çalışan evrensel şablon & otomatik servis keşif aracı: **[`university-mcp-kit`](https://github.com/Hanzademir/university-mcp-kit)**.

> [!IMPORTANT]
> **SAIS Güvenlik Duvarı (Salt-Okunur Garanti):** `metu-mcp` ODTÜ SAIS/OIBS tarafında **yalnızca okuma** yapar. **Kayıt dondurma, kayıt silme/iptal (`Program 269`), ders ekleme/bırakma/çekilme (`Program 60`), yatay geçiş/ÇAP/burs başvurusu veya kişisel bilgi değişikliği** kod seviyesindeki sabit güvenlik duvarı (`enforce_sais_firewall`) ile kalıcı olarak engellenmiştir. Bu işlemler herhangi bir prompt, komut veya parametreyle açılamaz; istek daha ağa çıkmadan durdurulur.

Program yalnızca kendi bilgisayarında çalışır. Kullanıcı adın, şifren ve Moodle token'ın işletim sisteminin kasa sisteminde (Windows Credential Manager, macOS Keychain veya Secret Service) tutulur ve sadece `*.metu.edu.tr` adreslerine gider.

## Neler yapabilir?

### ODTÜClass okuma ve özet

ODTÜClass bağlantısı Moodle'ın resmi Mobile Web Service REST API'si üzerinden çalışır.

| Araç | Açıklama |
| :--- | :--- |
| `odtuclass_status` | Bağlantıyı ve giriş yapılan öğrenci bilgisini gösterir |
| `list_courses` | Kayıtlı dersleri listeler |
| `get_course_contents` | Bir dersin haftalarını, modüllerini ve indirilebilir dosyalarını getirir |
| `list_assignments` | Tüm derslerdeki veya tek dersteki ödevleri son teslim tarihine göre sıralar |
| `get_assignment_status` | Bir ödevin teslim durumunu (`submitted`, `draft`, `new`), notunu ve hoca yorumunu getirir |
| `get_grades` | Tüm derslerin not özetini veya seçilen dersin ayrıntılı not defterini getirir |
| `list_announcements` | Ders duyurularını listeler |
| `list_forums`, `get_forum_discussions`, `get_discussion_posts` | Ders forumlarını ve tartışma başlıklarını okur |
| `list_quizzes` | Quiz açılış ve kapanış zamanlarını getirir |
| `get_upcoming_events` | Önümüzdeki N günün takvim etkinliklerini listeler |
| `download_and_read_file` | ODTÜClass'tan dosya indirir ve PDF, DOCX, HTML, TXT veya kod içeriğini metne çevirir |
| `get_week_overview` | Önümüzdeki günlerin ödevlerini (teslim durumuyla), quizlerini ve takvim etkinliklerini tek çağrıda toplar |
| `get_digest` | Son kontrolden beri eklenen ödevleri, yeni duyuruları ve değişen notları gösterir |

### ODTÜClass yazma araçları (onaylı)

Hesapta değişiklik yapan her araç varsayılan olarak `confirm=False` ile çalışır. Önce ne yapacağını gösteren bir önizleme döner; sen onaylayıp `confirm=True` ile tekrar çağrılmadan hiçbir işlem yapılmaz.

| Araç | Açıklama |
| :--- | :--- |
| `submit_assignment` | Yerel dosya veya metin yükler (varsayılan olarak taslak kaydeder; kesin teslim için `submit_for_grading=True` gerekir) |
| `reply_to_forum_post` | Bir forum gönderisine yanıt yazar |
| `create_forum_discussion` | Bir forumda yeni tartışma başlığı açar |
| `set_activity_completion` | Ders modülünü tamamlandı veya tamamlanmadı olarak işaretler |

Yazma araçlarını tamamen kapatmak için `MCP_METU_ODTUCLASS_WRITES=0` ortam değişkenini ayarlayabilirsin.

### Kampüs profili (Ankara & Kuzey Kıbrıs / NCC)

Kurulumda (`metu-mcp setup`) hangi kampüste okuduğun sorulur. **Kıbrıs (NCC)** seçtiğinde aksi belirtilmedikçe tüm kampüs araçları otomatik olarak ODTÜ KKK kaynaklarını (`ncc.metu.edu.tr`, `cet.ncc.metu.edu.tr`), **Ankara** seçtiğinde ise Ankara kaynaklarını (`oidb.metu.edu.tr`, `kafeterya.metu.edu.tr`, `ring.metu.edu.tr`, `srm.metu.edu.tr`, `ihm.metu.edu.tr`) kullanır. İstediğin zaman `campus="ankara"` veya `campus="ncc"` diyerek diğer kampüsü de sorabilirsin.

| Araç | Açıklama |
| :--- | :--- |
| `get_campus_profile` | Aktif kampüs tercihini (`ankara` veya `ncc`) gösterir |
| `set_campus_profile` | Varsayılan kampüsü değiştirir (`ankara` / `ncc` / `kibris`) |

### ODTÜ akademik takvim (Ankara + NCC & `.ics` dışa aktarma)

Seçili kampüse göre Ankara (`oidb.metu.edu.tr`) veya Kuzey Kıbrıs (`ncc.metu.edu.tr/tr/akademik-takvim`) resmi sayfalarından güncel akademik yıl takvimini okur, giriş gerektirmez.

| Araç | Açıklama |
| :--- | :--- |
| `list_academic_calendar_years` | Yayımlanmış akademik yıl takvimlerini listeler (`tr` veya `en`) |
| `get_academic_calendar` | Dönem (`Güz`, `Bahar`, `Yaz`), anahtar kelime (`ekle-bırak`, `final`, `kayıt`) veya yaklaşan tarih filtresiyle takvimi getirir |
| `export_academic_calendar_ics` | Filtrelenen akademik takvim tarihlerini Google/Apple Takvim'e aktarmak üzere `.ics` dosyası olarak kaydeder |

### Kampüs yaşamı: Yemekhane, Ring, Mediko, Duyurular, Otopark & Linkler

Her araç kampüs profiline göre Ankara ve Kıbrıs için ayrı resmi kaynaklardan canlı veri çeker ve yanıtına kaynak + son kontrol zamanı ekler:

| Araç | Ankara Kampüsü | Kuzey Kıbrıs Kampüsü (NCC) |
| :--- | :--- | :--- |
| `get_cafeteria_menu` | `kafeterya.metu.edu.tr` günlük kahvaltı, öğle, akşam, vejetaryen menü ve aylık PDF | `yemekhane.metuncc.com` canlı günlük öğle/akşam KKK yemekhane menüsü (TR/EN) + kantinler |
| `get_sports_info` | ODTÜ SKSDB Spor & Havuz (`rez.metu.edu.tr`) tesis/randevu rehberi | `ncc.metu.edu.tr` canlı Spor Merkezi çalışma saatleri, ücretler & rehber |
| `get_transport_info` | `ring.metu.edu.tr/ring.json` canlı GPS ring konumları + ring hat rehberi | `ncc.metu.edu.tr` Kalkanlı/Güzelyurt ring, Ercan KİBHAŞ ve feribot ulaşım rehberi |
| `get_mediko_info` | `srm.metu.edu.tr` canlı doktor nöbet/burada listesi (branş ve `on_duty_only` filtresiyle) | `ncc.metu.edu.tr` Mediko muayene saatleri, poliklinik/doktor ve acil telefonları |
| `get_campus_announcements` | `metu.edu.tr/tr/rss.xml` güncel ana site duyuruları | `ncc.metu.edu.tr` güncel kampüs duyuruları ve etkinlikleri |
| `check_parking_rules` | `ihm.metu.edu.tr` taşıt pulu (kahverengi/sarı/mavi/yeşil/misafir) saat & gün bazlı park kontrolü | NCC açık kampüs otopark kuralları |
| `get_official_links` | Giriş gerektirip gerektirmediği işaretli Ankara resmi bağlantıları | Giriş gerektirip gerektirmediği işaretli NCC resmi bağlantıları |

### Ders kataloğu, önkoşullar ve ODTÜ GPA / CGPA hesaplayıcı

| Araç | Açıklama |
| :--- | :--- |
| `lookup_course_catalog` | `catalog.metu.edu.tr` üzerinden hem Ankara (`CENG 213`, `MATH 219`) hem NCC (`CNG 223`, `EEE 281`) derslerinin kredi, AKTS, önkoşul ve içeriğini getirir |
| `get_program_curriculum` | Ankara ve NCC bölümlerinin 8 dönemlik resmi müfredatını (dersler, kredi, AKTS) çeker |
| `get_prerequisite_tree` | Bir dersin tüm önkoşul zincirini özyinelemeli ağaç olarak çıkarır |
| `check_course_eligibility` | Geçtiğin ders listesine göre hedef derse önkoşul uygunluğunu ve eksik dersleri kontrol eder |
| `calculate_gpa` | ODTÜ 4.00 yönetmeliğine göre dönem GPA, tekrar ders (repeat) değiştirmeli CGPA, Honor/High Honor/Probation durumu, YÖK 100'lük karşılığı ve hedef CGPA için gereken ortalama hesabını yapar |

### ODTÜ mail (IMAP ve SMTP)

Kurulumda kaydettiğin ODTÜ kullanıcı adı ve şifresiyle `imap.metu.edu.tr` (993/SSL) ve `smtp.metu.edu.tr` (465/SSL) sunucularına bağlanır.

| Araç | Açıklama |
| :--- | :--- |
| `mail_list_folders` | Posta kutusu klasörlerini listeler |
| `mail_list_messages` | Klasördeki son mailleri listeler, okunmamış veya metin aramasıyla filtreler |
| `mail_read_message` | Bir mailin tam metnini ve ek listesini okundu işaretlemeden getirir |
| `mail_send_email` | ODTÜ hesabından mail gönderir (önce önizleme döner, `confirm=True` ile gönderir) |

Mail göndermeyi kapatmak için `MCP_METU_MAIL_WRITES=0` ayarlayabilirsin.

### ODTÜ yemekhane menüsü

`kafeterya.metu.edu.tr` üzerinden seçilen günün kahvaltı, öğle, akşam ve vejetaryen menüsünü getirir, giriş gerektirmez.

| Araç | Açıklama |
| :--- | :--- |
| `get_cafeteria_menu` | Bugünün, yarının veya verilen bir tarihin (`YYYY-MM-DD`, `DD/MM/YYYY`) yemekhane menüsünü ve aylık menü PDF bağlantısını getirir |

### ODTÜ KKK CET (sınav takvimi ve ders programı)

Kıbrıs Kampüsü için `cet.ncc.metu.edu.tr` sistemine ODTÜ CAS üzerinden giriş yapıp vize/final sınav tarihlerini, saatlerini, dersliklerini ve haftalık programı getirir.

| Araç | Açıklama |
| :--- | :--- |
| `cet_get_exam_schedule` | Tüm vize (`midterm`), final (`final`) veya tüm (`all`) sınavları ders koduna göre filtreleyerek listeler |
| `cet_get_my_exams` | ODTÜClass'taki kayıtlı derslerini otomatik eşleştirip sadece kendi sınav tarihlerini ve dersliklerini getirir |
| `cet_get_student_schedule` | CET üzerindeki kişisel haftalık ders programını getirir |

### ODTÜ SAIS / OIBS (Salt-Okunur + Güvenlik Duvarı)

SAIS araçları **kod seviyesinde sabit bir güvenlik duvarıyla (allowlist + denylist)** yalnızca güvenli okuma ekranlarına bağlanır:

| Araç | Açıklama |
| :--- | :--- |
| `sais_list_departments` | Aktif kampüsündeki (Ankara veya NCC) tüm bölümleri ve dönem kodlarını listeler (Program 64) |
| `sais_list_offered_courses` | Seçilen bölüm ve dönemde açılan tüm dersleri kredi ve AKTS bilgileriyle listeler (Program 64) |
| `sais_get_course_sections` | Bir dersin tüm şubelerini, hocalarını, gün/saatlerini ve dersliklerini getirir (Program 64) |
| `sais_get_transcript` | Öğrencinin SAIS gayriresmi transkriptini (dönemlik dersler, harf notları, GPA/CGPA) okur ve isterse PDF olarak indirir (Program 61 — salt-okunur) |
| `sais_get_course_categories` | Kendi ODTÜ hesabınla MUST, Technical Elective, Non-Technical Elective ve Free Elective ders kategorilerini görüntüler (Program 178) |
| `sais_security_policy` | SAIS güvenlik duvarının izinli ve kalıcı olarak engelli işlemler listesini gösterir |

> [!CAUTION]
> **SAIS Güvenlik Duvarı — Asla Yapılmayan Kritik İşlemler:** `metu-mcp` **asla** kayıt dondurma, kayıt silme/iptal (Program 269), ders ekleme/bırakma/çekilme (Program 60), yatay geçiş/ÇAP/burs başvurusu veya adres/danışman/kişisel bilgi değişikliği **yapmaz**. Bu işlemler [`src/mcp_metu/sais_client.py`](src/mcp_metu/sais_client.py) içinde sabit bir izin listesi (**allowlist**) + yasak listesi (**denylist**) ile kalıcı olarak engellenmiştir ve [`tests/test_sais_client.py`](tests/test_sais_client.py) birim testleriyle doğrulanır. Herhangi bir prompt veya parametre ile devre dışı bırakılamaz.

| Durum | SAIS İşlemi | Davranış |
| :--- | :--- | :--- |
| İzinli (Salt-Okunur) | Açılan dersler, şubeler, hocalar, saatler (`Program 64`) | Okur ve listeler |
| İzinli (Salt-Okunur) | Öğrencinin MUST / Elective ders kategorileri (`Program 178`) | Okur ve listeler |
| **Kalıcı Engelli** | **Kayıt dondurma** (Leave of absence / freeze) | İstek ağa çıkmadan `SaisFirewallError` ile durdurulur |
| **Kalıcı Engelli** | **Kayıt silme / iptal** (`Program 269`) | İstek ağa çıkmadan `SaisFirewallError` ile durdurulur |
| **Kalıcı Engelli** | **Ders ekleme, bırakma, dersten çekilme** (`Program 60`) | İstek ağa çıkmadan `SaisFirewallError` ile durdurulur |
| **Kalıcı Engelli** | **Yatay geçiş, ÇAP/Yandal, burs, belge başvuruları** (`243, 247, 167, 92, 93, 205`) | İstek ağa çıkmadan `SaisFirewallError` ile durdurulur |
| **Kalıcı Engelli** | **Adres, telefon, danışman veya kişisel bilgi değişikliği** (`19, 71`) | İstek ağa çıkmadan `SaisFirewallError` ile durdurulur |

Bu kritik işlemler için doğrudan [student.metu.edu.tr](https://student.metu.edu.tr/) adresini kendin kullanmalısın.

### Ders programı planlayıcı, Kütüphane, OpenMETU ve Derslik Bulucu

| Araç | Açıklama |
| :--- | :--- |
| `plan_conflict_free_schedule` | SAIS Program 64 şubelerinden *"Cuma boş olsun, 09:40 öncesi ders olmasın"* kurallarıyla çakışmasız ders programı kombinasyonları çıkarır |
| `export_deadlines_and_exams_ics` | ODTÜClass ödev/quiz tarihleri + NCC CET sınavlarını tek `.ics` dosyasına döküp Google/Apple Takvim'e aktarır |
| `search_openmetu_theses` | `open.metu.edu.tr` üzerinde alan bazlı arama (`author`, `subject`, `year_from`–`year_to`) + otomatik APA/IEEE/BibTeX kaynakça |
| `get_openmetu_record` | Bir OpenMETU tez/makalesinin tam özetini (**abstract**), yazarlarını, danışmanını, doğrudan **PDF linkini** ve atıflarını getirir |
| `format_academic_citation` | Herhangi bir tez, makale veya kitap için temiz APA, IEEE ve BibTeX atıf formatı üretir |
| `search_library_catalog` | `librarycatalog.metu.edu.tr` (Koha OPAC) üzerinde Ankara ve NCC kütüphane kitaplarını sorgular |
| `get_library_info` | Ankara Merkez ve NCC Kütüphanesi çalışma saatleri, ödünç kuralları ve kampüs dışı VPN/Proxy veritabanı erişim rehberi |
| `find_campus_location` | Ankara (`MM-25`, `BMB-1`, `U3`, `EA-102`) ve Kıbrıs (`TZ-11`, `SZ-20`, `SFL-104`, `R-105`) derslik kodu & bina konumunu ring önerisiyle bulur |

### ODTÜ KKK Intranet Servisleri (Salt-Okunur)

Kıbrıs Kampüsü için `intranet.ncc.metu.edu.tr` servislerine mevcut ODTÜ CAS bilgilerinle salt-okunur erişir (kayıt sildirme/form gönderme sayfaları güvenlik duvarıyla kalıcı engellidir):

| Araç | Açıklama |
| :--- | :--- |
| `ncc_intranet_list_services` | Libcal oda rezervasyonu, Telefon Rehberi, Yurtlar, Teknik Hizmetler, Yaz Stajı, Sinerji, BAP, Bilişim/VPN SSS ve tüm PDF el kitapçıklarını listeler |
| `ncc_intranet_get_page` | İzinli Intranet sayfalarını (`profile`, `dorms`, `it_faq`, `vpn_faq`, `student_forms`, `technical_services`, `health_safety`, `tabldot`, `alakart`, `calendar_table`, `announcements`) okur |
| `ncc_libcal_check_rooms` | ODTÜ KKK Kütüphanesi'ndeki 9 grup çalışma odasının (`L-111`..`L-119`) saatlik doluluk durumunu gösterir |
| `ncc_libcal_reserve_room` | Intranet Libcal üzerinden en az 3 kişilik grup çalışma odası rezervasyonu yapar (önce `confirm=False` önizleme gösterir) |
| `ncc_repair_get_options` | ODTÜ KKK Teknik & Bilişim Arıza Talep Formu'ndaki güncel kategorileri ve kampüs binalarını/yurtlarını listeler |
| `ncc_submit_repair_request` | `portal.ncc.metu.edu.tr` üzerinden arıza/bakım talep formu doldurup gönderir (önce `confirm=False` önizleme gösterir, açık onayınla gönderir; `MCP_METU_INTRANET_WRITES=0` ile kapatılabilir) |
| `check_for_updates` | GitHub'da daha yeni bir `metu-mcp` sürümü olup olmadığını kontrol eder |

### Akademisyenler ve Asistanlar İçin (Ankara & Kıbrıs)

| Araç / Prompt | Açıklama |
| :--- | :--- |
| `faculty_get_proctoring_schedule` | CET sınav tablolarında ismine göre tüm vize/final gözetmenlik görevlerini bulur ve isteğe bağlı `.ics` takvimine aktarır |
| `faculty_get_calendar_deadlines` | Ankara (ÖİDB) veya NCC akademik takviminden not giriş, danışman onay, mazeret/bütünleme ve anket son tarihlerini filtreler (`.ics` destekli) |
| `faculty_search_avesis` | `avesis.metu.edu.tr` üzerinde akademisyen profili, araştırma alanı ve yayın arar |
| `faculty_course_teaching_overview` | ODTÜClass dersindeki ödevleri, quizleri, forumları ve son öğrenci tartışmalarını eğitmen/asistan özetinde toplar |
| `faculty_worksheet_draft` *(Prompt)* | Ders slaytlarından öğrenciler için **Unslop minimal A4** alıştırma/ödev/quiz kağıdı + ayrı eğitmen çözüm anahtarı taslağı üretir |

### Çalışma kitabı & PDF tasarım ilkeleri (Unslop / Minimal)

Ders notlarından ve önerilen sorulardan A4 baskıya ve tablete uygun çalışma PDF'leri üretmek için sunucuda yerleşik `course_study_workbook` prompt'u, `metu://templates/study-workbook-style` kaynağı ve [`skills/metu-study-guide/SKILL.md`](skills/metu-study-guide/SKILL.md) skill dosyası bulunur. Üretilen tüm PDF'ler şu tasarım ilkelerine bağlı kalır:

- **Unslop ve minimal görsel dil:** Temiz beyaz kağıt zemini, ince nötr çerçeveler (`1px` hairline), tek vurgu rengi, dengeli boşluklar ve hizalı sayılar (`tabular-nums`). Mor gradyanlar, neon/glow gölgeler, dekoratif şekiller, emoji başlıkları ve yapay zeka şablon süslemeleri kullanılmaz.
- **Baskı ve el yazısı odaklı A4 düzen:**
  - **Sayfa 1 (`BÖLÜM 0` / `ÖZET SAYFASI`):** Konuyu sıfırdan toparlayan kompakt konu kartları, karşılaştırma tabloları, formül şeritleri ve kritik sınav tuzakları.
  - **Sonraki sayfalar (`ÇALIŞMA KİTABI`):** Dersin yapısına göre sayfa başına 6'lı (`2x3`) karışık soru kartları ya da devre/şema içeren derslerde sayfa başına 3 tam genişlikte soru; her soruda ipucu/mantık bandı, Orijinal + Türkçe soru metni, elle çözmeye uygun kesikli **ÇÖZÜM ALANI** ve sayfa altında o sayfanın cevap anahtarı.
- **Gerçek dizgi kalitesi:** Tüm matematik ve mühendislik formülleri KaTeX ile basılır; kitaptan alınan devre veya diyagram görselleri kenar artığı bırakmadan temiz kırpılır; hiçbir kart sayfa ortasında bölünmez veya taşmaz.

## Kurulum (3 dakikada, sıfırdan)

Daha önce hiç terminal kullanmadıysan bile aşağıdaki 4 adımı sırayla kopyala-yapıştır yapman yeterli.

### Adım 1: Gerekli tek aracı (`uv`) kur
- **Windows:** Başlat menüsüne **PowerShell** yazıp aç, şu komutu yapıştırıp Enter'a bas (sonra pencereyi kapatıp tekrar aç):
  ```powershell
  winget install astral-sh.uv
  ```
- **macOS / Linux:** Terminal'i aç, şu komutu yapıştırıp Enter'a bas:
  ```bash
  curl -LsSf https://astral.sh/uv/install.sh | sh
  ```

### Adım 2: Projeyi indir ve hazırla
PowerShell / Terminal'e sırayla yapıştır:
```bash
git clone https://github.com/Hanzademir/mcp-metu.git
cd mcp-metu
uv sync
```

### Adım 3: ODTÜ hesabını ve kampüsünü bağla
```bash
uv run metu-mcp setup
```
Ekranda sırayla **4 basit soru** gelecek:
1. `ODTUClass URL [...]`: Hiçbir şey yazma, direkt **Enter**'a bas.
2. `ODTÜ kullanıcı adı`: `e` ile başlayan kullanıcı kodunu yaz (ör. `e123456`) ve **Enter**'a bas.
3. `ODTÜ şifresi (görünmez)`: Şifreni yaz ve **Enter**'a bas *(yazarken ekranda yıldız bile görünmez, bu normaldir)*.
4. `Hangi ODTÜ kampüsünde okuyorsunuz?`: Ankara için **`1`**, Kuzey Kıbrıs (KKK / NCC) için **`2`** yazıp **Enter**'a bas.

`Bağlantı başarılı!` yazısını gördün mü? Tamamdır! Bu tek kurulum ODTÜClass, ODTÜ Mail, NCC CET ve SAIS (okuma) için yeterlidir.

### Adım 4: Yapay zekana tek komutla bağla (Cursor / Claude / Antigravity)
Kullandığın programa göre şu komutlardan **birini** çalıştır — mevcut ayar dosyanın yedeğini alıp `metu-mcp`'yi otomatik ekler:
```bash
uv run metu-mcp install cursor
uv run metu-mcp install claude
uv run metu-mcp install antigravity
```
Uygulamanı yeniden başlat. Hepsi bu kadar! *(İstersen `uv run metu-mcp config <istemci>` ile ham JSON çıktısını da görebilirsin.)*

**Faydalı kısa komutlar:**
```bash
uv run metu-mcp update          # Yeni sürüme tek komutla geç (şifre/kampüs silinmez!)
uv run metu-mcp doctor          # Bağlantıyı ve yeni sürüm durumunu kontrol et
uv run metu-mcp campus ankara   # Kampüsü Ankara yap
uv run metu-mcp campus ncc      # Kampüsü Kıbrıs (NCC) yap
uv run metu-mcp logout          # Kayıtlı tüm şifre/tokenları sil
```

### Yerel LLM Harness (Ollama, LM Studio, llama.cpp, vLLM, Open WebUI)

Bulut LLM kullanmak istemiyorsan veya kendi bilgisayarındaki herhangi bir yerel (sansürsüz dahil) modeli `metu-mcp` araçlarıyla çalıştırmak istiyorsan yerleşik harness'ı doğrudan kullanabilirsin:

```bash
# Ollama (varsayılan: http://127.0.0.1:11434/v1)
uv run metu-mcp harness --model qwen2.5:7b

# LM Studio (http://127.0.0.1:1234/v1)
uv run metu-mcp harness --base-url http://127.0.0.1:1234/v1 --model local-model

# Tek seferlik soru
uv run metu-mcp harness --model qwen2.5:7b -p "Bu hafta ne sınavım var?"

# Open WebUI / LM Studio / LangGraph / CrewAI için HTTP veya SSE MCP sunucusu
uv run metu-mcp serve --transport streamable-http --host 127.0.0.1 --port 8765
uv run metu-mcp serve --transport sse --host 127.0.0.1 --port 8765

# Kendi özel Python harness'ın için OpenAI uyumlu tüm araç şemalarını (JSON) al
uv run metu-mcp tools-schema
```

> [!NOTE]
> **Yerel/Sansürsüz Model Güvenliği:** Yerel bir model kendi başına `confirm=True` gönderse bile harness yazma araçlarını (`mail_send_email`, `submit_assignment`, `ncc_submit_repair_request` vb.) terminalde açık `[e/H]` onayın olmadan çalıştırmaz. SAIS Güvenlik Duvarı ve `*.metu.edu.tr` alan adı kilidi Python seviyesinde her zaman aktiftir.

### Güncelleme (Baştan kurulum gerekmez!)
Halihazırda `metu-mcp` kullanıyorsan yeni özellikler çıktığında şifreni veya kampüs ayarını tekrar girmen gerekmez. Proje klasöründe tek komutu çalıştırıp yapay zeka uygulamanı yeniden başlatman yeterli:
```bash
uv run metu-mcp update
```
*(Keyring'deki şifren ve `~/.mcp-metu/profile.json` içindeki kampüs tercihin dokunulmadan korunur.)*

## Güvenlik ve gizlilik

ODTÜ şifresini bir programa girerken tereddüt etmek çok normal. `metu-mcp` şu sınırlarla çalışır:

- **Arada sunucu yok:** Program yalnızca senin bilgisayarında çalışır; bize veya 3. bir tarafa veri gitmez.
- **Şifre kasada saklanır:** Kullanıcı adın, şifren ve token'ın düz metin dosyaya yazılmaz; işletim sisteminin kasa sisteminde (Windows Credential Manager, macOS Keychain, Linux Secret Service) tutulur.
- **Alan adı kilidi:** Şifren ve token'ın yalnızca `*.metu.edu.tr` adreslerine ve sadece HTTPS/SSL üzerinden gider (`http_security.py`).
- **Yapay zeka şifreni görmez:** Claude, Cursor veya Antigravity şifreni okumaz; sadece araçları çağırır.
- **SAIS Güvenlik Duvarı:** SAIS tarafı tamamen salt-okunurdur. Kayıt silme, kayıt dondurma, ders ekle-sil/çekilme veya başvuru gönderme kod seviyesinde kalıcı olarak engellidir.
- **Onaylı yazma:** ODTÜClass ödev yükleme, forum cevabı ve mail gönderme araçları önce önizleme gösterir; sen onaylamadan işlem yapılmaz (`MCP_METU_ODTUCLASS_WRITES=0` ve `MCP_METU_MAIL_WRITES=0` ile tamamen kapatılabilir).
- **Tek komutla çıkış:** İstediğin an `uv run metu-mcp logout` çalıştırıp her şeyi kasadan silebilirsin.

## Yasal uyarı ve sorumluluk reddi

Bu yazılım ODTÜ veya ODTÜ BİDB tarafından geliştirilmemiş, onaylanmamış veya desteklenmemiştir. "ODTÜ" ve "METU" adları Orta Doğu Teknik Üniversitesi'nin tescilli markalarıdır ve burada yalnızca uyumluluk belirtmek amacıyla kullanılır.

Yazılım merkezi bir sunucu kullanmaz, kişisel veri toplamaz veya saklamaz. Ancak araçların okuduğu ders ve e-posta içerikleri, kullandığın yapay zeka sağlayıcısına (Anthropic, OpenAI, Google vb.) kendi sohbetin üzerinden iletilir. ODTÜ BİDB Bilişim Kaynakları Kullanım Politikası'na uymak, telifli ders materyallerini yeniden paylaşmamak ve yazılımı kullanmak tamamen kullanıcının kendi sorumluluğundadır. Proje [MIT Lisansı](LICENSE) ile "olduğu gibi" (AS IS) sunulur.

## Geliştirme

```bash
uv sync --extra dev
uv run ruff check .
uv run pytest
```

Depoda `ruff`, `pre-commit` ve Conventional Commits (`commitizen`) kullanılır.
