#!/usr/bin/env python3
"""
GuiaAuto Peças — Atualizador automático de preços via API oficial do Mercado Livre.

Usa apenas a biblioteca padrão do Python (sem dependências externas).
Lê `catalogo.json`, consulta cada oferta do Mercado Livre que possua `item_id`
(ex.: MLB3695499807) e atualiza `price`, `status` e `price_updated_at`.

Variáveis de ambiente opcionais (recomendadas no GitHub Secrets):
  - ML_ACCESS_TOKEN: Token Bearer do Mercado Livre DevCenter.
  - ML_CLIENT_ID / ML_CLIENT_SECRET / ML_REFRESH_TOKEN:
    Se informados, o script renova o access_token automaticamente.

Uso:
  python atualizar_precos.py
  python atualizar_precos.py --dry-run
  python atualizar_precos.py --arquivo catalogo.json
"""

from __future__ import annotations

import argparse
import json
import os
import sys
import tempfile
import urllib.error
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path
from typing import Any

API_BASE = "https://api.mercadolibre.com"
TIMEOUT_SECONDS = 15
USER_AGENT = "GuiaAutoPecas-PriceUpdater/1.0"


def now_iso() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat()


def refresh_access_token() -> str | None:
    """Tenta renovar o access_token usando client_id, client_secret e refresh_token."""
    client_id = os.getenv("ML_CLIENT_ID", "").strip()
    client_secret = os.getenv("ML_CLIENT_SECRET", "").strip()
    refresh_token = os.getenv("ML_REFRESH_TOKEN", "").strip()
    if not (client_id and client_secret and refresh_token):
        return None

    payload = urllib.parse.urlencode({
        "grant_type": "refresh_token",
        "client_id": client_id,
        "client_secret": client_secret,
        "refresh_token": refresh_token,
    }).encode("utf-8")

    req = urllib.request.Request(
        f"{API_BASE}/oauth/token",
        data=payload,
        method="POST",
        headers={
            "Accept": "application/json",
            "Content-Type": "application/x-www-form-urlencoded",
            "User-Agent": USER_AGENT,
        },
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            data = json.loads(resp.read().decode("utf-8"))
            token = data.get("access_token")
            if token:
                print("[INFO] Access token renovado com sucesso.")
                return str(token)
    except urllib.error.HTTPError as err:
        body = err.read().decode("utf-8", errors="ignore")
        print(f"[ERRO] Falha ao renovar token (HTTP {err.code}): {body[:200]}", file=sys.stderr)
    except Exception as err:
        print(f"[ERRO] Falha ao renovar token: {err}", file=sys.stderr)
    return None


def get_token() -> str | None:
    token = os.getenv("ML_ACCESS_TOKEN", "").strip()
    if token:
        return token
    return refresh_access_token()


def fetch_ml_item(item_id: str, token: str | None) -> dict[str, Any] | None:
    """Consulta um anúncio MLB na API oficial do Mercado Livre."""
    clean_id = item_id.strip().upper()
    if not clean_id.startswith("MLB"):
        return None

    headers = {
        "Accept": "application/json",
        "User-Agent": USER_AGENT,
    }
    if token:
        headers["Authorization"] = f"Bearer {token}"

    req = urllib.request.Request(
        f"{API_BASE}/items/{urllib.parse.quote(clean_id)}",
        method="GET",
        headers=headers,
    )
    try:
        with urllib.request.urlopen(req, timeout=TIMEOUT_SECONDS) as resp:
            return json.loads(resp.read().decode("utf-8"))
    except urllib.error.HTTPError as err:
        if err.code == 404:
            print(f"[AVISO] {clean_id}: anúncio não encontrado (HTTP 404).")
            return {"status": "not_found"}
        if err.code in (401, 403):
            print(
                f"[AVISO] {clean_id}: acesso negado (HTTP {err.code}). "
                "Configure ML_ACCESS_TOKEN nos Secrets do GitHub.",
                file=sys.stderr,
            )
            return None
        print(f"[AVISO] {clean_id}: erro HTTP {err.code}.", file=sys.stderr)
    except Exception as err:
        print(f"[AVISO] {clean_id}: erro de conexão ({err}).", file=sys.stderr)
    return None


def save_json_atomic(path: Path, data: Any) -> None:
    """Salva o JSON de forma atômica para evitar arquivo corrompido."""
    content = json.dumps(data, ensure_ascii=False, indent=2) + "\n"
    with tempfile.NamedTemporaryFile(
        mode="w",
        encoding="utf-8",
        dir=path.parent,
        delete=False,
        suffix=".tmp",
    ) as tmp:
        tmp.write(content)
        tmp_path = Path(tmp.name)
    tmp_path.replace(path)


def update_catalog(catalog_path: Path, dry_run: bool = False) -> int:
    if not catalog_path.exists():
        print(f"[ERRO] Arquivo não encontrado: {catalog_path}", file=sys.stderr)
        return 1

    catalog = json.loads(catalog_path.read_text(encoding="utf-8"))
    if not isinstance(catalog, list):
        print("[ERRO] catalogo.json precisa ser uma lista JSON de peças.", file=sys.stderr)
        return 1

    token = get_token()
    if not token:
        print(
            "[INFO] Nenhum ML_ACCESS_TOKEN definido; tentando consulta pública. "
            "Se retornar HTTP 401/403, cadastre as credenciais no Mercado Livre DevCenter."
        )

    updated_count = 0
    checked_count = 0
    timestamp = now_iso()

    for part in catalog:
        part_name = part.get("name", part.get("oem", "Peça"))
        for offer in part.get("offers", []):
            if offer.get("marketplace") != "Mercado Livre":
                continue
            item_id = str(offer.get("item_id", "")).strip()
            if not item_id:
                continue

            checked_count += 1
            data = fetch_ml_item(item_id, token)
            if not data:
                continue

            raw_status = str(data.get("status", "unknown")).lower()
            available_qty = data.get("available_quantity")
            new_price = data.get("price")

            changed = False
            if raw_status == "not_found":
                if offer.get("status") != "unavailable":
                    offer["status"] = "unavailable"
                    changed = True
            else:
                effective_status = (
                    "active"
                    if raw_status == "active" and (available_qty is None or available_qty > 0)
                    else "paused"
                )
                if offer.get("status") != effective_status:
                    offer["status"] = effective_status
                    changed = True

                if isinstance(new_price, (int, float)) and new_price > 0:
                    rounded = round(float(new_price), 2)
                    if offer.get("price") != rounded:
                        print(
                            f"[ATUALIZADO] {part_name} ({item_id}): "
                            f"R$ {offer.get('price', 0):.2f} -> R$ {rounded:.2f} [{effective_status}]"
                        )
                        offer["price"] = rounded
                        changed = True
                    else:
                        print(f"[OK] {part_name} ({item_id}): preço mantido em R$ {rounded:.2f} [{effective_status}]")

            if changed:
                offer["price_updated_at"] = timestamp
                updated_count += 1

    print(f"\nResumo: {checked_count} oferta(s) verificada(s), {updated_count} alterada(s).")

    if updated_count > 0 and not dry_run:
        save_json_atomic(catalog_path, catalog)
        print(f"[SALVO] {catalog_path} atualizado.")
    elif dry_run:
        print("[DRY-RUN] Nenhuma alteração foi gravada em disco.")

    return 0


def main() -> int:
    parser = argparse.ArgumentParser(description="Atualiza preços do catalogo.json via API do Mercado Livre.")
    parser.add_argument("--arquivo", default="catalogo.json", help="Caminho do arquivo catalogo.json")
    parser.add_argument("--dry-run", action="store_true", help="Simula a execução sem gravar alterações")
    args = parser.parse_args()
    return update_catalog(Path(args.arquivo), dry_run=args.dry_run)


if __name__ == "__main__":
    raise SystemExit(main())
