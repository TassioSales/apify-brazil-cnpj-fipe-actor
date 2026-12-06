"""Brazil CNPJ Company, FIPE & Banks Intelligence Scraper via BrasilAPI."""

from __future__ import annotations

import logging
import re
import sys
from datetime import UTC, datetime
from typing import Any

import httpx

try:
    from apify import Actor
except ImportError:  # pragma: no cover
    Actor = None

DEFAULT_CNPJS = ["00000000000191", "33000167000101", "33592510000154"]
VALID_FIPE_TYPES = frozenset({"carros", "motos", "caminhoes"})


def normalize_cnpj(raw: str) -> str:
    """Strip formatting characters and validate that a CNPJ has exactly 14 digits."""
    digits = re.sub(r"\D", "", str(raw or ""))
    return digits if len(digits) == 14 else ""


def format_cnpj_record(raw_data: dict[str, Any], cnpj: str, source_url: str) -> dict[str, Any]:
    """Normalize a BrasilAPI CNPJ JSON response into a flat, analysis-ready record."""
    raw_qsa = raw_data.get("qsa") if isinstance(raw_data.get("qsa"), list) else []
    socios = [
        {
            "nome": str(item.get("nome_socio") or "").strip(),
            "qualificacao": str(item.get("qualificacao_socio") or "").strip(),
            "faixa_etaria": str(item.get("faixa_etaria") or "").strip(),
        }
        for item in raw_qsa
        if isinstance(item, dict)
    ]

    capital = raw_data.get("capital_social")
    try:
        capital_val = float(capital) if capital is not None else 0.0
    except (TypeError, ValueError):
        capital_val = 0.0

    return {
        "record_type": "cnpj",
        "cnpj": str(raw_data.get("cnpj") or cnpj),
        "razao_social": str(raw_data.get("razao_social") or "").strip(),
        "nome_fantasia": str(raw_data.get("nome_fantasia") or "").strip(),
        "situacao_cadastral": str(raw_data.get("descricao_situacao_cadastral") or "").strip(),
        "data_inicio_atividade": str(raw_data.get("data_inicio_atividade") or "").strip(),
        "capital_social": capital_val,
        "porte": str(raw_data.get("porte") or "").strip(),
        "natureza_juridica": str(raw_data.get("natureza_juridica") or "").strip(),
        "cnae_fiscal": raw_data.get("cnae_fiscal"),
        "cnae_fiscal_descricao": str(raw_data.get("cnae_fiscal_descricao") or "").strip(),
        "logradouro": str(raw_data.get("logradouro") or "").strip(),
        "numero": str(raw_data.get("numero") or "").strip(),
        "bairro": str(raw_data.get("bairro") or "").strip(),
        "municipio": str(raw_data.get("municipio") or "").strip(),
        "uf": str(raw_data.get("uf") or "").strip(),
        "cep": str(raw_data.get("cep") or "").strip(),
        "email": str(raw_data.get("email") or "").strip(),
        "telefone": str(raw_data.get("ddd_telefone_1") or "").strip(),
        "qsa_count": len(socios),
        "socios": socios,
        "source_url": source_url,
        "fetched_at_utc": datetime.now(UTC).isoformat(),
    }


async def fetch_cnpj_batch(
    cnpjs: list[str],
    logger: logging.Logger | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    """Fetch Receita Federal company records for a list of CNPJs via BrasilAPI."""
    log = logger or logging.getLogger("BrazilCnpjFipeActor")
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; BrazilCnpjFipeActor/1.0)",
        "Accept": "application/json",
    }
    owns_client = client is None
    http = client or httpx.AsyncClient(headers=headers, timeout=20.0)
    records: list[dict[str, Any]] = []
    seen: set[str] = set()

    try:
        for raw in cnpjs:
            norm = normalize_cnpj(raw)
            if not norm:
                records.append({
                    "record_type": "cnpj_error",
                    "cnpj": str(raw),
                    "error": "Invalid CNPJ format (expected 14 digits)",
                    "fetched_at_utc": datetime.now(UTC).isoformat(),
                })
                continue
            if norm in seen:
                continue
            seen.add(norm)

            url = f"https://brasilapi.com.br/api/cnpj/v1/{norm}"
            try:
                resp = await http.get(url)
                if resp.status_code != 200:
                    log.warning("BrasilAPI HTTP %s for CNPJ %s", resp.status_code, norm)
                    records.append({
                        "record_type": "cnpj_error",
                        "cnpj": norm,
                        "error": f"HTTP {resp.status_code}",
                        "source_url": url,
                        "fetched_at_utc": datetime.now(UTC).isoformat(),
                    })
                    continue
                payload = resp.json()
                if isinstance(payload, dict):
                    records.append(format_cnpj_record(payload, norm, url))
            except (httpx.HTTPError, ValueError) as exc:
                log.warning("Failed fetching CNPJ %s: %s", norm, exc)
                records.append({
                    "record_type": "cnpj_error",
                    "cnpj": norm,
                    "error": str(exc),
                    "source_url": url,
                    "fetched_at_utc": datetime.now(UTC).isoformat(),
                })
    finally:
        if owns_client:
            await http.aclose()

    return records


async def fetch_reference_data(
    fipe_vehicle_type: str = "none",
    include_banks: bool = False,
    max_banks: int = 50,
    logger: logging.Logger | None = None,
    client: httpx.AsyncClient | None = None,
) -> list[dict[str, Any]]:
    """Optionally fetch FIPE vehicle brands and the Brazilian bank directory."""
    log = logger or logging.getLogger("BrazilCnpjFipeActor")
    headers = {
        "User-Agent": "Mozilla/5.0 (compatible; BrazilCnpjFipeActor/1.0)",
        "Accept": "application/json",
    }
    owns_client = client is None
    http = client or httpx.AsyncClient(headers=headers, timeout=20.0)
    results: list[dict[str, Any]] = []
    now_iso = datetime.now(UTC).isoformat()

    try:
        vtype = str(fipe_vehicle_type or "none").strip().lower()
        if vtype in VALID_FIPE_TYPES:
            fipe_url = f"https://brasilapi.com.br/api/fipe/marcas/v1/{vtype}"
            resp = await http.get(fipe_url)
            if resp.status_code == 200 and isinstance(resp.json(), list):
                for brand in resp.json():
                    results.append({
                        "record_type": "fipe_brand",
                        "vehicle_type": vtype,
                        "brand_code": str(brand.get("valor") or ""),
                        "razao_social": str(brand.get("nome") or ""),
                        "source_url": fipe_url,
                        "fetched_at_utc": now_iso,
                    })
            else:
                log.warning("FIPE HTTP %s for %s", resp.status_code, vtype)

        if include_banks:
            banks_url = "https://brasilapi.com.br/api/banks/v1"
            resp = await http.get(banks_url)
            if resp.status_code == 200 and isinstance(resp.json(), list):
                limit = max(1, min(500, int(max_banks)))
                for bank in resp.json()[:limit]:
                    results.append({
                        "record_type": "bank",
                        "ispb": str(bank.get("ispb") or ""),
                        "compe_code": bank.get("code"),
                        "short_name": str(bank.get("name") or "").strip(),
                        "razao_social": str(bank.get("fullName") or "").strip(),
                        "source_url": banks_url,
                        "fetched_at_utc": now_iso,
                    })
            else:
                log.warning("Banks directory HTTP %s", resp.status_code)
    finally:
        if owns_client:
            await http.aclose()

    return results


async def main() -> None:
    """Actor entrypoint supporting Apify runtime and --dry-run local smoke testing."""
    if Actor is None or "--dry-run" in sys.argv:
        logging.basicConfig(level=logging.INFO)
        cnpjs = await fetch_cnpj_batch(DEFAULT_CNPJS)
        print(f"Dry-run fetched {len(cnpjs)} CNPJ records.")
        for item in cnpjs:
            print(f"  - {item.get('cnpj')} | {item.get('razao_social') or item.get('error')}")
        return

    async with Actor:
        inp = await Actor.get_input() or {}
        Actor.log.info("Starting Brazil CNPJ, FIPE & Banks Scraper with input: %s", inp)

        raw_cnpjs = inp.get("cnpjs")
        cnpjs = [str(c) for c in raw_cnpjs] if isinstance(raw_cnpjs, list) else list(DEFAULT_CNPJS)
        fipe_type = str(inp.get("fipeVehicleType") or "none")
        include_banks = bool(inp.get("includeBanks", False))
        max_banks = int(inp.get("maxBanks", 50))

        records = await fetch_cnpj_batch(cnpjs, logger=Actor.log)
        records.extend(
            await fetch_reference_data(
                fipe_vehicle_type=fipe_type,
                include_banks=include_banks,
                max_banks=max_banks,
                logger=Actor.log,
            )
        )
        if records:
            await Actor.push_data(records)
        Actor.log.info("Done! Pushed %d total record(s).", len(records))
