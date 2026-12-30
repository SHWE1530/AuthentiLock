import json
import os
from flask import Blueprint, render_template, request, redirect, url_for, flash, send_file, abort
from flask_login import current_user
from app.constants import UserRole, DisputeStatus, ReportStatus, RecoveryStatus
from app.utils.decorators import role_required
from app.models.fraud import Dispute, FraudAnalysis, CounterfeitReport, RecoveryRequest, DisputeEvidence
from app.repositories.dispute_repository import DisputeRepository
from app.services.dispute_service import DisputeService
from app.services.recovery_service import RecoveryService

investigator_bp = Blueprint("investigator", __name__, url_prefix="/investigator")


@investigator_bp.route("/dashboard")
@role_required(UserRole.FRAUD_INVESTIGATOR)
def dashboard():
    assigned_cases = Dispute.query.filter_by(assigned_investigator_id=current_user.id).count()
    high_risk_cases = FraudAnalysis.query.filter(
        FraudAnalysis.risk_level.in_(["HIGH", "CRITICAL"])
    ).count()
    pending_evidence = Dispute.query.filter_by(
        assigned_investigator_id=current_user.id, status=DisputeStatus.EVIDENCE_REQUESTED
    ).count()
    resolved_cases = Dispute.query.filter(
        Dispute.assigned_investigator_id == current_user.id,
        Dispute.status.in_([DisputeStatus.RESOLVED_APPROVED, DisputeStatus.RESOLVED_REJECTED, DisputeStatus.CLOSED]),
    ).count()
    stats = {
        "assigned_cases": assigned_cases,
        "high_risk_cases": high_risk_cases,
        "pending_evidence": pending_evidence,
        "resolved_cases": resolved_cases,
    }
    return render_template("investigator/dashboard.html", stats=stats)


@investigator_bp.route("/cases")
@role_required(UserRole.FRAUD_INVESTIGATOR)
def cases():
    my_cases = DisputeRepository.list_by_investigator(current_user.id)
    all_cases = DisputeRepository.list_all_disputes()
    return render_template("investigator/cases.html", my_cases=my_cases, all_cases=all_cases)


@investigator_bp.route("/cases/<int:dispute_id>", methods=["GET", "POST"])
@role_required(UserRole.FRAUD_INVESTIGATOR, UserRole.SUPER_ADMIN)
def case_detail(dispute_id: int):
    dispute = DisputeRepository.get_by_id(dispute_id)
    if not dispute:
        abort(404)

    if request.method == "POST":
        action_taken = request.form.get("action_taken", "INVESTIGATION_NOTE")
        notes = request.form.get("notes", "")
        new_status = request.form.get("new_status", dispute.status)
        _, err = DisputeService.investigator_decision(
            dispute_id=dispute.id,
            investigator_user_id=current_user.id,
            action_taken=action_taken,
            notes=notes,
            new_status=new_status,
        )
        flash(err or "Case decision recorded.", "danger" if err else "success")
        return redirect(url_for("investigator.case_detail", dispute_id=dispute.id))

    checklist = {}
    if dispute.evidence_checklist_json:
        try:
            checklist = json.loads(dispute.evidence_checklist_json)
        except Exception:
            checklist = {}

    return render_template(
        "investigator/case_detail.html",
        dispute=dispute,
        checklist=checklist,
        statuses=DisputeStatus.ALL,
    )


@investigator_bp.route("/evidence/<int:evidence_id>/download")
@role_required(UserRole.FRAUD_INVESTIGATOR, UserRole.SUPER_ADMIN)
def download_evidence(evidence_id: int):
    from app.extensions import db
    ev = db.session.get(DisputeEvidence, evidence_id)
    if not ev or not ev.file_path or not os.path.exists(ev.file_path):
        abort(404)
    return send_file(ev.file_path, as_attachment=True)


@investigator_bp.route("/alerts")
@role_required(UserRole.FRAUD_INVESTIGATOR)
def alerts():
    analyses = FraudAnalysis.query.order_by(FraudAnalysis.created_at.desc()).limit(60).all()
    reports = CounterfeitReport.query.order_by(CounterfeitReport.created_at.desc()).limit(40).all()
    return render_template("investigator/alerts.html", analyses=analyses, reports=reports)


@investigator_bp.route("/recovery", methods=["GET", "POST"])
@role_required(UserRole.FRAUD_INVESTIGATOR, UserRole.SUPER_ADMIN)
def recovery_queue():
    replacement_info = None
    if request.method == "POST":
        req_id = request.form.get("request_id")
        approve = request.form.get("decision") == "approve"
        notes = request.form.get("reviewer_notes", "")
        res, err = RecoveryService.review_request(
            request_id=req_id,
            reviewer_user_id=current_user.id,
            approve=approve,
            reviewer_notes=notes,
        )
        if err:
            flash(err, "danger")
        else:
            replacement_info = res
            flash("Recovery decision recorded.", "success")

    requests_list = RecoveryRequest.query.order_by(RecoveryRequest.created_at.desc()).all()
    return render_template(
        "investigator/recovery.html",
        requests_list=requests_list,
        replacement_info=replacement_info,
    )
