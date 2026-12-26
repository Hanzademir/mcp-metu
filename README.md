# mcp-metu

ODTÜ (METU) öğrencileri için **Model Context Protocol (MCP)** sunucusu.
ODTÜClass derslerini, ödevlerini, notlarını, duyurularını, forumlarını ve ders materyallerini **Cursor**, **Claude (Desktop / Code)** ve **Antigravity** üzerinden doğrudan sorup inceleyebilirsin.

> **Güvenlik ve Gizlilik:** Tamamen yerel bilgisayarında çalışır. Şifren ve Moodle token'ın yalnızca işletim sisteminin kasa sisteminde (Windows Credential Manager / macOS Keychain / Secret Service) saklanır ve **yalnızca `*.metu.edu.tr` (HTTPS)** adreslerine gönderilir.

---

## Özellikler (v0.1.0 — ODTUClass)

`mcp-metu`, kırılgan HTML kazıma yerine ODTÜClass'ın aktif olan **resmi Moodle Mobile Web Service REST API'sini** kullanır.

| Araç | Ne yapar? |
| :--- | :--- |
| `odtuclass_status` | Bağlantıyı ve giriş yapılan öğrenci bilgisini doğrular |
| `list_courses` | Kayıtlı olduğun tüm ODTÜClass derslerini listeler |
| `get_course_contents` | Bir dersin tüm haftalarını, modüllerini ve indirilebilir dosyalarını getirir |
| `list_assignments` | Tüm derslerdeki (veya tek dersteki) ödevleri son teslim tarihine göre sıralar |
| `get_assignment_status` | Bir ödevin teslim durumu (`submitted`/`draft`/`new`), notu ve hoca yorumunu getirir |
| `get_grades` | Tüm derslerin not özetini veya seçilen dersin ayrıntılı not defterini getirir |
| `list_announcements` | Ders duyurularını (Announcements / News forum) listeler |
| `list_forums`, `get_forum_discussions`, `get_discussion_posts` | Ders forumlarını ve tartışma başlıklarını okur |
| `list_quizzes` | Quiz açılış/kapanış zamanlarını listeler |
| `get_upcoming_events` | Önümüzdeki N günün takvim etkinliklerini getirir |
| `download_and_read_file` | ODTÜClass'tan dosya indirir ve PDF / DOCX / TXT / kod içeriğini okuyup özetlemeye hazır hale getirir |
| `get_week_overview` | **"Bu hafta neyim var?"** — yaklaşan ödevler (teslim durumuyla), quizler ve takvim tek çağrıda |
| `get_digest` | **"Son baktığımdan beri ne değişti?"** — yeni ödevler, yeni duyurular ve değişen notlar |

---

## Kurulum

Gereksinimler: Python 3.11+ ve [`uv`](https://docs.astral.sh/uv/)

```bash
git clone https://github.com/Hanzademir/mcp-metu.git
cd mcp-metu
uv sync
```

### 1. ODTÜClass Girişini Ayarla (Keyring)

```bash
uv run mcp-metu setup
```

Bu komut senden ODTÜClass URL'sini (varsayılan `https://odtuclass2026f.metu.edu.tr`), ODTÜ kullanıcı adını (örn. `e123456`) ve şifreni ister, canlı giriş testi yapar ve token'ı işletim sistemi kasasına kaydeder.

Bağlantıyı istediğin zaman doğrulamak için:

```bash
uv run mcp-metu doctor
```

Kaydedilmiş bilgileri silmek için:

```bash
uv run mcp-metu logout
```

---

## İstemci Entegrasyonu (Cursor, Claude, Antigravity)

Kendi makinen için hazır JSON yapılandırmasını görmek üzere:

```bash
uv run mcp-metu config cursor
uv run mcp-metu config claude
uv run mcp-metu config antigravity
```

Ayrıca [`examples/`](examples/) klasöründe her üç istemci için hazır şablonlar yer alır:

- **Cursor:** `.cursor/mcp.json` veya `~/.cursor/mcp.json`
- **Claude Desktop:** `claude_desktop_config.json` (Claude Code için: `claude mcp add mcp-metu -- uv --directory <REPO_PATH> run mcp-metu serve`)
- **Antigravity:** `~/.gemini/antigravity/mcp_config.json`

> Dönem değiştiğinde `METU_ODTUCLASS_URL` ortam değişkenini (örn. `https://odtuclass2027s.metu.edu.tr`) ayarlayabilir veya `mcp-metu setup` komutunu yeniden çalıştırabilirsin.

---

## Geliştirme

```bash
uv sync --extra dev
uv run ruff check .
uv run pytest
```

Bu depo Conventional Commits (`commitizen`), `ruff` ve `pre-commit` ile sürüm kontrolü kullanır.
