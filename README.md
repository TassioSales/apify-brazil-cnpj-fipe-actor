# Brazil CNPJ Company, FIPE & Banks Intelligence Scraper

Fast, reliable Apify Python Actor (`apify>=4.0.0`) for **Brazilian B2B Company Enrichment (Consulta CNPJ Receita Federal)**, **FIPE Vehicle Brands**, and **Central Bank COMPE/ISPB Bank Directory** via official public **BrasilAPI** endpoints — zero proxies, zero CAPTCHAs.

## What It Extracts
- **CNPJ Company Enrichment (`cnpjs`):** Legal Name (`razao_social`), Trade Name (`nome_fantasia`), Registration Status (`situacao_cadastral`), Share Capital (`capital_social`), Primary CNAE description, full address (`municipio`, `uf`, `cep`), contact info, and full Partners list (`socios` / QSA count).
- **FIPE Vehicle Brands (`fipeVehicleType`):** Official brand codes and names for `carros`, `motos`, or `caminhoes`.
- **Brazilian Banks Directory (`includeBanks`):** Official COMPE codes, ISPB identifiers, and registered legal bank names (`fullName`).

## Great For
- Lead enrichment & KYB pipelines in **n8n**, **Make**, **Zapier**, or Python.
- Automated vendor/partner onboarding checks (`QSA` & `situacao_cadastral`).
- Automotive pricing integrations & Brazilian fintech directories.

## Local Quickstart & Tests
```bash
pip install -r requirements.txt
python -m src --dry-run
pytest -q
```
