import json
from typing import Optional
from app.extensions import db
from app.constants import RiskLevel, ProductStatus
from app.models.fraud import FraudAnalysis, CounterfeitReport
from app.repositories.verification_repository import VerificationRepository


class FraudService:
    """Explainable prototype fraud risk scoring engine (0-100).
    Note: Score is a prototype risk indicator, not a statistical probability of fraud."""

    RULE_WEIGHTS = {
        "WRONG_SECRET": (25, "Submitted activation secret did not match registered hash."),
        "CONSUMED_SECRET": (35, "Activation secret was already consumed in a prior activation."),
        "OWNERSHIP_CONFLICT": (25, "An active owner is already registered for this serial."),
        "REPEATED_FAILURES": (15, "Multiple prior failed verification attempts detected for this serial."),
        "INVOICE_SERIAL_MISMATCH": (20, "Uploaded invoice serial does not match product serial."),
        "SELLER_COMPLAINT_PATTERN": (15, "Associated seller has multiple prior counterfeit/complaint reports."),
        "PRODUCT_STOLEN": (40, "Product is flagged as REPORTED_STOLEN."),
        "CONFLICTING_INVOICE_DATA": (20, "Invoice details conflict with registered sale record."),
        "LOCATION_ANOMALY": (15, "Simulated location pattern differs from expected region."),
    }

    @classmethod
    def evaluate_verification(
        cls,
        product,
        serial_submitted: str,
        wrong_secret: bool = False,
        consumed_secret: bool = False,
        ownership_conflict: bool = False,
        invoice_mismatch: bool = False,
        conflicting_invoice: bool = False,
        location_anomaly: bool = False,
        verification_attempt_id: Optional[int] = None,
        commit: bool = False,
    ) -> FraudAnalysis:
        score = 0
        triggered = []

        def _add(rule_key: str):
            nonlocal score
            weight, reason = cls.RULE_WEIGHTS[rule_key]
            score += weight
            triggered.append({"rule": rule_key, "weight": weight, "reason": reason})

        if wrong_secret:
            _add("WRONG_SECRET")
        if consumed_secret:
            _add("CONSUMED_SECRET")
        if ownership_conflict:
            _add("OWNERSHIP_CONFLICT")
        if invoice_mismatch:
            _add("INVOICE_SERIAL_MISMATCH")
        if conflicting_invoice:
            _add("CONFLICTING_INVOICE_DATA")
        if location_anomaly:
            _add("LOCATION_ANOMALY")

        failed_count = VerificationRepository.count_failed_attempts_for_serial(serial_submitted)
        if failed_count >= 2:
            _add("REPEATED_FAILURES")

        if product:
            if product.status == ProductStatus.REPORTED_STOLEN:
                _add("PRODUCT_STOLEN")
            if product.current_seller_id:
                seller_complaints = CounterfeitReport.query.filter_by(
                    seller_id=product.current_seller_id
                ).count()
                if seller_complaints >= 2:
                    _add("SELLER_COMPLAINT_PATTERN")

        capped_score = min(100, score)
        level = RiskLevel.from_score(capped_score)

        if triggered:
            reasons_text = " ".join(r["reason"] for r in triggered)
            explanation = (
                f"Prototype Risk Indicator: {capped_score}/100 ({level}). "
                f"Triggered factors: {reasons_text}"
            )
        else:
            explanation = (
                "Prototype Risk Indicator: 0/100 (LOW). "
                "Verified against registered records with no anomaly rules triggered."
            )

        # Optional ML classifier prediction (graceful fallback if model not trained yet)
        ml_label = None
        ml_conf = None
        try:
            from app.ai.fraud_model import predict_fraud_risk
            features = {
                "failed_attempt_count": failed_count,
                "secret_reuse_count": 1 if consumed_secret else 0,
                "ownership_conflict": 1 if ownership_conflict else 0,
                "invoice_mismatch": 1 if (invoice_mismatch or conflicting_invoice) else 0,
                "seller_complaint_count": (
                    CounterfeitReport.query.filter_by(seller_id=product.current_seller_id).count()
                    if product and product.current_seller_id
                    else 0
                ),
                "verification_frequency": failed_count + 1,
                "stolen_status": 1 if (product and product.status == ProductStatus.REPORTED_STOLEN) else 0,
                "location_anomaly": 1 if location_anomaly else 0,
            }
            ml_res = predict_fraud_risk(features)
            if ml_res:
                ml_label = ml_res["label"]
                ml_conf = ml_res["confidence"]
        except Exception:
            ml_label = None
            ml_conf = None

        analysis = FraudAnalysis(
            verification_attempt_id=verification_attempt_id,
            product_id=product.id if product else None,
            risk_score=capped_score,
            risk_level=level,
            triggered_rules=json.dumps(triggered),
            explanation=explanation,
            model_version="rules-v1.0+ml-rf" if ml_label else "rules-v1.0",
            ml_risk_label=ml_label,
            ml_confidence=ml_conf,
        )
        db.session.add(analysis)
        if commit:
            db.session.commit()
        return analysis
