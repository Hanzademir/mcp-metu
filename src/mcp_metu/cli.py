"""CLI for mcp-metu: setup, doctor, config generation, logout, and MCP server."""

from __future__ import annotations

import argparse
import getpass
import json
import shutil
import sys

from mcp_metu import __version__
from mcp_metu.config import DEFAULT_ODTUCLASS_URL, get_settings
from mcp_metu.credentials import (
    clear_credentials,
    load_credentials,
    normalize_metu_username,
    save_credentials,
)
from mcp_metu.http_security import SecurityError, normalize_odtuclass_url
from mcp_metu.moodle_client import ODTUClassClient, ODTUClassError
from mcp_metu.server import run_server


def _cmd_setup() -> int:
    print(f"mcp-metu v{__version__} — ODTUClass Kurulumu")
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
        print("\nŞimdi istemciniz için yapılandırmayı görmek üzere şunu çalıştırabilirsiniz:")
        print("  mcp-metu config cursor")
        print("  mcp-metu config claude")
        print("  mcp-metu config antigravity")
        return 0
    except ODTUClassError as exc:
        print(f"Giriş başarısız: {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()


def _cmd_doctor() -> int:
    creds = load_credentials()
    settings = get_settings(base_url_override=creds.base_url)
    print(f"mcp-metu v{__version__} — Doctor")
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
            print("  Giriş durumu  : Kimlik bilgisi yok (`mcp-metu setup` çalıştırın)")
        return 0
    except Exception as exc:
        print(f"  Hata          : {exc}", file=sys.stderr)
        return 1
    finally:
        client.close()


def _cmd_logout() -> int:
    clear_credentials()
    print("Kaydedilmiş tüm mcp-metu kimlik bilgileri sistem kasasından silindi.")
    return 0


def _resolve_command_entry() -> dict[str, object]:
    exe = shutil.which("mcp-metu")
    if exe:
        return {"command": exe, "args": ["serve"]}
    return {"command": "uv", "args": ["run", "mcp-metu", "serve"]}


def _cmd_config(client_name: str) -> int:
    entry = _resolve_command_entry()
    payload = {"mcpServers": {"mcp-metu": entry}}

    hints = {
        "cursor": "Cursor -> .cursor/mcp.json veya ~/.cursor/mcp.json",
        "claude": "Claude Desktop -> claude_desktop_config.json (veya Claude Code: `claude mcp add mcp-metu -- mcp-metu serve`)",
        "antigravity": "Antigravity -> ~/.gemini/antigravity/mcp_config.json",
    }
    print(f"# {hints.get(client_name, client_name)}")
    print(json.dumps(payload, indent=2, ensure_ascii=False))
    return 0


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(
        prog="mcp-metu",
        description="METU (ODTÜ) ODTUClass MCP sunucusu ve CLI aracı.",
    )
    parser.add_argument("--version", action="version", version=f"mcp-metu {__version__}")
    sub = parser.add_subparsers(dest="command")

    sub.add_parser("serve", help="MCP sunucusunu stdio üzerinden başlat (varsayılan)")
    sub.add_parser("setup", help="ODTUClass hesap bilgilerini güvenli şekilde kaydet ve test et")
    sub.add_parser("doctor", help="ODTUClass bağlantısını ve yapılandırmayı doğrula")
    sub.add_parser("logout", help="Kaydedilmiş kimlik bilgilerini sil")

    cfg_parser = sub.add_parser(
        "config", help="Cursor, Claude veya Antigravity MCP config çıktısı üret"
    )
    cfg_parser.add_argument(
        "client",
        choices=["cursor", "claude", "antigravity"],
        help="Hedef istemci",
    )

    args = parser.parse_args(argv)
    cmd = args.command or "serve"

    if cmd == "serve":
        run_server()
        return
    if cmd == "setup":
        raise SystemExit(_cmd_setup())
    if cmd == "doctor":
        raise SystemExit(_cmd_doctor())
    if cmd == "logout":
        raise SystemExit(_cmd_logout())
    if cmd == "config":
        raise SystemExit(_cmd_config(args.client))
