from datetime import date
from typing import Tuple, Optional
from app.extensions import db
from app.models.product import ProductCategory, ProductModel, ProductBatch
from app.services.audit_service import AuditService


class ManufacturerService:
    @staticmethod
    def create_category(name: str, description: str = "", default_warranty_months: int = 12, actor_user_id: int = None) -> Tuple[Optional[ProductCategory], Optional[str]]:
        clean_name = (name or "").strip()
        if not clean_name:
            return None, "Category name is required."
        if ProductCategory.query.filter(ProductCategory.name.ilike(clean_name)).first():
            return None, "Category already exists."
        try:
            cat = ProductCategory(
                name=clean_name,
                description=description.strip() if description else None,
                default_warranty_months=max(1, int(default_warranty_months or 12)),
            )
            db.session.add(cat)
            db.session.flush()
            AuditService.log("CATEGORY_CREATED", "ProductCategory", cat.id, actor_user_id, {"name": clean_name})
            db.session.commit()
            return cat, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to create category: {exc}"

    @staticmethod
    def create_model(
        manufacturer_id: int,
        category_id: int,
        model_name: str,
        model_code: str,
        msrp_amount: Optional[float] = None,
        warranty_months: int = 12,
        specifications: str = "",
        actor_user_id: int = None,
    ) -> Tuple[Optional[ProductModel], Optional[str]]:
        name = (model_name or "").strip()
        code = (model_code or "").strip().upper()
        if not name or not code:
            return None, "Model name and model code are required."
        if ProductModel.query.filter_by(model_code=code).first():
            return None, f"Model code '{code}' already exists."
        try:
            model = ProductModel(
                manufacturer_id=manufacturer_id,
                category_id=int(category_id),
                model_name=name,
                model_code=code,
                msrp_amount=float(msrp_amount) if msrp_amount else None,
                warranty_months=max(1, int(warranty_months or 12)),
                specifications=specifications.strip() if specifications else None,
            )
            db.session.add(model)
            db.session.flush()
            AuditService.log("MODEL_CREATED", "ProductModel", model.id, actor_user_id, {"model_code": code})
            db.session.commit()
            return model, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to create model: {exc}"

    @staticmethod
    def create_batch(
        manufacturer_id: int,
        product_model_id: int,
        batch_code: str,
        manufactured_date: date,
        plant_location: str = "",
        quantity_planned: int = 10,
        actor_user_id: int = None,
    ) -> Tuple[Optional[ProductBatch], Optional[str]]:
        code = (batch_code or "").strip().upper()
        if not code:
            return None, "Batch code is required."
        if ProductBatch.query.filter_by(batch_code=code).first():
            return None, f"Batch code '{code}' already exists."
        model = db.session.get(ProductModel, int(product_model_id))
        if not model or model.manufacturer_id != manufacturer_id:
            return None, "Invalid product model for this manufacturer."
        try:
            batch = ProductBatch(
                manufacturer_id=manufacturer_id,
                product_model_id=model.id,
                batch_code=code,
                manufactured_date=manufactured_date,
                plant_location=plant_location.strip() if plant_location else None,
                quantity_planned=max(1, int(quantity_planned or 1)),
            )
            db.session.add(batch)
            db.session.flush()
            AuditService.log("BATCH_CREATED", "ProductBatch", batch.id, actor_user_id, {"batch_code": code})
            db.session.commit()
            return batch, None
        except Exception as exc:
            db.session.rollback()
            return None, f"Failed to create batch: {exc}"
