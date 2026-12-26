# mcp-metu

ODTÜ öğrencileri için yerel çalışan, resmi olmayan bir Model Context Protocol (MCP) sunucusu. ODTÜClass derslerini, ödevlerini, notlarını, duyurularını, ODTÜ akademik takvimini, yemekhane menüsünü ve ODTÜ e-postalarını Cursor, Claude (Desktop veya Code) ve Antigravity üzerinden doğrudan sorgulayabilir, onay vererek işlem yaptırabilirsin.

> Bu proje Orta Doğu Teknik Üniversitesi (ODTÜ / METU) veya ODTÜ Bilgi İşlem Daire Başkanlığı (BİDB) ile ilişkili değildir. Bağımsız, açık kaynaklı bir öğrenci projesidir.

![mcp-metu tanıtımı](docs/demo.gif)

[Tam çözünürlüklü tanıtım videosu (MP4)](docs/demo.mp4)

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

### ODTÜ akademik takvim

Resmi ÖİDB (`oidb.metu.edu.tr`) sayfalarından güncel akademik yıl takvimini okur, giriş gerektirmez.

| Araç | Açıklama |
| :--- | :--- |
| `list_academic_calendar_years` | Yayımlanmış akademik yıl takvimlerini listeler (`tr` veya `en`) |
| `get_academic_calendar` | Dönem (`Güz`, `Bahar`, `Yaz`), anahtar kelime (`ekle-bırak`, `final`, `kayıt`) veya yaklaşan tarih filtresiyle takvimi getirir |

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

### Çalışma kitabı şablonu (MCP Prompt ve Resource)

Ders notlarından ve önerilen sorulardan A4 baskıya/tablete uygun çalışma kitabı üretmek için sunucuda yerleşik `course_study_workbook` prompt'u, `metu://templates/study-workbook-style` kaynağı ve [`skills/metu-study-guide/SKILL.md`](skills/metu-study-guide/SKILL.md) skill dosyası bulunur. İlk sayfada sıfırdan konu özeti kartları (`BÖLÜM 0`), sonraki sayfalarda sayfa başına 6 karışık soru, ipucu bandı, çözüm alanı ve sayfa altı cevap anahtarı düzenini uygular.

## Kurulum (adım adım)

Önce bilgisayarında Python 3.11+ ve [`uv`](https://docs.astral.sh/uv/) kurulu olmalı. Windows kullanıyorsan PowerShell'de `winget install astral-sh.uv` komutuyla `uv` kurabilirsin.

1. Terminali (Windows'ta PowerShell, macOS/Linux'ta Terminal) aç ve projeyi indir:

```bash
git clone https://github.com/Hanzademir/mcp-metu.git
cd mcp-metu
uv sync
```

2. ODTÜ hesabını bağlamak için kurulum sihirbazını çalıştır:

```bash
uv run mcp-metu setup
```

Ekranda sırayla üç soru çıkacak:

1. `ODTUClass URL [https://odtuclass2026f.metu.edu.tr]:` çıktığında hiçbir şey yazmadan direkt Enter'a bas. (Farklı bir dönem adresi kullanıyorsan onu yazabilirsin.)
2. `ODTÜ kullanıcı adı (örn. e123456):` çıktığında `e` ile başlayan kullanıcı kodunu yazıp Enter'a bas (`@metu.edu.tr` eklesen de sorun olmaz, program kendisi temizler).
3. `ODTÜ şifresi (görünmez):` çıktığında şifreni yazıp Enter'a bas. Yazarken ekranda yıldız (`*`) bile görünmez ve imleç oynamaz; bu normaldir, şifren yine de okunuyor.

`Bağlantı başarılı!` mesajını gördüğünde kurulum tamamlanmış olur. Bu tek kurulum hem ODTÜClass hem de ODTÜ Mail (`imap.metu.edu.tr` ve `smtp.metu.edu.tr`) için geçerlidir, mail için ayrı bir bilgi girmen gerekmez.

3. Her şeyin çalıştığını istediğin zaman test edebilir, dilersen kayıtlı tüm bilgileri tek komutla silebilirsin:

```bash
uv run mcp-metu doctor
uv run mcp-metu logout
```

Dönem değiştiğinde `METU_ODTUCLASS_URL` ortam değişkenini (örneğin `https://odtuclass2027s.metu.edu.tr`) güncelleyebilir ya da `uv run mcp-metu setup` komutunu yeniden çalıştırabilirsin.

## Güvenlik ve gizlilik

ODTÜ şifresini bir programa girerken tereddüt etmek çok normal. `mcp-metu` şu sınırlarla çalışır:

Arada bize veya üçüncü bir tarafa ait sunucu yoktur. Program yalnızca senin bilgisayarında çalışır.

Kullanıcı adın, şifren ve Moodle token'ın düz metin bir dosyaya yazılmaz; işletim sisteminin kendi şifre kasasında (Windows Credential Manager, macOS Keychain veya Linux Secret Service) saklanır.

Kod seviyesinde alan adı kilidi vardır (`http_security.py` ve `mail_client.py`). Şifren ve token'ın sadece `*.metu.edu.tr` adreslerine ve yalnızca HTTPS/SSL üzerinden gider; başka bir adrese istek atılmaya çalışılırsa işlem hata verip durur.

Kullandığın yapay zeka (Claude, Cursor veya Antigravity) şifreni ya da token'ını görmez. Asistan sadece araçları çağırır; giriş ve API isteklerini yerel sunucu kendi içinde yapar.

Hesabında değişiklik yapan hiçbir araç (ödev yükleme, forum cevabı, mail gönderme) kendiliğinden çalışmaz. İlk çağrıda sadece ne yapacağını gösteren bir önizleme döner; sen onay vermeden işlem yapılmaz. Yazma yetkilerini tamamen kapatmak istersen `MCP_METU_ODTUCLASS_WRITES=0` ve `MCP_METU_MAIL_WRITES=0` ayarlayabilirsin.

Tüm kod açık kaynaklıdır ve bu depoda durur. İstediğin an `uv run mcp-metu logout` çalıştırıp kayıtlı tüm bilgileri kasadan silebilirsin.

## Yasal uyarı ve sorumluluk reddi

Bu yazılım ODTÜ veya ODTÜ BİDB tarafından geliştirilmemiş, onaylanmamış veya desteklenmemiştir. "ODTÜ" ve "METU" adları Orta Doğu Teknik Üniversitesi'nin tescilli markalarıdır ve burada yalnızca uyumluluk belirtmek amacıyla kullanılır.

Yazılım merkezi bir sunucu kullanmaz, kişisel veri toplamaz veya saklamaz. Ancak araçların okuduğu ders ve e-posta içerikleri, kullandığın yapay zeka sağlayıcısına (Anthropic, OpenAI, Google vb.) kendi sohbetin üzerinden iletilir. ODTÜ BİDB Bilişim Kaynakları Kullanım Politikası'na uymak, telifli ders materyallerini yeniden paylaşmamak ve yazılımı kullanmak tamamen kullanıcının kendi sorumluluğundadır. Proje [MIT Lisansı](LICENSE) ile "olduğu gibi" (AS IS) sunulur.

## İstemci ayarları

Kendi bilgisayarındaki tam yolu içeren hazır JSON çıktısını almak için:

```bash
uv run mcp-metu config cursor
uv run mcp-metu config claude
uv run mcp-metu config antigravity
```

Her istemci için şablon dosyalar [`examples/`](examples/) klasöründe duruyor. Cursor için `.cursor/mcp.json` veya `~/.cursor/mcp.json`, Claude Desktop için `claude_desktop_config.json` (Claude Code'da `claude mcp add mcp-metu -- uv --directory <REPO_PATH> run mcp-metu serve`), Antigravity için `~/.gemini/antigravity/mcp_config.json` dosyasına ekleyebilirsin.

## Geliştirme

```bash
uv sync --extra dev
uv run ruff check .
uv run pytest
```

Depoda `ruff`, `pre-commit` ve Conventional Commits (`commitizen`) kullanılır.
