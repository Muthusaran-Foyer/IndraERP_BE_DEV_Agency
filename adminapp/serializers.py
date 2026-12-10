from rest_framework import serializers
from django.conf import settings
from .models import *

FALLBACK_COUNTRY_MAP = {
    "1": "Afghanistan", "2": "Albania", "3": "Algeria", "4": "American Samoa", "5": "Andorra",
    "6": "Angola", "7": "Anguilla", "8": "Antarctica", "9": "Antigua And Barbuda", "10": "Argentina",
    "11": "Armenia", "12": "Aruba", "13": "Australia", "14": "Austria", "15": "Azerbaijan",
    "21": "Austria", "44": "China", "54": "Switzerland", "57": "China", "64": "Denmark", "73": "France",
    "75": "Gabon", "82": "Germany", "85": "Spain", "101": "India", "102": "Indonesia",
    "107": "Italy", "126": "Luxembourg", "154": "Netherlands", "155": "New Zealand",
    "157": "Norway", "166": "Pakistan", "175": "Poland", "176": "Portugal", "180": "Romania",
    "196": "Singapore", "197": "Sint Maarten", "198": "Slovakia", "202": "Slovakia", "205": "Sweden",
    "211": "Thailand", "212": "Togo", "214": "Turkey", "217": "Taiwan", "223": "United Arab Emirates",
    "228": "United Kingdom", "229": "United Kingdom", "230": "United States"
}

DATE_FORMAT_MAP = {
    '%d/%m/%Y': 'DD/MM/YYYY',
    '%m/%d/%Y': 'MM/DD/YYYY',
    '%Y-%m-%d': 'YYYY-MM-DD',
    '%d-%m-%Y': 'DD-MM-YYYY',
    '%d.%m.%Y': 'DD.MM.YYYY',
    'DD/MM/YYYY': 'DD/MM/YYYY',
    'MM/DD/YYYY': 'MM/DD/YYYY',
    'YYYY-MM-DD': 'YYYY-MM-DD',
    'DD-MM-YYYY': 'DD-MM-YYYY',
}

class TblSystemsetupSerializer(serializers.ModelSerializer):
    company_logo = serializers.CharField(max_length=500, required=False, allow_null=True, allow_blank=True)
    country_name = serializers.SerializerMethodField()
    company_logo_url = serializers.SerializerMethodField()
    is_smtp_configured = serializers.SerializerMethodField()
    dateformat_display = serializers.SerializerMethodField()
    company_city = serializers.CharField(source='compant_city', required=False, allow_null=True, allow_blank=True)

    class Meta:
        model = TblSystemsetup
        fields = '__all__'

    def get_country_name(self, obj):
        val = str(obj.company_country or '').strip()
        if not val:
            return ""
        try:
            from work_managementapp.models import LookupValue
            lookup = LookupValue.objects.filter(group__code='COUNTRY', code=val).first()
            if lookup and lookup.value_display:
                return lookup.value_display.strip()
        except Exception:
            pass
        return FALLBACK_COUNTRY_MAP.get(val, val)

    def get_company_logo_url(self, obj):
        if not obj.company_logo:
            return None
        logo_path = str(obj.company_logo).strip()
        if not logo_path:
            return None
        if logo_path.startswith('http://') or logo_path.startswith('https://'):
            return logo_path
        media_url = getattr(settings, 'MEDIA_URL', '/media/')
        if not logo_path.startswith('/'):
            logo_path = f"{media_url.rstrip('/')}/{logo_path.lstrip('/')}"
        request = self.context.get('request') if hasattr(self, 'context') and self.context else None
        if request:
            return request.build_absolute_uri(logo_path)
        return logo_path

    def get_is_smtp_configured(self, obj):
        return bool(obj.smtphostname and str(obj.smtphostname).strip())

    def get_dateformat_display(self, obj):
        val = str(obj.dateformat or '').strip()
        if not val:
            return 'DD/MM/YYYY'
        return DATE_FORMAT_MAP.get(val, val)

class TblDocumentMasterSerializer(serializers.ModelSerializer):
    next_number_preview = serializers.SerializerMethodField()

    class Meta:
        model = TblDocumentMaster
        fields = '__all__'

    def get_next_number_preview(self, obj):
        try:
            from .document_numbering import DocumentNumberService
            return DocumentNumberService.preview_next_number(obj)
        except Exception:
            return None

class TblMasterRoleSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMasterRole
        fields = '__all__'

class TblFormMasterSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblFormMaster
        fields = '__all__'

class TblSystemsetupBankdetailsSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblSystemsetupBankdetails
        fields = '__all__'

#================================== Additional Serializers with depth=1 ==================================#
class TblSystemsetupAdditionalSerializer(TblSystemsetupSerializer):
    bankdetails = TblSystemsetupBankdetailsSerializer(read_only=True)

    class Meta:
        model = TblSystemsetup
        fields = '__all__'
        depth = 1

class TblDocumentMasterAdditionalSerializer(TblDocumentMasterSerializer):
    class Meta:
        model = TblDocumentMaster
        fields = '__all__'
        depth = 1

class TblMasterRoleAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblMasterRole
        fields = '__all__'
        depth = 1

class TblFormMasterAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblFormMaster
        fields = '__all__'
        depth = 1

class TblSystemsetupBankdetailsAdditionalSerializer(serializers.ModelSerializer):
    class Meta:
        model = TblSystemsetupBankdetails
        fields = '__all__'
        depth = 1
