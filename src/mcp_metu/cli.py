"""CLI for metu-mcp: setup, campus selection, doctor, config generation, logout, and MCP server."""

from __future__ import annotations

import argparse
import getpass
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path

from mcp_metu import __version__
from mcp_metu.config import DEFAULT_ODTUCLASS_URL, get_settings
from mcp_metu.credentials import (
    clear_credentials,
    load_credentials,
    normalize_metu_username,
    save_credentials,
)
from mcp_metu.harness import (
    DEFAULT_LOCAL_BASE_URL,
    DEFAULT_LOCAL_MODEL,
    LocalLLMHarness,
    build_openai_tool_schemas,
)
from mcp_metu.http_security import SecurityError, normalize_odtuclass_url
from mcp_metu.moodle_client import ODTUClassClient, ODTUClassError
from mcp_metu.profile import get_campus_profile, save_campus
from mcp_metu.server import mcp as mcp_server
from mcp_metu.server import run_server
from mcp_metu.updater import check_latest_version, run_self_update


def _prompt_campus_choice() -> dict[str, str]:
    """Ask the student which METU campus they attend and save their default preference."""
    current = get_campus_profile()
    default_num = "2" if current["campus"] == "ncc" else "1"
    print("\nHangi ODTÜ kampüsünde okuyorsunuz?")
    print("  1) Ankara Kampüsü")
    print("  2) Kuzey Kıbrıs Kampüsü (KKK / NCC)")
    while True:
        raw = input(f"Seçiminiz [1/2, varsayılan {default_num}]: ").strip() or default_num
        try:
            saved = save_campus(raw)
            print(
                f"  Aktif kampüs : {saved['label_tr']} "
                "(aksi belirtilmedikçe tüm araçlar bu kampüse göre çalışır)"
            )
            return saved
        except ValueError:
            print("Lütfen '1' (Ankara) veya '2' (Kıbrıs / NCC) yazın.")


def _cmd_setup() -> int:
    print(f"metu-mcp v{__version__} — ODTÜ Kurulumu")
    print("Şifreniz yalnızca işletim sisteminin kasa sisteminde (Keyring) saklanır")
    print("ve sadece *.metu.edu.tr adresine gönderilir.\n")

    existing = load_credentials()
    default_url = existing.base_url or DEFAULT_ODTUCLASS_URL
    raw_url = input(f"ODTUClass URL [{default_url}]: ").strip() or default_url
    try:
        base_url = normalize_odtuclass_url(raw_url)
    except SecurityError as exc:
        print(f"Hata: {exc}", file=sys.stderr)
        return 1

    default_user = existing.username or ""
    prompt_user = (
        f"ODTÜ kullanıcı adı (örn. e123456) [{default_user}]: "
        if default_user
        else "ODTÜ kullanıcı adı (örn. e123456): "
    )
    raw_user = input(prompt_user).strip() or default_user
    username = normalize_metu_username(raw_user)
    if not username:
        print("Hata: Kullanıcı adı boş olamaz.", file=sys.stderr)
        return 1

    password = getpass.getpass("ODTÜ şifresi (görünmez): ")
    if not password:
        print("Hata: Şifre boş olamaz.", file=sys.stderr)
        return 1

    print("\nODTUClass bağlantısı test ediliyor...")
    save_credentials(username=username, password=password, base_url=base_url)
    client = ODTUClassClient()
    try:
        token = client.ensure_token()
        info = client.get_site_info()
        print("Bağlantı başarılı!")
        print(f"  Site      : {info.get('sitename')}")
        print(f"  Kullanıcı : {info.get('fullname')} ({info.get('username')})")
        print(f"  Token     : Kaydedildi ({len(token)} karakter)")

        _prompt_campus_choice()

        print("\nŞimdi istemciniz için yapılandırmayı görmek üzere şunu çalıştırabilirsiniz:")
        print("  metu-mcp config cursor")
        print("  metu-mcp config claude")
        print("  metu-mcp config antigravity")
        return 0
    except ODTUClassError as exc:
        print(f"Giriş başarısız: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()


def _cmd_campus(choice: str | None) -> int:
    if choice:
        try:
            saved = save_campus(choice)
        except ValueError as exc:
            print(f"Hata: {exc}", file=sys.stderr)
            return 1
        print(f"Aktif kampüs güncellendi: {saved['label_tr']} ({saved['campus']})")
        return 0

    profile = get_campus_profile()
    print(f"Aktif kampüs : {profile['label_tr']} ({profile['campus']})")
    print(f"Kaynak       : {profile['source']}")
    print("Değiştirmek için: metu-mcp campus ankara  veya  metu-mcp campus ncc")
    return 0


def _cmd_doctor() -> int:
    creds = load_credentials()
    settings = get_settings(base_url_override=creds.base_url)
    profile = get_campus_profile()
    print(f"metu-mcp v{__version__} — Doctor")
    print(f"  Aktif kampüs  : {profile['label_tr']} ({profile['campus']})")
    print(f"  ODTUClass URL : {settings.odtuclass_url}")
    print(f"  Veri klasörü  : {settings.data_dir}")
    print(f"  Kullanıcı     : {creds.username or '(ayarlanmamış)'}")
    print(f"  Token kayıtlı : {'Evet' if creds.token else 'Hayır'}")

    client = ODTUClassClient(credentials=creds, settings=settings)
    try:
        pub = client.get_public_config()
        print(f"  Site adı      : {pub.get('sitename')}")
        print(f"  Web servisleri: {'Açık' if pub.get('enablewebservices') else 'Kapalı'}")
        print(f"  Mobil API     : {'Açık' if pub.get('enablemobilewebservice') else 'Kapalı'}")

        if creds.has_any_auth:
            info = client.get_site_info()
            courses = client.get_courses()
            print(f"  Giriş durumu  : OK ({info.get('fullname')})")
            print(f"  Kayıtlı ders  : {len(courses)}")
        else:
            print("  Giriş durumu  : Kimlik bilgisi yok (`metu-mcp setup` çalıştırın)")

        ver_info = check_latest_version()
        if ver_info.get("update_available"):
            print(
                f"  Güncelleme    : Yeni sürüm var! v{ver_info['latest_version']} "
                "(güncellemek için: `uv run metu-mcp update`)"
            )
        elif ver_info.get("latest_version"):
            print(f"  Sürüm durumu  : Güncel (v{ver_info['current_version']})")
        return 0
    except Exception as exc:
        print(f"  Hata          : {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()


def _cmd_update() -> int:
    print(f"metu-mcp v{__version__} güncelleniyor (şifre ve kampüs ayarlarınız korunur)...")
    res = run_self_update()
    if not res.get("updated"):
        print(f"Güncelleme başarısız: {res.get('error')}", file=sys.stderr)
        return 1
    print(f"Güncelleme tamamlandı: v{res['previous_version']} -> v{res['current_version']}")
    if res.get("git_output"):
        print(f"  Git : {res['git_output']}")
    print(f"  Sonraki adım: {res['next_step']}")
    return 0


def _cmd_logout() -> int:
    clear_credentials()
    print("Kaydedilmiş tüm metu-mcp kimlik bilgileri sistem kasasından silindi.")
    return 0


def _resolve_command_entry() -> dict[str, object]:
    exe = shutil.which("metu-mcp")
    if exe:
        return {"command": exe, "args": ["serve"]}
    return {"command": "uv", "args": ["run", "metu-mcp", "serve"]}


def _client_config_path(client_name: str) -> Path:
    """Resolve the default MCP config file path for Cursor, Claude Desktop, or Antigravity."""
    home = Path.home()
    if client_name == "cursor":
        return home / ".cursor" / "mcp.json"
    if client_name == "antigravity":
        return home / ".gemini" / "antigravity" / "mcp_config.json"
    if client_name == "claude":
        if sys.platform == "win32":
            appdata = Path(os.environ.get("APPDATA") or (home / "AppData" / "Roaming"))
            return appdata / "Claude" / "claude_desktop_config.json"
        if sys.platform == "darwin":
            return (
                home / "Library" / "Application Support" / "Claude" / "claude_desktop_config.json"
            )
        return home / ".config" / "Claude" / "claude_desktop_config.json"
    raise ValueError(f"Unsupported client: {client_name}")


def install_client_config(
    client_name: str,
    *,
    config_path_override: Path | None = None,
) -> dict[str, str]:
    """Automatically merge metu-mcp into Cursor, Claude Desktop, or Antigravity config (with backup)."""
    target = config_path_override or _client_config_path(client_name)
    target.parent.mkdir(parents=True, exist_ok=True)

    backup_path = ""
    data: dict[str, object] = {}
    if target.exists():
        raw = target.read_text(encoding="utf-8").strip()
        if raw:
            loaded = json.loads(raw)
            if isinstance(loaded, dict):
                data = loaded
        stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        bak = target.with_name(f"{target.name}.{stamp}.bak")
        shutil.copy2(target, bak)
        backup_path = str(bak)

    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers
    servers["metu-mcp"] = _resolve_command_entry()

    target.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return {"client": client_name, "config_path": str(target), "backup_path": backup_path}


def _cmd_install(client_name: str) -> int:
    try:
        res = install_client_config(client_name)
    except Exception as exc:
        print(f"Kurulum hatası ({client_name}): {exc}", file=sys.stderr)
        return 1
    print(f"metu-mcp, {client_name} yapılandırmasına otomatik eklendi!")
    print(f"  Dosya : {res['config_path']}")
    if res["backup_path"]:
        print(f"  Yedek : {res['backup_path']}")
    print("Değişikliklerin etkinleşmesi için uygulamanızı yeniden başlatın.")
    return 0


def _cmd_config(client_name: str) -> int:
    entry = _resolve_command_entry()
    payload = {"mcpServers": {"metu-mcp": entry}}

    hints = {
        "cursor": "Cursor -> .cursor/mcp.json veya ~/.cursor/mcp.json",
        "claude": "Claude Desktop -> claude_desktop_config.json (veya Claude Code: `claude mcp add metu-mcp -- metu-mcp serve`)",
        "antigravity": "Antigravity -> ~/.gemini/antigravity/mcp_config.json",
        "cherry": "Cherry Studio -> Settings -> MCP Server -> Add JSON",
        "generic": "Standart MCP İstemcisi (Windsurf, Zed, Cline, Continue vb.)",
    }
    print(f"# {hints.get(client_name, client_name)}")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def _terminal_confirm_write(tool_name: str, args: dict[str, object]) -> bool:
    print(f"\n[GÜVENLİK ONAYI] Yerel model yazma aracını çalıştırmak istiyor: {tool_name}")
    print(json.dumps(args, indent=2, ensure_ascii=False))
    ans = input("Bu işlemi gerçekten çalıştırmak istiyor musunuz? [e/H]: ").strip().lower()
    return ans in {"e", "evet", "y", "yes"}


def _cmd_harness(
    *,
    model: str,
    base_url: str,
    api_key: str | None,
    prompt: str | None,
) -> int:
    harness = LocalLLMHarness(
        mcp_server,
        base_url=base_url,
        model=model,
        api_key=api_key,
        confirm_callback=_terminal_confirm_write,
    )
    try:
        if prompt:
            print(harness.ask(prompt))
            return 0

        print(f"metu-mcp Yerel LLM Harness v{__version__}")
        print(f"  Model    : {harness.model}")
        print(f"  Endpoint : {harness.base_url}")
        print(
            f"  Araçlar  : {len(harness.tools)} metu-mcp aracı yüklendi (SAIS Güvenlik Duvarı aktif)"
        )
        print("Çıkmak için 'exit' veya Ctrl+C yazın.\n")
        while True:
            try:
                user_msg = input("Sen > ").strip()
            except (EOFError, KeyboardInterrupt):
                print()
                break
            if not user_msg:
                continue
            if user_msg.lower() in {"exit", "quit", "q"}:
                break
            try:
                reply = harness.ask(user_msg)
                print(f"\nAsistan > {reply}\n")
            except Exception as exc:
                print(f"\nHata: {exc}\n", file=sys.stderr)
        return 0
    finally:
        harness.close()


def _cmd_tools_schema() -> int:
    schemas = build_openai_tool_schemas(mcp_server)
    print(json.dumps(schemas, indent=2, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="metu-mcp",
        description="metu-mcp: ODTÜ Ankara ve Kuzey Kıbrıs (NCC) MCP sunucusu ve yerel LLM harness aracı.",
    )
    parser.add_argument("--version", action="version", version=f"metu-mcp {__version__}")
    sub = parser.add_subparsers(dest="command")

    serve_parser = sub.add_parser(
        "serve", help="MCP sunucusunu başlat (stdio, sse veya streamable-http)"
    )
    serve_parser.add_argument(
        "--transport",
        choices=["stdio", "sse", "streamable-http"],
        default="stdio",
        help="Taşıma protokolü (yerel LLM / Open WebUI / LM Studio için streamable-http veya sse)",
    )
    serve_parser.add_argument("--host", default="127.0.0.1", help="HTTP/SSE dinleme adresi")
    serve_parser.add_argument("--port", type=int, default=8765, help="HTTP/SSE portu")

    harness_parser = sub.add_parser(
        "harness",
        help="Ollama, LM Studio, llama.cpp veya vLLM gibi yerel (sansürsüz dahil) LLM'leri metu-mcp araçlarıyla çalıştır",
    )
    harness_parser.add_argument(
        "--model", default=DEFAULT_LOCAL_MODEL, help="Yerel model adı (örn. qwen2.5:7b, llama3.1)"
    )
    harness_parser.add_argument(
        "--base-url",
        default=DEFAULT_LOCAL_BASE_URL,
        help="OpenAI-uyumlu yerel API adresi (Ollama: http://127.0.0.1:11434/v1, LM Studio: http://127.0.0.1:1234/v1)",
    )
    harness_parser.add_argument("--api-key", default=None, help="İsteğe bağlı API anahtarı")
    harness_parser.add_argument(
        "-p", "--prompt", default=None, help="Tek seferlik soru çalıştır ve çık"
    )

    sub.add_parser(
        "tools-schema",
        help="Özel yerel LLM harness'ları için OpenAI uyumlu JSON araç şemasını yazdır",
    )
    sub.add_parser("setup", help="ODTÜ hesap bilgilerini ve kampüs tercihini kaydet ve test et")
    sub.add_parser("doctor", help="ODTUClass bağlantısını ve yapılandırmayı doğrula")
    sub.add_parser(
        "update", help="metu-mcp'yi şifre/kampüs ayarlarını koruyarak son sürüme güncelle"
    )
    sub.add_parser("logout", help="Kaydedilmiş kimlik bilgilerini sil")

    campus_parser = sub.add_parser(
        "campus", help="Varsayılan kampüsü görüntüle veya değiştir (ankara / ncc)"
    )
    campus_parser.add_argument(
        "name",
        nargs="?",
        default=None,
        help="Kampüs seçimi: ankara veya ncc (kibris)",
    )

    cfg_parser = sub.add_parser(
        "config",
        help="Cursor, Claude, Antigravity, Cherry Studio veya genel MCP config çıktısı üret",
    )
    cfg_parser.add_argument(
        "client",
        choices=["cursor", "claude", "antigravity", "cherry", "generic"],
        help="Hedef istemci",
    )

    inst_parser = sub.add_parser(
        "install",
        help="Cursor, Claude Desktop veya Antigravity ayar dosyasına metu-mcp'yi otomatik ekle",
    )
    inst_parser.add_argument(
        "client",
        choices=["cursor", "claude", "antigravity"],
        help="Hedef istemci",
    )

    args = parser.parse_args(argv)
    cmd = args.command or "serve"

    if cmd == "serve":
        run_server(
            transport=getattr(args, "transport", "stdio"),
            host=getattr(args, "host", "127.0.0.1"),
            port=getattr(args, "port", 8765),
        )
        return
    if cmd == "harness":
        raise SystemExit(
            _cmd_harness(
                model=args.model,
                base_url=args.base_url,
                api_key=args.api_key,
                prompt=args.prompt,
            )
        )
    if cmd == "tools-schema":
        raise SystemExit(_cmd_tools_schema())
    if cmd == "setup":
        raise SystemExit(_cmd_setup())
    if cmd == "campus":
        raise SystemExit(_cmd_campus(args.name))
    if cmd == "doctor":
        raise SystemExit(_cmd_doctor())
    if cmd == "update":
        raise SystemExit(_cmd_update())
    if cmd == "logout":
        raise SystemExit(_cmd_logout())
    if cmd == "config":
        raise SystemExit(_cmd_config(args.client))
    if cmd == "install":
        raise SystemExit(_cmd_install(args.client))
