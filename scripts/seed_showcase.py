"""Demo showcase: an AI engineering company + an AI client, with proposals already in every state, so both portals
have data to show. Everything is labelled sample data. Runs the real app code (same API the browser uses).

    uv run alembic upgrade head
    QANTARA_DEMO_PASSWORD=QantaraDemo2026 uv run python -m scripts.seed_showcase
"""
from __future__ import annotations

import json
import os
import sys

from fastapi.testclient import TestClient
from sqlalchemy import select

from app.core.config import get_settings
from app.core.security import hash_password
from app.db.models import Company, HistoricalProject, User
from app.db.session import get_sessionmaker
from app.main import app
from scripts import seed_demo

AI_COMPANY_EMAIL = "ai-company@qantara.local"
AI_CLIENT_EMAIL = "ai-client@qantara.local"

RFPS = {
    "chatbot": ("AI customer-support assistant", """1. Background
Our bank needs an AI customer-support assistant for its website and mobile app, in Arabic and English.
2. Requirements
2.1 The assistant shall use an LLM with retrieval over our help-center articles.
2.2 The system must integrate through an API with our CRM to create support tickets.
2.3 Supervisors should see a dashboard with conversation analytics and escalation rates.
2.4 The solution shall be built in Python and hosted on cloud infrastructure with role-based access.
3. Deliverables
3.1 We expect source code, documentation and training for the support team at handover."""),
    "forecast": ("Sales demand forecasting", """1. Background
Our retail group wants machine learning demand forecasting for 40 branches.
2. Requirements
2.1 The system shall forecast weekly sales per branch and product category using machine learning.
2.2 A data pipeline must load daily sales from our ERP through an API integration.
2.3 Managers should use a forecasting dashboard with CSV export.
2.4 The models shall be built in Python and retrained monthly.
3. Deliverables
3.1 Source code, model documentation and training for the planning team."""),
    "ocr": ("Claims document extraction with AI", """1. Background
Our insurance company receives thousands of claim documents each month.
2. Requirements
2.1 The system shall use computer vision and NLP to read scanned claim forms and extract key fields.
2.2 Extracted data must be sent through an API integration to our claims system.
2.3 Reviewers should see a dashboard of low-confidence extractions for manual checking.
2.4 The solution shall run on cloud infrastructure with an audit log and encryption.
3. Deliverables
3.1 Source code, documentation and training for the claims team."""),
    "store": ("Bilingual online store", """1. Background
Our retail chain needs a bilingual online store with Arabic right-to-left support.
2. Requirements
2.1 The system shall provide a storefront with product search and a shopping cart.
2.2 The system must support card payments through a payment gateway with refunds.
2.3 The platform shall provide a sales dashboard with CSV export for managers.
3. Deliverables
3.1 Source code, documentation and training at handover."""),
}


def ensure_ai_accounts(password: str) -> None:
    db = get_sessionmaker()()
    if db.scalar(select(User.id).where(User.email == AI_COMPANY_EMAIL)):
        db.close()
        return
    company = Company(
        name="Demo AI Engineering Co (sample data)", is_demo=True, available_for_matching=True, country="EG",
        description="DEMO company specialised in AI/ML engineering. Built from data/demo_ai_projects.json. Not a real business.",
        industries=["telecom", "retail", "finance", "healthcare", "education"],
        technologies=["ai-ml", "python", "data-analytics", "api-integration", "cloud", "react", "postgresql", "arabic-rtl"],
        capabilities=["ai-ml", "data-engineering", "web-development", "systems-integration", "dashboards-reporting",
                      "devops-cloud", "security-compliance", "localization"],
        cost_assumptions={})
    db.add(company)
    db.flush()
    raw = json.loads((get_settings().data_dir / "demo_ai_projects.json").read_text(encoding="utf-8"))["projects"]
    for p in raw:
        db.add(HistoricalProject(company_id=company.id, source="demo", use_for_matching=True, **p))
    db.add(User(email=AI_COMPANY_EMAIL, full_name="AI Co manager", role="company", company_id=company.id,
                password_hash=hash_password(password)))
    db.add(User(email=AI_CLIENT_EMAIL, full_name="Mona Hassan", organization="Demo AI Client Org", role="client",
                password_hash=hash_password(password)))
    db.commit()
    db.close()


def login(email: str, password: str) -> TestClient:
    c = TestClient(app)
    c.headers.update({"X-Qantara-CSRF": "1"})
    c.post("/api/v1/auth/login", json={"email": email, "password": password}).raise_for_status()
    return c


def company_id(name_part: str) -> int:
    db = get_sessionmaker()()
    cid = db.scalar(select(Company.id).where(Company.name.contains(name_part)))
    db.close()
    return cid


def post_rfp(client: TestClient, key: str) -> dict:
    title, text = RFPS[key]
    r = client.post("/api/v1/client/projects", data={"title": title, "text": text, "ai_consent": "false"})
    r.raise_for_status()
    return r.json()


def send(client: TestClient, project: dict, ids: list[int]) -> dict[int, int]:
    matched = {m["company_id"] for m in project["matches"]["matches"]}
    ids = [i for i in ids if i in matched]
    subs = client.post(f"/api/v1/client/projects/{project['id']}/submissions", json={"company_ids": ids})
    subs.raise_for_status()
    return {s["company_id"]: s["id"] for s in subs.json()}


def main() -> int:
    password = os.environ.get("QANTARA_DEMO_PASSWORD") or "QantaraDemo2026"
    os.environ["QANTARA_DEMO_PASSWORD"] = password
    seed_demo.main()
    ensure_ai_accounts(password)
    db = get_sessionmaker()()
    ai_client_id = db.scalar(select(User.id).where(User.email == AI_CLIENT_EMAIL))
    from app.db.models import ClientProject
    already = db.scalar(select(ClientProject.id).where(ClientProject.owner_id == ai_client_id))
    db.close()
    if already:
        print("Showcase proposals already exist; nothing to do.")
        return 0

    ai, data_co, commerce = company_id("AI Engineering"), company_id("Data & Booking"), company_id("Commerce")
    aic = login(AI_CLIENT_EMAIL, password)
    aico = login(AI_COMPANY_EMAIL, password)
    dataco = login("demo-company3@qantara.local", password)
    commco = login("demo-company1@qantara.local", password)
    democ = login("demo-client@qantara.local", password)

    # 1) Chatbot: sent to the AI company, left NEW (not opened) so the dashboard shows a new proposal
    send(aic, post_rfp(aic, "chatbot"), [ai])

    # 2) Forecasting: sent to AI company + Data company; both analyse and submit offers -> client can compare
    subs = send(aic, post_rfp(aic, "forecast"), [ai, data_co])
    for co, cid, price, weeks, team in ((aico, ai, 38000, 14, 4), (dataco, data_co, 31000, 18, 3)):
        if cid in subs:
            co.post(f"/api/v1/company/submissions/{subs[cid]}/analyze", json={}).raise_for_status()
            co.post(f"/api/v1/company/submissions/{subs[cid]}/offer", json={
                "price": price, "currency": "USD", "duration_weeks": weeks, "team_size": team,
                "message": "Offer based on our similar past projects. Happy to walk you through the plan."}).raise_for_status()

    # 3) Claims OCR: AI company analysed it, decision pending (Under review, with recommendation)
    subs = send(aic, post_rfp(aic, "ocr"), [ai])
    if ai in subs:
        aico.post(f"/api/v1/company/submissions/{subs[ai]}/analyze", json={}).raise_for_status()

    # 4) Demo client's online store: Commerce Studio reviewing, AI company declined (not a fit)
    subs = send(democ, post_rfp(democ, "store"), [commerce, ai])
    if commerce in subs:
        commco.post(f"/api/v1/company/submissions/{subs[commerce]}/analyze", json={}).raise_for_status()
    if ai in subs:
        aico.post(f"/api/v1/company/submissions/{subs[ai]}/decline", json={"note": "Outside our AI focus."}).raise_for_status()

    print("\nShowcase ready. Password for every account:", password)
    print("  AI company : ai-company@qantara.local")
    print("  AI client  : ai-client@qantara.local")
    print("  Other demo : demo-client@qantara.local, demo-company1..3@qantara.local")
    return 0


if __name__ == "__main__":
    sys.exit(main())
