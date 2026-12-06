"""Unit and smoke tests for Brazil CNPJ, FIPE & Banks Actor."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from src.main import (
    fetch_cnpj_batch,
    fetch_reference_data,
    format_cnpj_record,
    normalize_cnpj,
)

ROOT = Path(__file__).resolve().parents[1]


def test_actor_schemas_are_valid_json() -> None:
    actor_cfg = json.loads((ROOT / ".actor" / "actor.json").read_text(encoding="utf-8"))
    out_cfg = json.loads((ROOT / ".actor" / "output_schema.json").read_text(encoding="utf-8"))
    inp_cfg = json.loads((ROOT / ".actor" / "input_schema.json").read_text(encoding="utf-8"))
    ds_cfg = json.loads((ROOT / ".actor" / "dataset_schema.json").read_text(encoding="utf-8"))

    assert actor_cfg["actorSpecification"] == 1
    assert out_cfg["actorOutputSchemaVersion"] == 1
    assert inp_cfg["schemaVersion"] == 1
    assert "overview" in ds_cfg["views"]


def test_normalize_cnpj_strips_formatting() -> None:
    assert normalize_cnpj("00.000.000/0001-91") == "00000000000191"
    assert normalize_cnpj("33000167000101") == "33000167000101"
    assert normalize_cnpj("12345") == ""
    assert normalize_cnpj("") == ""


def test_format_cnpj_record_extracts_qsa_and_capital() -> None:
    sample = {
        "cnpj": "00000000000191",
        "razao_social": "BANCO DO BRASIL SA",
        "nome_fantasia": "BANCO DO BRASIL",
        "descricao_situacao_cadastral": "ATIVA",
        "capital_social": 120000000000,
        "municipio": "BRASILIA",
        "uf": "DF",
        "cnae_fiscal": 6422100,
        "cnae_fiscal_descricao": "Bancos múltiplos, com carteira comercial",
        "qsa": [{"nome_socio": "FULANO", "qualificacao_socio": "Diretor", "faixa_etaria": "41 a 50 anos"}],
    }
    rec = format_cnpj_record(sample, "00000000000191", "https://brasilapi.com.br/api/cnpj/v1/00000000000191")
    assert rec["record_type"] == "cnpj"
    assert rec["razao_social"] == "BANCO DO BRASIL SA"
    assert rec["uf"] == "DF"
    assert rec["capital_social"] == 120000000000.0
    assert rec["qsa_count"] == 1
    assert rec["socios"][0]["nome"] == "FULANO"


@pytest.mark.asyncio
async def test_fetch_cnpj_batch_and_reference_data_mocked() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        if url.endswith("/00000000000191"):
            return httpx.Response(
                200,
                json={"cnpj": "00000000000191", "razao_social": "BANCO DO BRASIL SA", "qsa": []},
            )
        if "/cnpj/v1/" in url:
            return httpx.Response(404, json={"message": "CNPJ not found"})
        if "/fipe/marcas/v1/carros" in url:
            return httpx.Response(200, json=[{"nome": "Fiat", "valor": "21"}])
        if "/banks/v1" in url:
            return httpx.Response(200, json=[{"ispb": "00000000", "code": 1, "name": "BCO DO BRASIL S.A.", "fullName": "Banco do Brasil S.A."}])
        return httpx.Response(500)

    transport = httpx.MockTransport(handler)
    async with httpx.AsyncClient(transport=transport) as client:
        rows = await fetch_cnpj_batch(["00.000.000/0001-91", "00000000000191", "99999999999999", "bad"], client=client)
        refs = await fetch_reference_data(fipe_vehicle_type="carros", include_banks=True, max_banks=5, client=client)

    assert len(rows) == 3  # deduplicated duplicate CNPJ
    assert rows[0]["record_type"] == "cnpj"
    assert rows[1]["record_type"] == "cnpj_error"
    assert rows[2]["error"].startswith("Invalid CNPJ")
    assert len(refs) == 2
    assert refs[0]["record_type"] == "fipe_brand"
    assert refs[1]["record_type"] == "bank"


@pytest.mark.asyncio
async def test_live_brasilapi_smoke() -> None:
    rows = await fetch_cnpj_batch(["00000000000191"])
    assert len(rows) == 1
    assert rows[0]["record_type"] == "cnpj"
    assert "BANCO DO BRASIL" in rows[0]["razao_social"].upper()
