from django.db import transaction, models
from typing import Union, Any, Optional
import logging

logger = logging.getLogger(__name__)

# Official autogen_formname keys present in TblDocumentMaster:
VALID_FORM_NAMES = {
    "Document",
    "Role Management",
    "User Master",
    "Sales Organization",
    "Company Details",
    "Bank",
    "Sales Target",
    "Material",
    "Category",
    "Payment Config",
    "Schedule",
    "Shipment",
    "Product Group",
    "General Offer",
    "Payment Terms",
    "Product Master",
    "General Order",
    "Enquiry",
    "StoreMaster",
    "Quotation",
    "Mail",
    "Assign Task",
    "SystemSetUp",
    "ProductCatalog",
    "Complaint Management",
    "Lookup Group",
    "Lookup Value",
    "Menu",
    "Approval Log",
    "RFQ",
    "Request For Quotation",
    "Task List",
    "Payment",
    "Forwarder",
}

# Centralized Document Mapping Configuration
# Maps Django model names (Agency, Admin, Config, etc.)
# directly to the official autogen_formname column values in TblDocumentMaster.
DOCUMENT_CODE_MAP = {
    # RFQ / Request For Quotation
    "TblRfq": "RFQ",
    "TblRfqAgency": "RFQ",

    # 1. Enquiry
    "TblEnquiry": "Enquiry",
    "TblEnquiryheader": "Enquiry",
    "TblEnquirydetails": "Enquiry",

    # 2. Quotation
    "TblQuotation": "Quotation",
    "TblQuotationheader": "Quotation",
    "TblQuotationdetails": "Quotation",

    # 3. Schedule
    "TblSchedule": "Schedule",

    # 4. General Order
    "TblMasterOrder": "General Order",
    "TblOrderDetails": "General Order",

    # 5. Shipment
    "TblShipment": "Shipment",
    "TblShipmentHeader": "Shipment",
    "TblShipmentDetails": "Shipment",

    # 6. General Offer
    "TblOffersMaster": "General Offer",
    "TblOfferDetails": "General Offer",

    # 13. Despatch
    "TblDespatchheader": "Despatch",
    "TblDespatchdetails": "Despatch",
    # 15. StoreMaster
    "TblStoremaster": "StoreMaster",

    # 16. User Master & Role
    "TblUserMaster": "User Master",
    "User": "User Master",
    "TblMasterRole": "Role Management",
    "Role": "Role Management",

    # 17. Organization & Setup
    "TblSalesOrganization": "Sales Organization",
    "TblCompanyDetails": "Company Details",
    "TblMasterCompanydetails": "Company Details",
    "TblSystemsetup": "SystemSetUp",
    "TblMasterBank": "Bank",
    "TblBank": "Bank",

    # 18. Config & Products
    "TblSalestarget": "Sales Target",
    "TblMaterial": "Material",
    "TblMaterialmaster": "Material",
    "TblCategory": "Category",
    "TblMasterCategory": "Category",
    "TblPaymentConfig": "Payment Config",
    "TblProductGroup": "Product Group",
    "TblProductgroup": "Product Group",
    "TblLcDetails": "LC Details",
    "TblLcdetails": "LC Details",
    "TblPaymentTerms": "Payment Terms",
    "TblPaymentterms": "Payment Terms",
    "TblProductMaster": "Product Master",
    "TblProductmaster": "Product Master",
    "TblProductCatalog": "ProductCatalog",
    "TblProductcatalog": "ProductCatalog",

    # 19. Utilities & Tasks
    "TblMailinbox": "Mail",
    "TblMailsent": "Mail",
    "TblMailsettings": "Mail",
    "Task": "Task List",
    "Task List": "Task List",
    "tasks": "Task List",
    "TblTask": "Assign Task",
    "TblAssignTask": "Assign Task",
    "TblDocumentMaster": "Document",
    "Complaint": "Complaint Management",
    "LookupGroup": "Lookup Group",
    "LookupValue": "Lookup Value",
    "User": "User Master",
    "Role": "Role Management",
    "Menu": "Menu",
    "TblPrintTemplate": "Print Template",
    "TblRfqStore": "RFQ",
    "TblRfq": "RFQ",
    "Rfq": "RFQ",
    "RFQ": "RFQ",
    "Request For Quotation": "RFQ",
    "NotificationLog": "Approval Log",
    "TblNotificationLog": "Approval Log",
    "ApprovalLog": "Approval Log",
    "Approval Log": "Approval Log",

    # 20. Payment
    "Payment": "Payment",
    "TblInvoicePayment": "Payment",
    "TblInvoicePaymentAgency": "Payment",
    "InvoicePayment": "Payment",

    # 21. Forwarder
    "TblForwarderTrackContainer": "Forwarder",
    "TblForwarder": "Forwarder",
    "Forwarder": "Forwarder",
    "Forwarder Track Container": "Forwarder",
    "forwarder": "Forwarder",
}

# Mapping of form_name to models and their document code fields across modules
FORM_TO_MODEL_FIELDS = {
    "General Order": [
        ("agencyapp", "TblMasterOrder", "so_code"),
    ],
    "Schedule": [
        ("agencyapp", "TblSchedule", "sh_code"),
    ],
    "Quotation": [
        ("agencyapp", "TblQuotationheader", "q_code"),
    ],
    "Enquiry": [
        ("agencyapp", "TblEnquiryheader", "e_code"),
    ],
    "General Offer": [
        ("agencyapp", "TblOffersMaster", "offer_code"),
    ],
    "Shipment": [
        ("agencyapp", "TblShipmentHeader", "s_code"),
    ],
    "RFQ": [
        ("agencyapp", "TblRfqAgency", "rfq_code"),
    ],
    "Company Details": [
        ("configapp", "TblMasterCompanydetails", "com_code"),
    ],
    "User Master": [
        ("authapp", "User", "user_code"),
    ],
    "Role Management": [
        ("adminapp", "TblMasterRole", "role_code"),
    ],
    "Sales Organization": [
        ("configapp", "TblSalesOrganization", "org_code"),
    ],
    "Product Master": [
        ("configapp", "TblProductMaster", "p_code"),
    ],
    "ProductCatalog": [
        ("configapp", "TblProductcatalogMaster", "pc_code"),
    ],
    "Product Group": [
        ("configapp", "TblProductgroup", "pg_code"),
    ],
    "Category": [
        ("configapp", "TblProductCategory", "pg_code"),
    ],
    "Payment Terms": [
        ("configapp", "TblPaymentTerms", "pt_code"),
    ],
    "StoreMaster": [
        ("configapp", "TblStoremaster", "sm_code"),
    ],
    "Forwarder": [
        ("configapp", "TblForwarderTrackContainer", "forwarder_code"),
    ],
    "Complaint Management": [
        ("complaint_managementapp", "Complaint", "complaint_no"),
    ],
    "Assign Task": [
        ("work_managementapp", "Task", "task_number"),
    ],
    "Task List": [
        ("work_managementapp", "Task", "task_number"),
    ],
}

# Add self-mappings for official autogen_formname strings so they resolve directly
for form_name in VALID_FORM_NAMES:
    DOCUMENT_CODE_MAP[form_name] = form_name


class DocumentNumberService:
    """
    Centralized Document Numbering Service driven by TblDocumentMaster table.
    Maps Django models across agencyapp and admin apps to their
    corresponding TblDocumentMaster autogen_formname records so equivalent business documents
    share global document sequences directly configured in TblDocumentMaster.
    """

    @classmethod
    def get_form_name(cls, model_or_name: Union[str, type, models.Model]) -> str:
        """
        Resolves a model instance, model class, or model name string to its autogen_formname in TblDocumentMaster.
        Uses DOCUMENT_CODE_MAP lookup without hardcoded if/else conditions.
        """
        if not model_or_name:
            return ""

        from adminapp.models import TblDocumentMaster
        if isinstance(model_or_name, TblDocumentMaster):
            return model_or_name.autogen_formname or ""

        if isinstance(model_or_name, str):
            name_str = model_or_name
        elif isinstance(model_or_name, type) and issubclass(model_or_name, models.Model):
            name_str = model_or_name.__name__
        elif isinstance(model_or_name, models.Model):
            name_str = model_or_name.__class__.__name__
        else:
            name_str = str(model_or_name)

        return DOCUMENT_CODE_MAP.get(name_str, name_str)

    # Alias for backwards compatibility
    get_document_code = get_form_name

    @classmethod
    def is_number_taken(cls, form_name: str, code: str, exclude_instance: Optional[models.Model] = None) -> bool:
        """
        Checks whether a document code is already in use across any module models mapped to this form.
        Guarantees strict isolation and prevents cross-module duplicate code collisions.
        """
        if not code or not form_name:
            return False

        clean_code = str(code).strip()
        if not clean_code or clean_code in ("Auto-generated", "Auto generated", "None"):
            return False

        from django.apps import apps
        target_models = FORM_TO_MODEL_FIELDS.get(form_name, [])
        for app_label, model_name, field_name in target_models:
            try:
                model_cls = apps.get_model(app_label, model_name)
                if not model_cls:
                    continue
                qs = model_cls.objects.filter(**{field_name: clean_code})
                if exclude_instance and isinstance(exclude_instance, model_cls) and getattr(exclude_instance, 'pk', None):
                    qs = qs.exclude(pk=exclude_instance.pk)
                # If this model supports amendments and exclude_instance is an amended version of the same order
                if exclude_instance and isinstance(exclude_instance, model_cls):
                    if getattr(exclude_instance, 'is_amended', False) or getattr(exclude_instance, 'amendment_no', 0) > 0:
                        continue
                if qs.exists():
                    return True
            except Exception:
                continue
        return False

    @classmethod
    def get_last_generated_number(cls, model_or_name: Union[str, type, models.Model]) -> Optional[str]:
        """
        Retrieves the last generated document number from TblDocumentMaster for a given model or form_name
        without incrementing the sequence counter.
        """
        from adminapp.models import TblDocumentMaster

        form_name = cls.get_form_name(model_or_name)
        if not form_name:
            return None

        doc_master = (
            TblDocumentMaster.objects
            .filter(autogen_formname__iexact=form_name)
            .first()
        )

        if not doc_master:
            doc_master = (
                TblDocumentMaster.objects
                .filter(
                    models.Q(autogen_prefix__iexact=form_name)
                    | models.Q(autogen_formname__icontains=form_name)
                )
                .first()
            )

        if not doc_master:
            return None

        last_gen = getattr(doc_master, 'last_generated_no', None)
        if last_gen and str(last_gen).strip():
            return str(last_gen).strip()

        last_end = getattr(doc_master, 'autogen_endno', None)
        if last_end and str(last_end).strip():
            return str(last_end).strip()

        prefix_str = (doc_master.autogen_prefix or "").strip()
        raw_start_no = (doc_master.autogen_startno or "1").strip()

        try:
            next_no = int(raw_start_no)
        except ValueError:
            next_no = 1

        last_no = next_no - 1
        if last_no < 1:
            return None  # No document generated yet

        width = max(4, len(raw_start_no)) if raw_start_no.isdigit() else 4
        formatted_seq = f"{last_no:0{width}d}"

        return f"{prefix_str}{formatted_seq}"

    @classmethod
    def set_sequence_number(cls, model_or_name: Union[str, type, models.Model], next_start_number: Union[int, str]) -> bool:
        """
        Updates the autogen_startno field in TblDocumentMaster for a given document.
        For example:
        Setting next_start_number = "0010062" means the LAST generated number was ENQ0010061,
        and the NEXT generated number will be ENQ0010062.
        """
        from adminapp.models import TblDocumentMaster

        form_name = cls.get_form_name(model_or_name)
        if not form_name:
            return False

        with transaction.atomic():
            doc_master = (
                TblDocumentMaster.objects.select_for_update()
                .filter(autogen_formname__iexact=form_name)
                .first()
            )

            if not doc_master:
                doc_master = (
                    TblDocumentMaster.objects.select_for_update()
                    .filter(
                        models.Q(autogen_prefix__iexact=form_name)
                        | models.Q(autogen_formname__icontains=form_name)
                    )
                    .first()
                )

            if not doc_master:
                return False

            doc_master.autogen_startno = str(next_start_number).strip()
            doc_master.save(update_fields=["autogen_startno"])

            logger.info("Updated sequence start number to '%s' for form '%s'", next_start_number, form_name)
            return True

    @classmethod
    def generate_next_number(cls, model_or_name: Union[str, type, models.Model]) -> Optional[str]:
        """
        Generates and returns the next document number using autogen_prefix, doc_length, and
        last_generated_no (incremented by 1) or autogen_startno.
        Updates last_generated_no, autogen_endno, and autogen_startno in TblDocumentMaster.
        """
        from adminapp.models import TblDocumentMaster

        form_name = cls.get_form_name(model_or_name)
        if not form_name:
            return None

        with transaction.atomic():
            # Query the TblDocumentMaster table row directly for this autogen_formname
            doc_master = (
                TblDocumentMaster.objects.select_for_update()
                .filter(autogen_formname__iexact=form_name)
                .first()
            )

            # Fallback search by prefix or substring if direct match is missing
            if not doc_master:
                doc_master = (
                    TblDocumentMaster.objects.select_for_update()
                    .filter(
                        models.Q(autogen_prefix__iexact=form_name)
                        | models.Q(autogen_formname__icontains=form_name)
                    )
                    .first()
                )

            if not doc_master:
                # Automate creation (autostart) for Complaint Management, Lookup Group, Lookup Value, User Master, Role Management, Menu, Sales Organization, etc.
                defaults = {
                    "Complaint Management": {"autogen_prefix": "CMP-", "autogen_startno": "000001"},
                    "Complaint": {"autogen_prefix": "CMP-", "autogen_startno": "000001"},
                    "Lookup Group": {"autogen_prefix": "LGP-", "autogen_startno": "0001"},
                    "LookupGroup": {"autogen_prefix": "LGP-", "autogen_startno": "0001"},
                    "Lookup Value": {"autogen_prefix": "LVAL-", "autogen_startno": "0001"},
                    "LookupValue": {"autogen_prefix": "LVAL-", "autogen_startno": "0001"},
                    "User Master": {"autogen_prefix": "USR-", "autogen_startno": "0001"},
                    "User": {"autogen_prefix": "USR-", "autogen_startno": "0001"},
                    "TblUserMaster": {"autogen_prefix": "USR-", "autogen_startno": "0001"},
                    "Role Management": {"autogen_prefix": "ROL-", "autogen_startno": "0001"},
                    "TblMasterRole": {"autogen_prefix": "ROL-", "autogen_startno": "0001"},
                    "Menu": {"autogen_prefix": "MNU-", "autogen_startno": "0001"},
                    "Sales Organization": {"autogen_prefix": "ORG-", "autogen_startno": "0001"},
                    "TblSalesOrganization": {"autogen_prefix": "ORG-", "autogen_startno": "0001"},
                    "Company Details": {"autogen_prefix": "COM-", "autogen_startno": "0001"},
                    "TblCompanyDetails": {"autogen_prefix": "COM-", "autogen_startno": "0001"},
                    "TblMasterCompanydetails": {"autogen_prefix": "COM-", "autogen_startno": "0001"},
                    "StoreMaster": {"autogen_prefix": "STR-", "autogen_startno": "0001"},
                    "TblStoremaster": {"autogen_prefix": "STR-", "autogen_startno": "0001"},
                    "Product Master": {"autogen_prefix": "PRD-", "autogen_startno": "0001"},
                    "TblProductMaster": {"autogen_prefix": "PRD-", "autogen_startno": "0001"},
                    "Product Group": {"autogen_prefix": "PG-", "autogen_startno": "0001"},
                    "TblProductgroup": {"autogen_prefix": "PG-", "autogen_startno": "0001"},
                    "Category": {"autogen_prefix": "CAT-", "autogen_startno": "0001"},
                    "TblProductCategory": {"autogen_prefix": "CAT-", "autogen_startno": "0001"},
                    "Payment Terms": {"autogen_prefix": "PT-", "autogen_startno": "0001"},
                    "TblPaymentTerms": {"autogen_prefix": "PT-", "autogen_startno": "0001"},
                    "ProductCatalog": {"autogen_prefix": "PC-", "autogen_startno": "0001"},
                    "TblProductcatalogMaster": {"autogen_prefix": "PC-", "autogen_startno": "0001"},
                    "Print Template": {"autogen_prefix": "TPL-", "autogen_startno": "0001"},
                    "TblPrintTemplate": {"autogen_prefix": "TPL-", "autogen_startno": "0001"},
                    "Approval Log": {"autogen_prefix": "LOG-", "autogen_startno": "0001"},
                    "NotificationLog": {"autogen_prefix": "LOG-", "autogen_startno": "0001"},
                    "ApprovalLog": {"autogen_prefix": "LOG-", "autogen_startno": "0001"},
                    "RFQ": {"autogen_prefix": "RFQ", "autogen_startno": "1"},
                    "Task List": {"autogen_prefix": "TSK", "autogen_startno": "1"},
                    "Task": {"autogen_prefix": "TSK", "autogen_startno": "1"},
                    "Forwarder": {"autogen_prefix": "FWD", "autogen_startno": "000001"},
                    "TblForwarderTrackContainer": {"autogen_prefix": "FWD", "autogen_startno": "000001"},
                }
                if form_name in defaults:
                    doc_master = TblDocumentMaster.objects.create(
                        autogen_formname=form_name,
                        autogen_prefix=defaults[form_name]["autogen_prefix"],
                        autogen_startno=defaults[form_name]["autogen_startno"],
                        workflow_status=1,
                        com_key=1
                    )
                    logger.info("Automatically initialized (autostart) TblDocumentMaster record for form_name '%s'", form_name)
                else:
                    logger.warning("No TblDocumentMaster record found for form_name '%s'", form_name)
                    return None

            # Universal Prefix, Length, and Last/First Generated Sequence (standard: 3-letter prefix + 7-digit numeric)
            prefix = (doc_master.autogen_prefix or "").strip()
            total_length = getattr(doc_master, 'doc_length', None) or 10
            raw_start = str(doc_master.autogen_startno or "1").strip()
            std_num_width = 7 if (len(prefix) == 3 and prefix.isalpha()) else 1

            import re
            last_no = getattr(doc_master, 'last_generated_no', None)
            num_str = ""

            if last_no and str(last_no).strip():
                raw_str = str(last_no).strip()
                if prefix and raw_str.startswith(prefix):
                    num_str = raw_str[len(prefix):]
                else:
                    digits = re.findall(r'\d+', raw_str)
                    num_str = digits[-1] if digits else "0"

                try:
                    curr_num = int(num_str)
                except ValueError:
                    curr_num = 0
                next_num = curr_num + 1
            else:
                raw_start = str(doc_master.autogen_startno or "1").strip()
                try:
                    next_num = int(raw_start)
                except ValueError:
                    next_num = 1

            pad_width = max(
                std_num_width,
                len(num_str) if num_str.isdigit() else 1,
                len(raw_start) if raw_start.isdigit() else 1,
                total_length - len(prefix),
            )

            formatted_seq = f"{next_num:0{pad_width}d}"
            formatted_no = f"{prefix}{formatted_seq}"

            # Guarantee global uniqueness across all modules by looping until an unused code is found
            max_loop = 10000
            loop_count = 0
            while form_name and cls.is_number_taken(form_name, formatted_no):
                logger.warning("Document code '%s' already exists in database for form '%s'. Incrementing to next sequence.", formatted_no, form_name)
                loop_count += 1
                if loop_count > max_loop:
                    break
                next_num += 1
                formatted_seq = f"{next_num:0{pad_width}d}"
                formatted_no = f"{prefix}{formatted_seq}"

            doc_master.last_generated_no = formatted_no
            start_str = f"{next_num + 1:0{pad_width}d}"
            doc_master.autogen_startno = start_str[:10]

            update_fields = ["autogen_startno"]
            if hasattr(doc_master, 'last_generated_no'):
                update_fields.append("last_generated_no")
            doc_master.save(update_fields=update_fields)

            logger.info("Generated document number '%s' using TblDocumentMaster (id=%s, autogen_formname=%s, length=%s)", formatted_no, doc_master.id, doc_master.autogen_formname, total_length)
            return formatted_no

    @classmethod
    def preview_next_number(cls, model_or_name_or_obj: Union[str, type, models.Model]) -> Optional[str]:
        """
        Pure read-only calculation of the next document number according to
        autogen_prefix, doc_length, and last_generated_no (or autogen_startno).
        Does NOT alter the database.
        """
        import re
        from adminapp.models import TblDocumentMaster

        if isinstance(model_or_name_or_obj, TblDocumentMaster):
            doc_master = model_or_name_or_obj
            form_name = cls.get_form_name(doc_master.autogen_formname or "")
        else:
            form_name = cls.get_form_name(model_or_name_or_obj)
            if not form_name:
                return None
            doc_master = (
                TblDocumentMaster.objects.filter(autogen_formname__iexact=form_name).first()
                or TblDocumentMaster.objects.filter(
                    models.Q(autogen_prefix__iexact=form_name)
                    | models.Q(autogen_formname__icontains=form_name)
                ).first()
            )
            if not doc_master:
                return None

        prefix = (doc_master.autogen_prefix or "").strip()
        total_length = getattr(doc_master, 'doc_length', None) or 10
        raw_start = str(doc_master.autogen_startno or "1").strip()
        std_num_width = 7 if (len(prefix) == 3 and prefix.isalpha()) else 1

        last_no = getattr(doc_master, 'last_generated_no', None)
        num_str = ""

        if last_no and str(last_no).strip():
            raw_str = str(last_no).strip()
            if prefix and raw_str.startswith(prefix):
                num_str = raw_str[len(prefix):]
            else:
                digits = re.findall(r'\d+', raw_str)
                num_str = digits[-1] if digits else "0"
            try:
                curr_num = int(num_str)
            except ValueError:
                curr_num = 0
            next_num = curr_num + 1
        else:
            raw_start = str(doc_master.autogen_startno or "1").strip()
            try:
                next_num = int(raw_start)
            except ValueError:
                next_num = 1

        pad_width = max(
            std_num_width,
            len(num_str) if num_str.isdigit() else 1,
            len(raw_start) if raw_start.isdigit() else 1,
            total_length - len(prefix),
        )

        formatted_seq = f"{next_num:0{pad_width}d}"
        formatted_no = f"{prefix}{formatted_seq}"

        max_loop = 10000
        loop_count = 0
        while form_name and cls.is_number_taken(form_name, formatted_no):
            loop_count += 1
            if loop_count > max_loop:
                break
            next_num += 1
            formatted_seq = f"{next_num:0{pad_width}d}"
            formatted_no = f"{prefix}{formatted_seq}"

        return formatted_no

    @classmethod
    def sync_document_number(cls, model_or_name: Union[str, type, models.Model], code: str) -> bool:
        """
        When an autogenerated document number is created or specified by the frontend,
        synchronizes TblDocumentMaster's sequence (last_generated_no and autogen_startno)
        so that subsequent numbers are sequenced properly and do not duplicate.
        """
        import re
        from adminapp.models import TblDocumentMaster

        if not code or not str(code).strip():
            return False

        form_name = cls.get_form_name(model_or_name)
        if not form_name:
            return False

        with transaction.atomic():
            doc_master = (
                TblDocumentMaster.objects.select_for_update()
                .filter(autogen_formname__iexact=form_name)
                .first()
            )
            if not doc_master:
                doc_master = (
                    TblDocumentMaster.objects.select_for_update()
                    .filter(
                        models.Q(autogen_prefix__iexact=form_name)
                        | models.Q(autogen_formname__icontains=form_name)
                    )
                    .first()
                )

            if not doc_master:
                return False

            prefix = (doc_master.autogen_prefix or "").strip()
            total_length = getattr(doc_master, 'doc_length', None) or 10
            std_num_width = 7 if (len(prefix) == 3 and prefix.isalpha()) else 1
            pad_width = max(std_num_width, total_length - len(prefix))

            raw_code = str(code).strip()
            if prefix and raw_code.startswith(prefix):
                seq_part = raw_code[len(prefix):]
            else:
                digits = re.findall(r'\d+', raw_code)
                seq_part = digits[-1] if digits else "0"

            try:
                sub_num = int(seq_part)
            except ValueError:
                return False

            # Check existing last_generated_no
            last_no = getattr(doc_master, 'last_generated_no', None)
            curr_num = 0
            if last_no and str(last_no).strip():
                raw_str = str(last_no).strip()
                if prefix and raw_str.startswith(prefix):
                    num_str = raw_str[len(prefix):]
                else:
                    digits = re.findall(r'\d+', raw_str)
                    num_str = digits[-1] if digits else "0"
                try:
                    curr_num = int(num_str)
                except ValueError:
                    curr_num = 0

            # If submitted number is >= current sequence, advance sequence
            if sub_num >= curr_num:
                doc_master.last_generated_no = raw_code
                next_start = f"{sub_num + 1:0{pad_width}d}"
                doc_master.autogen_startno = next_start[:10]
                update_fields = ["autogen_startno"]
                if hasattr(doc_master, 'last_generated_no'):
                    update_fields.append("last_generated_no")
                doc_master.save(update_fields=update_fields)
                logger.info("Synced document sequence to '%s' (next start: %s) for form '%s'", raw_code, next_start, form_name)
                return True
        return False

    @classmethod
    def sync_all_document_masters(cls) -> list:
        """
        Scans every TblDocumentMaster record against its mapped ERP model(s)
        in FORM_TO_MODEL_FIELDS and updates last_generated_no and autogen_startno
        to reflect the highest existing document code.
        """
        import re
        from django.apps import apps
        from adminapp.models import TblDocumentMaster

        results = []
        for doc_master in TblDocumentMaster.objects.order_by("id"):
            form_name = (doc_master.autogen_formname or "").strip()
            entries = FORM_TO_MODEL_FIELDS.get(form_name, [])
            if not entries:
                continue

            prefix = (doc_master.autogen_prefix or "").strip()
            total_length = getattr(doc_master, "doc_length", None) or 9
            pad_width = max(1, total_length - len(prefix))

            best_num = -1
            best_code = None

            for app_label, model_name, field_name in entries:
                try:
                    model_cls = apps.get_model(app_label, model_name)
                except LookupError:
                    continue
                if not hasattr(model_cls, field_name):
                    continue

                values = (
                    model_cls.objects.exclude(**{f"{field_name}__isnull": True})
                    .values_list(field_name, flat=True)
                )
                for raw in values:
                    code_str = str(raw or "").strip()
                    if not code_str:
                        continue
                    if prefix and not code_str.startswith(prefix):
                        continue
                    seq_part = code_str[len(prefix):] if prefix else code_str
                    digits = re.findall(r"\d+", seq_part)
                    if not digits:
                        continue
                    try:
                        num = int(digits[-1])
                    except ValueError:
                        continue
                    if num > best_num:
                        best_num = num
                        best_code = code_str

            if best_code is not None and best_num >= 0:
                next_start = f"{best_num + 1:0{pad_width}d}"[:10]
                if doc_master.last_generated_no != best_code or doc_master.autogen_startno != next_start:
                    doc_master.last_generated_no = best_code
                    doc_master.autogen_startno = next_start
                    doc_master.save(update_fields=["last_generated_no", "autogen_startno"])
                results.append({
                    "id": doc_master.id,
                    "form_name": form_name,
                    "last_generated_no": best_code,
                    "next_start": next_start,
                })
        return results

    @classmethod
    def assign_document_number(cls, instance: models.Model, field_name: Optional[str] = None) -> models.Model:
        """
        Automatically generates and assigns document number from TblDocumentMaster
        to the specified model instance if the document code field is currently empty.
        If a document code already exists, synchronizes TblDocumentMaster sequence.
        """
        if not instance:
            return instance

        # Find target document code field on instance if not explicitly passed
        if not field_name:
            candidate_fields = [
                "e_code",
                "q_code",
                "so_code",
                "offer_code",
                "sh_code",
                "s_code",
                "rfq_code",
                "po_code",
                "pl_code",
                "otoi_code",
                "otmi_code",
                "ip_code",
                "spl_code",
                "gi_code",
                "dh_code",
                "d_code",
                "scn_code",
                "schedule_code",
                "it_code",
                "cr_code",
                "dn_code",
                "order_code",
                "complaint_no",
                "user_code",
                "org_code",
                "com_code",
                "sm_code",
                "p_code",
                "pc_code",
                "pg_code",
                "role_code",
                "pt_code",
                "template_code",
                "log_code",
                "log_id",
                "task_number",
                "forwarder_code",
                "code",
            ]
            for candidate in candidate_fields:
                if hasattr(instance, candidate):
                    field_name = candidate
                    break

        if field_name and hasattr(instance, field_name):
            current_val = getattr(instance, field_name, None)
            form_name = cls.get_form_name(instance)
            is_empty_or_placeholder = (
                not current_val
                or str(current_val).strip() in ("", "Auto-generated", "Auto generated", "None")
            )
            # If a document number is present, check whether it already collides with another record across ERP models
            if not is_empty_or_placeholder and cls.is_number_taken(form_name, str(current_val).strip(), exclude_instance=instance):
                logger.warning(
                    "Document code '%s' on %s collides with an existing record in form '%s'. Automatically assigning next unique sequence number.",
                    current_val, instance.__class__.__name__, form_name
                )
                is_empty_or_placeholder = True

            if is_empty_or_placeholder:
                new_num = cls.generate_next_number(instance)
                if new_num:
                    setattr(instance, field_name, new_num)
                    logger.info("Assigned unique document number '%s' from TblDocumentMaster to field '%s' on %s", new_num, field_name, instance.__class__.__name__)
            else:
                cls.sync_document_number(instance, str(current_val))

        return instance
