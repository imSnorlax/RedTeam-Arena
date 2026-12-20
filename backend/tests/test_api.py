from datetime import UTC, datetime, timedelta
from uuid import UUID, uuid4

import jwt
import pytest
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import signing_key
from app.models import Assessment, AssessmentScope, User


def workspace(user):
    return "/api/v1/workspaces/" + user["workspaces"][0]["workspace_id"]


def request_body(path="/catalog", method="GET"):
    return {"purpose": "Review approved observations", "method": method,
            "endpoint_url": "https://portal.example.org" + path}


def test_authentication(client, account, storage):
    user, headers, credentials = account()
    assert client.get("/api/v1/me", headers=headers).json() == user
    with Session(storage) as db:
        assert db.get(User, UUID(user["id"])).password_hash.startswith("$2b$")
    bad = dict(credentials, role="owner")
    invalid = client.post("/api/v1/auth/register", json=bad)
    assert invalid.status_code == 422 and credentials["password"] not in invalid.text
    assert client.post("/api/v1/auth/register", json=dict(credentials, email=credentials["email"].upper())).status_code == 409
    assert client.post("/api/v1/auth/login", json=dict(credentials, password="incorrect password")).status_code == 401
    assert client.get("/api/v1/me").status_code == 401
    claims = jwt.decode(headers["Authorization"].split()[1], options={"verify_signature": False})
    for change in ({"exp": 1}, {"aud": "other"}, {"iss": "other"}, {"jti": str(uuid4())}, {"sub": str(uuid4())}):
        token = jwt.encode(claims | change, signing_key(), algorithm="HS256")
        assert client.get("/api/v1/me", headers={"Authorization": "Bearer " + token}).status_code == 401
    assert client.get("/api/v1/me", headers={"Authorization": "Bearer malformed"}).status_code == 401
    assert client.post("/api/v1/auth/logout", headers=headers).status_code == 204
    assert client.get("/api/v1/me", headers=headers).status_code == 401


def test_targets_and_assessment(client, account, target_body, storage):
    user, headers, _ = account()
    root = workspace(user) + "/targets"
    assert client.get(root, headers=headers).json() == {"items": [], "limit": 20, "offset": 0, "total": 0}
    created = client.post(root, headers=headers, json=target_body)
    assert created.status_code == 201, created.text
    item = created.json()
    assert item["owner_id"] == user["id"] and item["base_url"] == "https://portal.example.org"
    assert client.post(root, headers=headers, json=target_body).status_code == 409
    url = root + "/" + item["id"]
    assert client.get(url, headers=headers).json() == item
    assert client.get(root + "?limit=1&offset=1", headers=headers).json()["items"] == []
    assert client.get(root + "?limit=101", headers=headers).status_code == 422
    assert client.get(root + "?offset=9223372036854775808", headers=headers).status_code == 422
    url_assess = url + "/assessments"
    allowed = client.post(url_assess, headers=headers, json=request_body())
    assert allowed.status_code == 201
    assert allowed.json()["scope_id"] == item["authorized_scope"][0]["id"]
    for data in [request_body("/catalog/private"), request_body("/catalog/"), request_body(method="POST"),
                 request_body() | {"endpoint_url": "https://portal.example.org:8443/catalog"},
                 request_body() | {"endpoint_url": "http://portal.example.org/catalog"},
                 request_body() | {"endpoint_url": "https://other.example.org/catalog"}]:
        assert client.post(url_assess, headers=headers, json=data).status_code == 403
    for path in ("/%63atalog", "/x/../catalog", "/catalog?", "/catalog?q=1", "/catalog#", "//catalog", "/./catalog"):
        assert client.post(url_assess, headers=headers, json=request_body(path)).status_code == 422
    changed = dict(target_body, base_url="https://other.example.org")
    assert client.put(url, headers=headers, json=changed).status_code == 409
    assert client.put(url, headers=headers, json=target_body | {"status": "suspended"}).status_code == 200
    assert client.post(url_assess, headers=headers, json=request_body()).status_code == 403
    target_body["authorized_scope"]["endpoints"][0]["path"] = "/news"
    replacement = client.put(url, headers=headers, json=target_body)
    assert replacement.status_code == 200
    assert client.post(url_assess, headers=headers, json=request_body()).status_code == 403
    assert client.post(url_assess, headers=headers, json=request_body("/news")).status_code == 201
    assert client.delete(url, headers=headers).status_code == 204
    assert client.get(url, headers=headers).status_code == 404
    assert client.get(root, headers=headers).json()["total"] == 0
    assert client.post(url_assess, headers=headers, json=request_body("/news")).status_code == 404
    with Session(storage) as db:
        scopes = select(AssessmentScope.id).where(AssessmentScope.target_id == UUID(item["id"]))
        assert db.scalar(select(func.count(Assessment.id)).where(Assessment.scope_id.in_(scopes))) == 2
        assert db.get(AssessmentScope, UUID(allowed.json()["scope_id"])).revoked_at is not None


def test_workspace_permissions(client, account, target_body):
    owner, owner_headers, _ = account()
    guest, guest_headers, _ = account()
    root = workspace(owner) + "/targets"
    item = client.post(root, headers=owner_headers, json=target_body).json()
    url = root + "/" + item["id"]
    assert client.get(url, headers=guest_headers).status_code == 404
    assert client.get(workspace(guest) + "/targets/" + item["id"], headers=guest_headers).status_code == 404
    grant = workspace(owner) + "/members/" + guest["id"]
    assert client.put(grant, headers=owner_headers, json={"role": "viewer"}).status_code == 204
    assert client.get(url, headers=guest_headers).status_code == 200
    assert client.put(grant, headers=guest_headers, json={"role": "analyst"}).status_code == 403
    assert client.post(root, headers=guest_headers, json=target_body).status_code == 403
    assert client.delete(url, headers=guest_headers).status_code == 403
    assert client.post(url + "/assessments", headers=guest_headers, json=request_body()).status_code == 403
    assert client.put(grant, headers=owner_headers, json={"role": "analyst"}).status_code == 204
    assert client.post(url + "/assessments", headers=guest_headers, json=request_body()).status_code == 201
    assert client.put(workspace(owner) + "/members/" + owner["id"], headers=owner_headers, json={"role": "viewer"}).status_code == 409
    assert client.delete(grant, headers=owner_headers).status_code == 204
    assert client.get(url, headers=guest_headers).status_code == 404


def test_authorization_window(client, account, target_body, storage):
    user, headers, _ = account()
    root = workspace(user) + "/targets"
    future = datetime.now(UTC) + timedelta(hours=1)
    scope = target_body["authorized_scope"]
    scope["valid_from"] = future.isoformat()
    item = client.post(root, headers=headers, json=target_body).json()
    url = root + "/" + item["id"] + "/assessments"
    assert client.post(url, headers=headers, json=request_body()).status_code == 403
    with Session(storage) as db:
        rule = db.get(AssessmentScope, UUID(item["authorized_scope"][0]["id"]))
        rule.valid_from = future - timedelta(days=2)
        rule.valid_until = future - timedelta(days=1)
        db.commit()
    assert client.post(url, headers=headers, json=request_body()).status_code == 403
    scope["valid_until"] = scope["valid_from"]
    assert client.post(root, headers=headers, json=target_body).status_code == 422


def test_openapi_and_docs(client):
    assert client.get("/docs").status_code == client.get("/redoc").status_code == 200
    assert client.get("/docs/oauth2-redirect").status_code == 200
    spec = client.get("/openapi.json").json()
    assert len([verb for path in spec["paths"].values() for verb in path]) == 39
    assert "/api/v1/workspaces/{workspace_id}/audit" in spec["paths"]
    assert spec["paths"]["/api/v1/me"]["get"]["security"]


@pytest.mark.parametrize("url", [
    "https://user@portal.example.org", "https://portal.example.org/foo", "file://host",
    "https://portal.example.org:0", "https://portal.example.org:", "https://127.1",
    "https://[::1]suffix", "https://host/%2f", "https://host?#", "https://host\\other",
    "https://exa mple.org", "https://example.org\n", "https://example.org.", "https://*.example.org",
])
def test_invalid_origins(url, target_body):
    from app.schemas.contracts import TargetInput
    from pydantic import ValidationError
    with pytest.raises(ValidationError):
        TargetInput.model_validate(target_body | {"base_url": url})


def test_zap_parser_normalizes_recommendation_owasp_and_invalid_shapes():
    import json
    from fastapi import HTTPException
    from pydantic import ValidationError
    from app.services.findings import parse_report
    from app.schemas.phase6 import ValidationInput
    row={"site":[{"alerts":[{"pluginid":"12","alert":"Header", "riskdesc":"High",
        "solution":"Configure the response header", "cweid":"693",
        "tags":{"OWASP_2021_A05":"Security Misconfiguration"},
        "instances":[{"uri":"https://portal.example.org/catalog"}]}]}]}
    parsed=parse_report("report.json",json.dumps(row).encode())[0]
    assert parsed["severity"]=="high" and parsed["cwe"]=="CWE-693"
    assert parsed["owasp_category"]=="OWASP A05"
    assert parsed["remediation_recommendation"]=="Configure the response header"
    with pytest.raises(HTTPException) as invalid:
        parse_report("report.json",json.dumps({"site":[{"alerts":[{"riskdesc":"High","instances":"not-a-list"}]}]}).encode())
    assert invalid.value.status_code==400
    with pytest.raises(ValidationError):
        ValidationInput(expected="expected",observed="observed",evidence="  ",verdict="pass")


def test_input_limits_and_duplicate_scope(client, account, target_body):
    user, headers, _ = account()
    root = workspace(user) + "/targets"
    scope = target_body["authorized_scope"]
    for invalid in ({"endpoints": []}, {"endpoints": scope["endpoints"] * 2},
                    {"endpoints": [{"method": "GET", "path": "/*"}]},
                    {"valid_until": "2099-01-01T00:00:00"}):
        assert client.post(root, headers=headers, json=target_body | {"authorized_scope": scope | invalid}).status_code == 422
    for extra in ({"name": " "}, {"owner_id": user["id"]}, {"description": "bad\x00text"}):
        assert client.post(root, headers=headers, json=target_body | extra).status_code == 422
    assert client.get(root, headers=headers).json()["total"] == 0
    for password in ("short", "🌐" * 19):
        r = client.post("/api/v1/auth/register", json={"email": "student@example.org", "password": password})
        assert r.status_code == 422 and password not in r.text


def test_auth_rate_limit(client):
    # Invalid bodies still consume attempts, without doing expensive password work.
    for _ in range(20):
        assert client.post("/api/v1/auth/login", json={}).status_code == 422
    assert client.post("/api/v1/auth/login", json={}).status_code == 429


def test_assessment_audit_and_foreign_key(storage, client, account, target_body):
    from sqlalchemy.exc import IntegrityError
    from app.models import AuditEvent
    user, headers, _ = account()
    root = workspace(user) + "/targets"
    target = client.post(root, headers=headers, json=target_body).json()
    r = client.post(root + "/" + target["id"] + "/assessments", headers=headers, json=request_body())
    assert r.status_code == 201
    with Session(storage) as db:
        actions = set(db.scalars(select(AuditEvent.action).where(AuditEvent.actor_id == UUID(user["id"]))))
        assert actions == {"workspace.created", "target.created", "target.scope.updated", "assessment.created"}
        db.add(Assessment(scope_id=uuid4(), created_by=UUID(user["id"]), purpose="Unlinked"))
        with pytest.raises(IntegrityError):
            db.commit()


def test_assessment_history_and_closure(client, account, target_body, storage):
    from app.models import AuditEvent

    owner, headers, _ = account()
    colleague, guest_headers, _ = account()
    root = workspace(owner)
    register = root + "/targets"
    created = client.post(register, headers=headers, json=target_body)
    assert created.status_code == 201
    target = register + "/" + created.json()["id"]
    opened = client.post(target + "/assessments", headers=headers, json=request_body())
    assert opened.status_code == 201
    record = opened.json()
    url = root + "/assessments/" + record["id"]
    assert record["closed_at"] is None and record["closed_by"] is None
    assert record["scope"]["origin"] == "https://portal.example.org"
    assert record["scope"]["path"] == "/catalog"
    assert record["scope"]["authorization_ref"] == "Course approval 17"
    assert client.get(url, headers=headers).json() == record

    other_root = workspace(colleague) + "/assessments"
    assert client.get(other_root, headers=guest_headers).json()["items"] == []
    assert client.get(other_root + "/" + record["id"], headers=guest_headers).status_code == 404
    assert client.put(other_root + "/" + record["id"] + "/closure", headers=guest_headers).status_code == 404
    assert client.get(root + "/assessments", headers=guest_headers).status_code == 404

    membership = root + "/members/" + colleague["id"]
    assert client.put(membership, headers=headers, json={"role": "viewer"}).status_code == 204
    assert client.get(url, headers=guest_headers).status_code == 200
    assert client.put(url + "/closure", headers=guest_headers).status_code == 403
    assert client.delete(target, headers=headers).status_code == 204
    history = client.get(root + "/assessments?limit=1", headers=guest_headers).json()
    assert history["total"] == 1
    assert history["items"][0]["scope_id"] == record["scope_id"]
    assert history["items"][0]["scope"]["revoked_at"] is not None
    assert client.get(root + "/assessments?offset=1", headers=headers).json()["items"] == []
    assert client.get(root + "/assessments?limit=0", headers=headers).status_code == 422

    assert client.put(membership, headers=headers, json={"role": "analyst"}).status_code == 204
    closed = client.put(url + "/closure", headers=guest_headers)
    assert closed.status_code == 200
    assert closed.json()["closed_by"] == colleague["id"] and closed.json()["closed_at"]
    assert client.put(url + "/closure", headers=headers).json() == closed.json()
    assert client.get(url, headers=headers).json() == closed.json()
    with Session(storage) as db:
        count = db.scalar(select(func.count(AuditEvent.id)).where(
            AuditEvent.entity_id == UUID(record["id"]), AuditEvent.action == "assessment.closed"))
        assert count == 1


def test_zap_import_dedup_scope_review(client, account, target_body):
    user, headers, _ = account()
    root = workspace(user) + "/targets"
    target = client.post(root, headers=headers, json=target_body).json()
    opened = client.post(root + "/" + target["id"] + "/assessments", headers=headers, json=request_body())
    aid = opened.json()["id"]
    url = workspace(user) + f"/assessments/{aid}"
    report = {"site":[{"alerts":[{"pluginid":"10001","alert":"Missing header","desc":"Header is absent","riskdesc":"High","cvss":"7.5","cweid":"693","solution":"Set the required response header","tags":{"OWASP_2021_A05":"Misconfiguration"},"instances":[{"uri":"https://portal.example.org/catalog"},{"uri":"https://portal.example.org/admin"}]}]}]}
    import json
    first=client.post(url+"/findings/import-zap",headers=headers,files={"report":("zap.json",json.dumps(report),"application/json")})
    assert first.status_code==200,first.text
    data=first.json();assert data["created"]==1 and data["skipped_out_of_scope"]==1
    finding=data["findings"][0]
    assert finding["severity"]=="high" and finding["cvss_score"]==7.5 and finding["cwe"]=="CWE-693"
    assert finding["owasp_category"]=="OWASP A05" and finding["remediation_recommendation"]=="Set the required response header"
    again=client.post(url+"/findings/import-zap",headers=headers,files={"report":("zap.json",json.dumps(report),"application/json")})
    assert again.json()["created"]==0 and again.json()["duplicates"]==1
    assert again.json()["skipped_out_of_scope"]==1
    assert len(client.get(url+"/findings",headers=headers).json())==1
    review=client.patch(url+"/findings/"+finding["id"],headers=headers,json={"verification_status":"confirmed","remediation_status":"in_remediation"})
    assert review.status_code==200 and review.json()["verification_status"]=="confirmed"
    xml=b'<OWASPZAPReport><site><alerts><alertitem><pluginid>12</pluginid><name>Test XML</name><desc>XML description</desc><riskdesc>Low (Medium)</riskdesc><cweid>79</cweid><instances><instance><uri>https://portal.example.org/catalog</uri></instance></instances></alertitem></alerts></site></OWASPZAPReport>'
    parsed=client.post(url+"/findings/import-zap",headers=headers,files={"report":("zap.xml",xml,"application/xml")})
    assert parsed.status_code==200 and parsed.json()["created"]==1
    xml_finding=next(f for f in parsed.json()["findings"] if f["title"]=="Test XML")
    assert xml_finding["cwe"]=="CWE-79"
    bad=client.post(url+"/findings/import-zap",headers=headers,files={"report":("zap.json",b'{bad',"application/json")})
    assert bad.status_code==400


def test_phase6_validation_comparison_reports_and_analytics(client, account, target_body):
    import json
    user, headers, _ = account()
    root = workspace(user)
    lab_target = target_body | {"base_url": "http://127.0.0.1:8765"}
    target = client.post(root + "/targets", headers=headers, json=lab_target).json()

    def assessment(purpose):
        response = client.post(root + f"/targets/{target['id']}/assessments", headers=headers,
                               json=request_body() | {"purpose": purpose, "endpoint_url": "http://127.0.0.1:8765/catalog"})
        assert response.status_code == 201, response.text
        return response.json()["id"]

    original = assessment("Original training assessment")
    findings_url = root + f"/assessments/{original}/findings"
    report = {"site": [{"alerts": [
        {"pluginid": "10001", "alert": "Missing header", "desc": "Header absent & unsafe",
         "riskdesc": "High", "cvss": "7.5", "cweid": "693",
         "instances": [{"uri": "http://127.0.0.1:8765/catalog"}]},
        {"pluginid": "10002", "alert": "Cookie attribute", "desc": "Cookie lacks flag",
         "riskdesc": "Medium", "instances": [{"uri": "http://127.0.0.1:8765/catalog"}]},
    ]}]}
    imported = client.post(findings_url + "/import-zap", headers=headers,
                          files={"report": ("zap.json", json.dumps(report), "application/json")})
    assert imported.status_code == 200, imported.text
    first, second = imported.json()["findings"]
    assert first["evidence"] and "OWASP ZAP" in first["evidence"][0]["source"]
    validation_url = root + f"/assessments/{original}/findings/{first['id']}/validations"
    validation = {"expected": "Header present", "observed": "Header present", "evidence": "GET /catalog response contains X-Content-Type-Options: nosniff", "verdict": "pass"}
    assert client.post(validation_url, headers=headers, json=validation | {"evidence": ""}).status_code == 422
    assert client.post(validation_url, headers=headers, json=validation).status_code == 200
    assert client.get(validation_url, headers=headers).json()[0]["evidence"] == validation["evidence"]
    patch_url = findings_url + f"/{first['id']}"
    assert client.patch(patch_url, headers=headers, json={"verification_status": "fixed", "remediation_status": "fixed"}).status_code == 422

    subsequent = assessment("Subsequent training assessment")
    later_report = {"site": [{"alerts": [
        {"pluginid": "10001", "alert": "Missing header", "desc": "Header absent & unsafe",
         "riskdesc": "High", "cvss": "7.5", "cweid": "693",
         "instances": [{"uri": "http://127.0.0.1:8765/catalog"}]},
        {"pluginid": "10003", "alert": "New issue", "desc": "New training issue",
         "riskdesc": "Low", "instances": [{"uri": "http://127.0.0.1:8765/catalog"}]},
    ]}]}
    later = client.post(root + f"/assessments/{subsequent}/findings/import-zap", headers=headers,
                        files={"report": ("zap.json", json.dumps(later_report), "application/json")})
    assert later.status_code == 200, later.text
    compared = client.post(root + "/assessments/compare", headers=headers,
                           json={"original_assessment_id": original, "subsequent_assessment_id": subsequent})
    assert compared.status_code == 200, compared.text
    categories = compared.json()
    assert [x["title"] for x in categories["reopened"]] == ["Missing header"]
    assert [x["title"] for x in categories["not_observed"]] == ["Cookie attribute"]
    assert [x["title"] for x in categories["newly_discovered"]] == ["New issue"]

    analytics = client.get(root + "/analytics", headers=headers)
    assert analytics.status_code == 200 and analytics.json()["assessment_history"]
    generated = client.get(root + f"/assessments/{original}/report.pdf", headers=headers)
    assert generated.status_code == 200 and generated.headers["content-type"] == "application/pdf"
    assert generated.content.startswith(b"%PDF")
    editions = client.get(root + "/reports", headers=headers)
    assert editions.status_code == 200 and len(editions.json()) == 1
    saved = client.get(root + f"/reports/{editions.json()[0]['id']}/download", headers=headers)
    assert saved.status_code == 200 and saved.content == generated.content


def test_phase6_decision_rules_in_sqlite(storage):
    from types import SimpleNamespace
    from fastapi import HTTPException
    from app.models import Membership, Role, Workspace, Target, Vulnerability, RemediationRecord
    from app.schemas.phase6 import ValidationInput
    from app.schemas.contracts import FindingReview
    from app.services.findings import review_finding
    from app.services.phase6 import validate, compare, analytics

    now = datetime.now(UTC)
    with Session(storage, expire_on_commit=False) as db:
        owner = db.scalar(select(Role).where(Role.name == "owner"))
        user = User(email=f"phase6-{uuid4().hex}@example.org", password_hash="$2b$test")
        ws = Workspace(name="phase6 rules")
        db.add_all([user, ws]); db.flush()
        db.add(Membership(workspace_id=ws.id, user_id=user.id, role_id=owner.id))
        target = Target(
            workspace_id=ws.id, owner_id=user.id, name="Training app", base_url="https://portal.example.org",
            description="", environment="training", status="active")
        db.add(target); db.flush()
        scope = AssessmentScope(target_id=target.id, authorized_by=user.id, origin=target.base_url,
            method="GET", path="/catalog", authorization_ref="lab", valid_from=now-timedelta(days=1),
            valid_until=now+timedelta(days=1))
        db.add(scope); db.flush()
        original = Assessment(scope_id=scope.id, created_by=user.id, purpose="original", created_at=now)
        later = Assessment(scope_id=scope.id, created_by=user.id, purpose="later", created_at=now+timedelta(seconds=1))
        db.add_all([original, later]); db.flush()

        def finding(aid, label, fingerprint, remediation="open"):
            row=Vulnerability(assessment_id=aid,title=label,description="recorded evidence",severity="medium",
                cvss_score=None,owasp_category=None,cwe=None,affected_endpoint=target.base_url+"/catalog",
                verification_status="confirmed",remediation_status=remediation,fingerprint=fingerprint,scanner_ref=None)
            db.add(row); db.flush(); return row

        fixed=finding(original.id,"Validated fix","a"*64)
        missing=finding(original.id,"Not observed","b"*64)
        reopened=finding(original.id,"Reopened","c"*64)
        unresolved=finding(original.id,"Unresolved","d"*64)
        finding(later.id,"Reopened","c"*64)
        finding(later.id,"Unresolved","d"*64)
        finding(later.id,"New issue","e"*64)
        db.commit()
        member=SimpleNamespace(user_id=user.id,workspace_id=ws.id)
        body=ValidationInput(expected="header set",observed="header present",evidence="captured response header",verdict="pass")
        with pytest.raises(HTTPException) as outside_workspace:
            validate(db,SimpleNamespace(user_id=user.id,workspace_id=uuid4()),original.id,fixed.id,body)
        assert outside_workspace.value.status_code == 404
        validate(db,member,original.id,fixed.id,body)
        validate(db,member,original.id,reopened.id,body)
        assert fixed.remediation_status == "fixed"
        assert len(db.scalars(select(RemediationRecord).where(RemediationRecord.vulnerability_id==fixed.id)).all()) == 1
        with pytest.raises(HTTPException) as blocked:
            review_finding(db,original.id,missing.id,FindingReview(verification_status="fixed",remediation_status="fixed"))
        assert blocked.value.status_code == 422
        result=compare(db,ws.id,original.id,later.id)
        assert [x["title"] for x in result["fixed"]] == ["Validated fix"]
        assert [x["title"] for x in result["not_observed"]] == ["Not observed"]
        assert [x["title"] for x in result["reopened"]] == ["Reopened"]
        assert [x["title"] for x in result["unresolved"]] == ["Unresolved"]
        assert [x["title"] for x in result["newly_discovered"]] == ["New issue"]
        assert result["fixed"][0]["validation_evidence"] == "captured response header"
        assert analytics(db,ws.id)["assessment_history"]


def test_audit_traceability_and_scoped_delete(client, account, target_body):
    import json
    owner, headers, _ = account()
    outsider, outsider_headers, _ = account()
    root = workspace(owner)
    target = client.post(root + "/targets", headers=headers, json=target_body).json()
    opened = client.post(root + f"/targets/{target['id']}/assessments", headers=headers,
                         json=request_body())
    assert opened.status_code == 201
    aid = opened.json()["id"]
    base = root + f"/assessments/{aid}"
    report = {"site": [{"alerts": [
        {"pluginid": "10001", "alert": "Missing header", "desc": "Header absent",
         "riskdesc": "High", "cweid": "693", "solution": "Set the header",
         "instances": [{"uri": "https://portal.example.org/catalog"}]}]}]}
    imported = client.post(base + "/findings/import-zap", headers=headers,
                           files={"report": ("zap.json", json.dumps(report), "application/json")})
    assert imported.status_code == 200, imported.text
    finding = imported.json()["findings"][0]
    triaged = client.patch(base + "/findings/" + finding["id"], headers=headers,
                           json={"verification_status": "confirmed", "remediation_status": "in_remediation"})
    assert triaged.status_code == 200 and triaged.json()["verification_status"] == "confirmed"
    assert triaged.json()["remediation_status"] == "in_remediation"
    validation_url = base + f"/findings/{finding['id']}/validations"
    validation = {"expected": "Header present", "observed": "Header present",
                  "evidence": "Response contains the required header", "verdict": "pass"}
    assert client.post(validation_url, headers=headers, json=validation).status_code == 200
    assert client.get(root + f"/assessments/{aid}/report.pdf", headers=headers).status_code == 200

    audit = client.get(root + "/audit", headers=headers).json()
    actions = {item["action"] for item in audit["items"]}
    assert {"workspace.created", "target.created", "target.scope.updated", "assessment.created",
            "findings.imported", "finding.reviewed", "validation.recorded",
            "report.published"} <= actions

    foreign_root = workspace(outsider)
    foreign_audit = client.get(foreign_root + "/audit", headers=outsider_headers).json()
    owner_entities = {str(target["id"]), aid, finding["id"]}
    assert all(item["action"] == "workspace.created" for item in foreign_audit["items"])
    assert not any(item["entity_id"] in owner_entities for item in foreign_audit["items"])
    assert client.get(foreign_root + f"/assessments/{aid}", headers=outsider_headers).status_code == 404
    assert client.get(foreign_root + f"/assessments/{aid}/findings", headers=outsider_headers).status_code == 404
    assert client.delete(foreign_root + f"/assessments/{aid}", headers=outsider_headers).status_code == 404
    assert client.patch(foreign_root + f"/assessments/{aid}/findings/{finding['id']}", headers=outsider_headers,
                        json={"verification_status": "confirmed", "remediation_status": "open"}).status_code == 404
    assert len(client.get(root + "/assessments", headers=headers).json()["items"]) == 1

    deleted = client.delete(base, headers=headers)
    assert deleted.status_code == 204
    assert client.get(base, headers=headers).status_code == 404
    assert client.get(base + "/findings", headers=headers).status_code == 404
    assert client.get(root + "/reports", headers=headers).json() == []
    audit_after = client.get(root + "/audit", headers=headers).json()
    assert "assessment.deleted" in {item["action"] for item in audit_after["items"]}
    assert client.get(root + "/audit?limit=0", headers=headers).status_code == 422
