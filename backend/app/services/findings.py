import hashlib, json, re
from datetime import UTC, datetime
from urllib.parse import urlsplit
from xml.etree import ElementTree
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from app.models import Assessment, AuditEvent, Evidence, Vulnerability
from app.schemas.contracts import ImportSummary
from app.utils.scope import endpoint

RISK={"informational":"info","info":"info","low":"low","medium":"medium","high":"high","critical":"critical"}

def _text(item,*names,default=""):
    for name in names:
        v=item.get(name)
        if v not in (None,""): return str(v)
    return default

def _risk(value):
    key=value.strip().lower()
    return RISK.get(key)

def _json(content):
    try: doc=json.loads(content)
    except (ValueError,UnicodeDecodeError): raise HTTPException(400,"Invalid ZAP JSON report") from None
    out=[]
    sites=doc.get("site") if isinstance(doc,dict) else None
    if not isinstance(sites,list): raise HTTPException(400,"ZAP JSON report must contain a site list")
    for site in sites:
        if not isinstance(site,dict): continue
        alerts=site.get("alerts",[])
        if not isinstance(alerts,list): raise HTTPException(400,"Invalid ZAP alerts collection")
        for alert in alerts:
            if not isinstance(alert,dict): continue
            risk=_risk(_text(alert,"riskdesc","risk"))
            if not risk: continue
            instances=alert.get("instances") or [{}]
            if not isinstance(instances,list): raise HTTPException(400,"Invalid ZAP alert instances")
            for instance in instances:
                if not isinstance(instance,dict): raise HTTPException(400,"Invalid ZAP alert instance")
                out.append({"title":_text(alert,"alert","name",default="Untitled ZAP alert")[:200],"description":_text(alert,"desc","description")[:5000],"remediation_recommendation":_text(alert,"solution")[:4000],"owasp_category":_owasp(alert),"severity":risk,"cvss_score":_float(alert.get("cvss")),"cwe":_cwe(alert.get("cweid")),"scanner_ref":_text(alert,"pluginid","alertRef")[:100] or None,"url":_text(instance,"uri"),"evidence":_text(instance,"evidence")[:2500]})
    return out

def _xml(content):
    try: root=ElementTree.fromstring(content)
    except (ElementTree.ParseError,UnicodeDecodeError): raise HTTPException(400,"Invalid ZAP XML report") from None
    out=[]
    for alert in root.findall(".//alertitem"):
        def child(name):
            node=alert.find(name);return node.text if node is not None and node.text else ""
        risk=_risk(child("riskdesc").split(" ",1)[0])
        if not risk: continue
        instances=alert.findall("./instances/instance") or [None]
        for instance in instances:
            out.append({"title":child("name")[:200],"description":child("desc")[:5000],"remediation_recommendation":child("solution")[:4000],"owasp_category":_owasp({"owaspid":child("owaspid")}),"severity":risk,"cvss_score":_float(child("cvss")),"cwe":_cwe(child("cweid")),"scanner_ref":child("pluginid")[:100] or None,"url":instance.findtext("uri",default="") if instance is not None else "","evidence":instance.findtext("evidence",default="")[:2500] if instance is not None else ""})
    return out

def _float(v):
    try: n=float(v);return n if 0<=n<=10 else None
    except (TypeError,ValueError): return None

def _cwe(v):
    try: n=int(v);return f"CWE-{n}" if n>0 else None
    except (TypeError,ValueError): return None

def _owasp(item):
    tags=item.get("tags") or {}
    candidates=[_text(item,"owaspid","owasp")]
    if isinstance(tags,dict): candidates.extend(str(key) for key in tags)
    for candidate in candidates:
        match=re.search(r"OWASP(?:_TOP_10)?[_ -]*(?:20\d{2}[_ -]*)?([A-Z]?\d{1,2})",candidate,re.I)
        if match:return "OWASP "+match.group(1).upper()
    return None

def parse_report(filename,content):
    if filename.lower().endswith(".json"): return _json(content)
    if filename.lower().endswith(".xml"): return _xml(content)
    raise HTTPException(415,"Only JSON and XML ZAP reports are supported")

def list_findings(db,assessment_id):
    return db.scalars(select(Vulnerability).where(Vulnerability.assessment_id==assessment_id).order_by(Vulnerability.created_at.desc())).all()

def import_zap_report(db:Session,member,assessment_id,filename,content):
    try: rows=parse_report(filename,content)
    except HTTPException: raise
    assessment=db.scalar(select(Assessment).where(Assessment.id==assessment_id).with_for_update())
    if assessment is None: raise HTTPException(404,"Assessment not found")
    scope=assessment.scope
    now=datetime.now(UTC)
    if assessment.closed_at or scope.revoked_at or scope.valid_from.replace(tzinfo=UTC)>now or scope.valid_until.replace(tzinfo=UTC)<=now:
        raise HTTPException(403,"Assessment authorization is closed, revoked or expired")
    created=updated=duplicates=out_of_scope=0
    for row in rows:
        try: org,path=endpoint(row["url"])
        except ValueError: out_of_scope+=1;continue
        if org!=scope.origin or path!=scope.path:
            out_of_scope+=1;continue
        fingerprint=hashlib.sha256("\0".join((row["title"].casefold(),org,path,row["scanner_ref"] or "")).encode()).hexdigest()
        finding=db.scalar(select(Vulnerability).where(Vulnerability.assessment_id==assessment_id,Vulnerability.fingerprint==fingerprint).with_for_update())
        if finding:
            duplicates+=1
            if finding.severity!=row["severity"] or finding.description!=row["description"] or finding.remediation_recommendation!=row["remediation_recommendation"]:
                finding.severity=row["severity"];finding.description=row["description"];finding.remediation_recommendation=row["remediation_recommendation"];updated+=1
            continue
        finding=Vulnerability(assessment_id=assessment_id,title=row["title"] or "Untitled ZAP alert",description=row["description"],remediation_recommendation=row["remediation_recommendation"],severity=row["severity"],cvss_score=row["cvss_score"],owasp_category=row["owasp_category"],cwe=row["cwe"],affected_endpoint=org+path,verification_status="new",remediation_status="open",fingerprint=fingerprint,scanner_ref=row["scanner_ref"])
        db.add(finding);db.flush()
        excerpt=(f"Source: OWASP ZAP passive report\nEndpoint: {org+path}\nTitle: {finding.title}\nDescription: {finding.description}\nScanner evidence: {row.get('evidence') or 'ZAP did not provide an instance evidence string.'}")[:4000]
        db.add(Evidence(vulnerability_id=finding.id,submitted_by=member.user_id,source="OWASP ZAP passive report",excerpt=excerpt));created+=1
    db.commit()
    db.add(AuditEvent(workspace_id=member.workspace_id, actor_id=member.user_id,
                      entity_id=assessment_id, action="findings.imported"))
    db.commit()
    return {"created":created,"updated":updated,"duplicates":duplicates,"skipped_out_of_scope":out_of_scope,"findings":list_findings(db,assessment_id)}

def review_finding(db,assessment_id,finding_id,body,member=None):
    finding=db.scalar(select(Vulnerability).where(Vulnerability.id==finding_id,Vulnerability.assessment_id==assessment_id).with_for_update())
    if finding is None: raise HTTPException(404,"Finding not found")
    if body.remediation_status == "fixed":
        raise HTTPException(422,"A finding can only be marked fixed by a passing evidence-backed validation")
    finding.verification_status=body.verification_status;finding.remediation_status=body.remediation_status
    if member is not None:
        db.add(AuditEvent(workspace_id=member.workspace_id,actor_id=member.user_id,
                          entity_id=finding.id,action="finding.reviewed"))
    db.commit();db.refresh(finding);return finding

def _legacy_float(v): return _float(v)
