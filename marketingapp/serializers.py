from rest_framework import serializers
import time
from .models import *

class UserQualifiedLeadsSerializer(serializers.ModelSerializer):
    Currency = serializers.SerializerMethodField(read_only=True)

    def get_Currency(self, obj):
        if obj.Lead_Json and isinstance(obj.Lead_Json, dict):
            return obj.Lead_Json.get('currency', 'USD')
        return 'USD'

    class Meta:
        model = UserQualifiedLeads
        fields = '__all__'

class UserQualifiedLeadsSerializers(serializers.ModelSerializer):
    Currency = serializers.SerializerMethodField(read_only=True)

    def get_Currency(self, obj):
        if obj.Lead_Json and isinstance(obj.Lead_Json, dict):
            return obj.Lead_Json.get('currency', 'USD')
        return 'USD'

    class Meta:
        model = UserQualifiedLeads
        fields = '__all__'
        depth = 1

class UserLeadNotesSerializer(serializers.ModelSerializer):
    class Meta:
        model =UserLeadNotes
        fields = '__all__'

class UserLeadNotesSerializers(serializers.ModelSerializer):
    class Meta:
        model =UserLeadNotes
        fields = '__all__'
        depth = 1

class UserLeadMailMasterSerializer(serializers.ModelSerializer):
    class Meta:
        model =UserLeadMailMaster
        fields = '__all__'

class UserLeadMailMasterSerializers(serializers.ModelSerializer):
    class Meta:
        model =UserLeadMailMaster
        fields = '__all__'
        depth = 1

class UserCallCenterListSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserCallCenterList
        fields = '__all__'

class UserCallCenterListSerializers(serializers.ModelSerializer):
    class Meta:
        model = UserCallCenterList
        fields = '__all__'
        depth = 1

class DealSerializer(serializers.ModelSerializer):
    class Meta:
        model =Deal
        fields = '__all__'

class DealSerializers(serializers.ModelSerializer):
    class Meta:
        model =Deal
        fields = '__all__'
        depth = 1

class DealActivitiesSerializer(serializers.ModelSerializer):
    class Meta:
        model = DealActivities
        fields = '__all__'

class DealActivitiesSerializers(serializers.ModelSerializer):
    class Meta:
        model = DealActivities
        fields = '__all__'
        depth = 1

class DealNotesSerializer(serializers.ModelSerializer):
    class Meta:
        model =DealNotes
        fields = '__all__'

class DealNotesSerializers(serializers.ModelSerializer):
    class Meta:
        model =DealNotes
        fields = '__all__'
        depth = 1


class KnowlarityConfigurationSerializer(serializers.ModelSerializer):
    class Meta:
        model = KnowlarityConfiguration
        fields = '__all__'

class KnowlarityConfigurationSerializers(serializers.ModelSerializer):
    class Meta:
        model = KnowlarityConfiguration
        fields = '__all__'
        depth = 1
class UserQualifiedLeadsActivitiesSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserQualifiedLeadsActivities
        fields = '__all__'

class UserQualifiedLeadsActivitiesSerializers(serializers.ModelSerializer):
    class Meta:
        model = UserQualifiedLeadsActivities
        fields = '__all__'
        depth = 1

class UserRemainderSerializer(serializers.ModelSerializer):
    class Meta:
        model = UserRemainder
        fields = '__all__'

class UserRemainderSerializers(serializers.ModelSerializer):
    class Meta:
        model = UserRemainder
        fields = '__all__'
        depth = 1