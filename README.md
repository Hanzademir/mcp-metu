# mcp-metu

ODTÜ öğrencileri için yerel çalışan bir Model Context Protocol (MCP) sunucusu. ODTÜClass derslerini, ödevlerini, notlarını, duyurularını, ODTÜ akademik takvimini ve ODTÜ e-postalarını Cursor, Claude (Desktop veya Code) ve Antigravity üzerinden doğrudan sorgulayabilir, onay vererek işlem yaptırabilirsin.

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

## Kurulum

Python 3.11+ ve [`uv`](https://docs.astral.sh/uv/) gerekir.

```bash
git clone https://github.com/Hanzademir/mcp-metu.git
cd mcp-metu
uv sync
```

### Giriş bilgilerini kaydetme

```bash
uv run mcp-metu setup
```

Komut senden ODTÜClass adresini (varsayılan `https://odtuclass2026f.metu.edu.tr`), ODTÜ kullanıcı adını (örneğin `e123456`) ve şifreni ister. Girişi canlı olarak doğrular ve token'ı sistem kasasına kaydeder.

Bağlantıyı kontrol etmek veya kayıtlı bilgileri silmek için:

```bash
uv run mcp-metu doctor
uv run mcp-metu logout
```

Dönem değiştiğinde `METU_ODTUCLASS_URL` ortam değişkenini (örneğin `https://odtuclass2027s.metu.edu.tr`) güncelleyebilir ya da `mcp-metu setup` komutunu yeniden çalıştırabilirsin.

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
