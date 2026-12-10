from django.apps import AppConfig


class AgencyConfig(AppConfig):
    default_auto_field = 'django.db.models.BigAutoField'
    name = 'agencyapp'

    def ready(self):
        try:
            from work_managementapp.services import register_audit_signals
            from .models import (
                TblEnquiryheader,
                TblEnquirydetails,
                TblQuotationheader,
                TblQuotationdetails,
                TblMasterOrder,
                TblOrderDetails,
                TblOffersMaster,
                TblOfferDetails,
                TblSchedule,
                TblShipmentHeader,
                TblShipmentDetails,
                QualitySpecification,
                TblCommissionrecieve,
                TblGeneratedebitnote,
            )
            register_audit_signals(TblEnquiryheader)
            register_audit_signals(TblEnquirydetails)
            register_audit_signals(TblQuotationheader)
            register_audit_signals(TblQuotationdetails)
            register_audit_signals(TblMasterOrder)
            register_audit_signals(TblOrderDetails)
            register_audit_signals(TblOffersMaster)
            register_audit_signals(TblOfferDetails)
            register_audit_signals(TblSchedule)
            register_audit_signals(TblShipmentHeader)
            register_audit_signals(TblShipmentDetails)
            register_audit_signals(QualitySpecification)
            register_audit_signals(TblCommissionrecieve)
            register_audit_signals(TblGeneratedebitnote)
        except Exception:
            pass

