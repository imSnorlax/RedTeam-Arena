from collections import Counter
from io import BytesIO
from uuid import UUID
from fastapi import HTTPException
from sqlalchemy import select,func
from sqlalchemy.orm import Session
from app.models import Assessment,AssessmentScope,AuditEvent,Target,Vulnerability,RemediationRecord,Report
from app.repositories.assessments import workspace_assessments

def findings(db,aid): return db.scalars(select(Vulnerability).where(Vulnerability.assessment_id==aid).order_by(Vulnerability.severity.desc(),Vulnerability.title)).all()
def validate(db,member,aid,fid,body):
 assessment=db.scalar(workspace_assessments(member.workspace_id).where(Assessment.id==aid))
 if not assessment: raise HTTPException(404,"Assessment not found")
 f=db.scalar(select(Vulnerability).where(Vulnerability.id==fid,Vulnerability.assessment_id==aid))
 if not f: raise HTTPException(404,"Finding not found")
 r=RemediationRecord(vulnerability_id=f.id,reviewed_by=member.user_id,verdict=body.verdict,expected=body.expected,observed=body.observed,evidence=body.evidence)
 db.add(r)
 db.add(AuditEvent(workspace_id=member.workspace_id,actor_id=member.user_id,entity_id=f.id,action="validation.recorded"))
 if body.verdict=="pass": f.remediation_status="fixed";f.verification_status="confirmed"
 elif body.verdict=="fail" and f.remediation_status=="fixed": f.remediation_status="open";f.verification_status="reopened"
 elif body.verdict=="fail": f.remediation_status="in_remediation";f.verification_status="confirmed"
 db.commit();return r

def compare(db,workspace,original_id,next_id):
 if original_id==next_id: raise HTTPException(422,"Choose two different assessments")
 a=db.scalar(workspace_assessments(workspace).where(Assessment.id==original_id))
 b=db.scalar(workspace_assessments(workspace).where(Assessment.id==next_id))
 if not a or not b: raise HTTPException(404,"Assessment not found")
 if a.scope.target_id!=b.scope.target_id: raise HTTPException(422,"Assessments must belong to the same target")
 if b.created_at < a.created_at: raise HTTPException(422,"The subsequent assessment must be later than the original")
 old={x.fingerprint:x for x in findings(db,a.id)}; new={x.fingerprint:x for x in findings(db,b.id)}
 out={"original_assessment_id":str(a.id),"subsequent_assessment_id":str(b.id),"fixed":[],"unresolved":[],"newly_discovered":[],"reopened":[],"not_observed":[]}
 def validation_evidence(item):
  return db.scalar(select(RemediationRecord).where(RemediationRecord.vulnerability_id==item.id).order_by(RemediationRecord.created_at.desc()).limit(1))
 for key,item in old.items():
  later=new.get(key)
  if later:
   latest=validation_evidence(item)
   entry={"id":str(later.id),"title":later.title,"severity":later.severity,"evidence":[e.excerpt for e in later.evidence]}
   if latest: entry.update({"validation_verdict":latest.verdict,"validation_evidence":latest.evidence,"validation_date":latest.created_at})
   out["reopened" if item.remediation_status=="fixed" else "unresolved"].append(entry)
  elif item.remediation_status=="fixed" and (validation:=db.scalar(select(RemediationRecord).where(RemediationRecord.vulnerability_id==item.id,RemediationRecord.verdict=="pass",RemediationRecord.evidence!="").order_by(RemediationRecord.created_at.desc()).limit(1))):
   out["fixed"].append({"id":str(item.id),"title":item.title,"severity":item.severity,"validation_evidence":validation.evidence,"validation_date":validation.created_at})
  else:
   entry={"id":str(item.id),"title":item.title,"severity":item.severity}
   latest=validation_evidence(item)
   if latest: entry.update({"validation_verdict":latest.verdict,"validation_evidence":latest.evidence,"validation_date":latest.created_at})
   out["not_observed"].append(entry)
 for key,item in new.items():
  if key not in old: out["newly_discovered"].append({"id":str(item.id),"title":item.title,"severity":item.severity,"evidence":[e.excerpt for e in item.evidence]})
 return out

def analytics(db,workspace):
 rows=db.scalars(select(Vulnerability).join(Assessment,Vulnerability.assessment_id==Assessment.id).join(AssessmentScope,Assessment.scope_id==AssessmentScope.id).join(Target,AssessmentScope.target_id==Target.id).where(Target.workspace_id==workspace)).all()
 assessments=db.scalars(workspace_assessments(workspace).order_by(Assessment.created_at.desc()).limit(100)).all()
 severity=dict(Counter(x.severity for x in rows));owasp=dict(Counter(x.owasp_category or "Unclassified" for x in rows)); endpoints=dict(Counter(x.affected_endpoint or "Unknown" for x in rows).most_common(10))
 fixed=sum(x.remediation_status=="fixed" for x in rows);rate=round(fixed/len(rows)*100,1) if rows else 0
 trends=[]
 for a in assessments:
  fs=findings(db,a.id); trends.append({"assessment_id":str(a.id),"date":a.created_at,"total":len(fs),"severity":dict(Counter(f.severity for f in fs))})
 return {"vulnerability_distribution":severity,"owasp_categories":owasp,"remediation_rate":rate,"assessment_history":trends,"frequently_affected_endpoints":endpoints}

def pdf_report(db,member,aid):
 from html import escape
 from reportlab.lib import colors
 from reportlab.lib.pagesizes import letter
 from reportlab.lib.styles import getSampleStyleSheet
 from reportlab.platypus import SimpleDocTemplate,Paragraph,Spacer,Table,TableStyle,KeepTogether
 a=db.scalar(workspace_assessments(member.workspace_id).where(Assessment.id==aid).with_for_update(of=Assessment))
 if not a: raise HTTPException(404,"Assessment not found")
 scope=a.scope;target=scope.target;items=findings(db,aid);counts=Counter(x.severity for x in items)
 snapshot={"assessment_id":str(a.id),"target":target.name,"origin":scope.origin,"scope":{"method":scope.method,"path":scope.path,"authorization_ref":scope.authorization_ref,"valid_from":scope.valid_from.isoformat(),"valid_until":scope.valid_until.isoformat()},"purpose":a.purpose,"assessment_date":a.created_at.isoformat(),"counts":dict(counts),"findings":[{"id":str(f.id),"title":f.title,"description":f.description,"remediation_recommendation":f.remediation_recommendation,"severity":f.severity,"cvss":f.cvss_score,"cwe":f.cwe,"endpoint":f.affected_endpoint,"status":f.verification_status,"remediation_status":f.remediation_status,"evidence":[e.excerpt for e in f.evidence]} for f in items]}
 # Serialize edition allocation per assessment and store the snapshot with the PDF.
 edition=(db.scalar(select(func.max(Report.edition)).where(Report.assessment_id==aid)) or 0)+1
 output=BytesIO();doc=SimpleDocTemplate(output,pagesize=letter,rightMargin=48,leftMargin=48,topMargin=60,bottomMargin=55);styles=getSampleStyleSheet();styles['Title'].textColor=colors.HexColor('#163b32');styles['Heading1'].textColor=colors.HexColor('#163b32');styles['Heading2'].textColor=colors.HexColor('#276451');styles['Heading3'].textColor=colors.HexColor('#34463e')
 def page_chrome(canvas,document):
  canvas.saveState();width,height=letter;canvas.setStrokeColor(colors.HexColor('#d7dfd8'));canvas.line(48,height-42,width-48,height-42);canvas.setFont('Helvetica',8);canvas.setFillColor(colors.HexColor('#52645a'));canvas.drawString(48,height-34,'AI RED TEAM ARENA  /  AUTHORIZED ASSESSMENT');canvas.line(48,38,width-48,38);canvas.drawString(48,25,'CONFIDENTIAL · Handle under the engagement agreement');canvas.drawRightString(width-48,25,f'Page {document.page}');canvas.restoreState()
 story=[Paragraph("AI Red Team Arena",styles['Title']),Paragraph("Penetration Test Report",styles['Heading1']),Paragraph(escape(f"{target.name} · {scope.origin}"),styles['Heading2']),Paragraph(escape(f"Assessment date: {a.created_at:%Y-%m-%d} · Authorization: {scope.authorization_ref}"),styles['BodyText']),Spacer(1,14),Paragraph("Executive summary",styles['Heading2']),Paragraph(escape(f"Assessment recorded for {a.purpose}. Imported findings: {len(items)}. Severity counts: {dict(counts)}. Findings represent stored scanner records and reviewer entries."),styles['BodyText']),Paragraph("Assessment scope",styles['Heading2']),Paragraph(escape(f"{scope.method} {scope.path}")+f"<br/>"+escape(f"Authorized from {scope.valid_from} through {scope.valid_until}."),styles['BodyText']),Paragraph("Methodology",styles['Heading2']),Paragraph("Authorized scope review and passive scanner report import. This report does not claim active testing.",styles['BodyText']),Paragraph("Findings by severity",styles['Heading2']),Table([["Severity","Count"]]+[[k.title(),counts[k]] for k in ("critical","high","medium","low","info")],colWidths=[180,100],style=TableStyle([('BACKGROUND',(0,0),(-1,0),colors.HexColor('#163b32')),('TEXTCOLOR',(0,0),(-1,0),colors.white),('GRID',(0,0),(-1,-1),0.4,colors.HexColor('#cbd5ce')),('ROWBACKGROUNDS',(0,1),(-1,-1),[colors.white,colors.HexColor('#f2f5f2')]),('PADDING',(0,0),(-1,-1),7)])),Paragraph("Detailed findings",styles['Heading2'])]
 for f in items:
  story.append(KeepTogether([Paragraph(escape(f"{f.severity.upper()} · {f.title}"),styles['Heading3']),Paragraph(escape(f"Endpoint: {f.affected_endpoint or 'Not recorded'} · CVSS: {f.cvss_score if f.cvss_score is not None else 'Not supplied'} · CWE: {f.cwe or 'Not supplied'}"),styles['BodyText']),Paragraph(escape(f.description or "No description supplied."),styles['BodyText']),Paragraph(escape(f"Verification: {f.verification_status} · Remediation: {f.remediation_status}"),styles['BodyText']),Paragraph(escape("Business impact: assess application-specific exposure and affected data flows; this report does not infer impact beyond the stored evidence."),styles['BodyText']),Paragraph(escape("Remediation recommendation: "+(f.remediation_recommendation or "Review the described condition at this endpoint, apply an appropriate application control, then retest and record evidence.")),styles['BodyText'])]))
  if f.evidence: story.append(Paragraph(escape("Evidence: "+"; ".join(e.excerpt[:500] for e in f.evidence)),styles['BodyText']))
 story.extend([Paragraph("Business impact",styles['Heading2']),Paragraph("Impact depends on application context and requires analyst assessment. No impact beyond recorded evidence is asserted.",styles['BodyText']),Paragraph("Remediation recommendations",styles['Heading2']),Paragraph("Review each finding, apply application-specific fixes, and record a subsequent validation with supporting evidence.",styles['BodyText']),Paragraph("Conclusion",styles['Heading2']),Paragraph("This report is a snapshot of records available at publication time. Validate scope and evidence before external distribution.",styles['BodyText'])]);doc.build(story,onFirstPage=page_chrome,onLaterPages=page_chrome)
 content=output.getvalue()
 record=Report(assessment_id=aid,published_by=member.user_id,edition=edition,snapshot=snapshot,pdf_content=content);db.add(record);db.flush()
 db.add(AuditEvent(workspace_id=member.workspace_id,actor_id=member.user_id,entity_id=record.id,action="report.published"));db.commit()
 return content,edition
