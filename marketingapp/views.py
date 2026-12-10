from django.shortcuts import render, get_object_or_404
from django.http import HttpResponse,JsonResponse
import requests
from rest_framework.response import Response
from rest_framework.generics import ListAPIView
import csv
from django.http import HttpResponse,JsonResponse
from django.http import HttpResponseRedirect
from rest_framework.views import APIView
from rest_framework.renderers import JSONRenderer
from rest_framework import status
from django.db import transaction
from datetime import date
from django.contrib.auth import get_user_model
User = get_user_model()
from .models import *
from .serializers import *
from rest_framework.pagination import PageNumberPagination
from rest_framework_simplejwt.authentication import JWTAuthentication

from rest_framework.permissions import IsAuthenticated, DjangoModelPermissions
from django.db.models import Q
import base64
import json
import uuid
import ssl
import smtplib
import datetime as DT
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from django.core.files.base import ContentFile
from validate_email import validate_email
from django_celery_beat.models import CrontabSchedule, PeriodicTask
from dateutil.relativedelta import relativedelta
from rest_framework import status
from django.db.models import Count, Sum, F, Q ,Case ,When
from drf_spectacular.utils import extend_schema, extend_schema_view, OpenApiParameter, OpenApiTypes, inline_serializer
from rest_framework import serializers
import os
from django.conf import settings
from django.core.mail import EmailMultiAlternatives, get_connection

# Inline serializers for CEO Leads & Sales Pipeline metrics
class CEOSalesPipelineRequestSerializer(serializers.Serializer):
    start_date = serializers.DateField(required=False, allow_null=True)
    end_date = serializers.DateField(required=False, allow_null=True)

class CEOMetricItemSerializer(serializers.Serializer):
    Metric = serializers.CharField()
    Count = serializers.IntegerField()

class CEOSalesPipelineResponseDataSerializer(serializers.Serializer):
    SalesPipeline = CEOMetricItemSerializer(many=True)
    TotalLeads = serializers.IntegerField()
    ConvertedLeads = serializers.IntegerField()
    LeadConversionRate = serializers.CharField()
    NewLeadsThisMonth = serializers.IntegerField()
    NewLeadsLast7Days = serializers.IntegerField()

class CEOSalesPipelineResponseSerializer(serializers.Serializer):
    status = serializers.BooleanField()
    data = CEOSalesPipelineResponseDataSerializer()

# Inline serializers for Deal screen KPIs
class DealKPIsDataSerializer(serializers.Serializer):
    Total_Deals = serializers.IntegerField()
    Total_Pipeline_Value = serializers.FloatField()
    Won_Deals = serializers.IntegerField()
    Lost_Deals = serializers.IntegerField()

class DealKPIsResponseSerializer(serializers.Serializer):
    status = serializers.BooleanField()
    data = DealKPIsDataSerializer()

@extend_schema_view(
    get=extend_schema(
        summary="Retrieve a single qualified lead",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the qualified lead")
        ],
        responses={200: UserQualifiedLeadsSerializer, 400: OpenApiTypes.OBJECT}
    ),
    post=extend_schema(
        summary="Create a new qualified lead",
        request=UserQualifiedLeadsSerializer,
        responses={201: UserQualifiedLeadsSerializer, 400: OpenApiTypes.OBJECT}
    ),
    put=extend_schema(
        summary="Update an existing qualified lead",
        request=UserQualifiedLeadsSerializer,
        responses={200: UserQualifiedLeadsSerializer, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT}
    ),
    patch=extend_schema(
        summary="Partially update a qualified lead",
        request=UserQualifiedLeadsSerializer,
        responses={200: UserQualifiedLeadsSerializer, 400: OpenApiTypes.OBJECT}
    ),
    delete=extend_schema(
        summary="Delete a qualified lead",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the qualified lead to delete")
        ],
        responses={200: OpenApiTypes.STR, 400: OpenApiTypes.OBJECT}
    )
)
class UserQualifiedLeadsCRUD(APIView):

    def modify_content(self,template, user_details):
        print("user_details.username")
        # print("user_details.username", user_details)
        replacements = {
            "[Your Name]": user_details.username,
            "[Your Position/Title]": user_details.Designation,
            "[Your Company]": "Foyer Technology Private Limited",
            "[Contact Number]": user_details.PhoneNo,
            "[Email Address]": user_details.email,
            "[Website]": user_details.username,
            "[website link]": user_details.username,
            "[Contact Name]": "Sir/Madam",  # You need to provide the value for [Contact Name]
        }
        print("replacements",replacements)
        modified_content = template
        for placeholder, value in replacements.items():
            modified_content = modified_content.replace(placeholder, str(value))
        return modified_content

    def apply_Email_Action(self,payload,data):
        id1=data['id']
        email_id=payload['Email_Id']
        Tenant = get_current_tenant()
        user_details=User.objects.get(id=payload['Created_By'])
        try:
            modified=self.modify_content(payload['temp_obj']['Template_Content'],user_details)
        except Exception as e:
            print("Error",str(e))
        mail = UserMailConfiguration.objects.get(User_Id=payload['Created_By'])
        serializer = eval(JSONRenderer().render(UserMailConfigurationSerializer(mail).data))
        Mail= SendMailMeeting("Work Flow Mail",serializer['MailId'],payload['Email_Id'],
        modified,serializer['SMTPHost'],serializer['SMTPPort'],serializer['MailPassword'])
        print("Mail",Mail)
        if Mail == True:
            print("inside that one check it",payload)

            try:
                payload = {
                            "NotificationModule":"From Work Flow Rule",
                            "Notificationname": "Lead",
                            "NotificationMsg":f'Work Flow Rule Applied for this Lead record id is {id1} and Email Notification send to this Mail id '+f'{email_id}',
                            "Organization_Id":payload['Organization_Id'],
                            "Created_By":payload['Created_By'],
                            "Updated_By":payload['Created_By']
                        }
                print("payload",payload)
                ri=requests.post(
                        f'https://69.30.247.77:8000/{Tenant}/user/UserNotificationCRUD/',
                        data=json.dumps(payload),
                        headers={
                        'Content-Type': 'application/json',
                        "db":"crmuseradmin1"
                        },
                        timeout=30,
                        verify=False
                        )
                if ri:
                    print("Notification Created Successfully")
                else:
                    print(f"Error: {ri.status_code}, {ri.text}")
            except Exception as e:
                print("Error",str(e))

        else:
            print("Mail",Mail)

    def apply_Create_action(self,data, update_payload):
        print("Inside 4")
        print("update_payload",update_payload)
        Tenant = get_current_tenant()
        username=update_payload['Assign_toUsers']
        id=data['id']
        try:
            r=requests.post(
                            f'https://69.30.247.77:8000/{Tenant}/user/TaskCalendarCRUD/',
                            data=json.dumps(update_payload),
                            headers={
                            'Content-Type': 'application/json',
                            "db":"crmuseradmin1"
                            },
                            timeout=30,
                            verify=False
                        )

            print("r.status_code",r)
            if r:
                try:
                    print("inside that one")
                    payload = {
                            "NotificationModule":"From Work Flow Rule",
                            "Notificationname": "Lead",
                            "NotificationMsg":f'Work Flow Rule Applied for this Lead record id is {id} and Task Assigned for this user '+f'{username}',
                            "Organization_Id":data['Organization_Id'],
                            "Created_By":data['Created_By'],
                            "Updated_By":data['Updated_By']
                        }
                    ri=requests.post(
                        f'https://69.30.247.77:8000/{Tenant}/user/UserNotificationCRUD/',
                        data=json.dumps(payload),
                        headers={
                        'Content-Type': 'application/json',
                        "db":"crmuseradmin1"
                        },
                        timeout=30,
                        verify=False
                        )
                    if ri:
                        print("inside that one")
                    else:
                        print(f"Error: {ri.status_code}, {ri.text}")
                except Exception as e:
                    print("Error",str(e))
            else:
                print(f"Error: {r.status_code}, {r.text}")

        except Exception as e:
                print("Error",str(e))

    def apply_update_action(self,data, update_payload):
        print("inside 3")
        id1=data['id']
        Tenant = get_current_tenant()
        upd1 = UserQualifiedLeads.objects.get(id=data['id'])
        upd = UserQualifiedLeads.objects.filter(id=data['id'])
        updseri = json.loads(JSONRenderer().render(UserQualifiedLeadsSerializer(upd, many=True).data))[0]
        fi=[]
        val=[]
        if update_payload:
            for update_entry in update_payload:
                updated_field = update_entry['updatedfield']
                update_value = update_entry['updatevalue']
                if updated_field in updseri:
                    fi.append(updated_field)
                    val.append(update_value)
                    setattr(upd1, updated_field, update_value)
                    upd1.save()
                else:
                    print(f"Field {updated_field} not found in updseri.")
            upd = UserQualifiedLeads.objects.get(id=data['id'])
            updseri = UserQualifiedLeadsSerializer(upd)
            output = (JSONRenderer().render(updseri.data))
            print("updseri",output)
            if output:
                payload = {
                            "NotificationModule":"From Work Flow Rule",
                            "Notificationname": "Lead",
                            "NotificationMsg":f'Work Flow Rule Applied for this Leads Redord id is {id1} and the updated fields are '+''.join(fi)  +'& the updated values are '+''.join(val),
                            "Organization_Id":data['Organization_Id'],
                            "Created_By":data['Created_By'],
                            "Updated_By":data['Updated_By']
                        }
                try:
                    r=requests.post(
                        f'https://69.30.247.77:8000/{Tenant}/user/UserNotificationCRUD/',
                        data=json.dumps(payload),
                        headers={
                        'Content-Type': 'application/json',
                        "db":"crmuseradmin1"
                        },
                        timeout=30,
                        verify=False
                        )
                    if r:
                        print("inside that one")
                    else:
                        print(f"Error: {r.status_code}, {r.text}")
                except Exception as e:
                    print("Error",str(e))

            return output

    def calculate_new_datetime(self,base_datetime, condition):
        print("inside that one")
        if condition == "1 Days after":
            new_datetime = base_datetime + timedelta(days=1)
        elif condition == "1 Month after":
            new_datetime = base_datetime + timedelta(days=30)
        elif condition == "1 Week after":
            new_datetime = base_datetime + timedelta(weeks=1)
        else:
            # Handle other conditions if needed
            new_datetime = base_datetime

        return new_datetime

    def ScheduledActionDate(self,data,action_details,input):
        try:
                local_tz = pytz.timezone('Asia/Kolkata')
                try:
                    if input['Based_On_TimeField'] == "Created Time":
                        Created_Date=data['Created_Date']
                    else:
                        Created_Date=data['Updated_Date']
                    print("input['Time']",input['Based_On_TimeField'])
                    created_date1 = DT.datetime.strptime(Created_Date,"%Y-%m-%d")
                    print("created_date1",created_date1)
                    print("input['Excution_Time']",input['Excution_Time'])
                    Calculated_Date=self.calculate_new_datetime(created_date1,input['Excution_Time'])
                    print("Calculated_Date",Calculated_Date)
                    if input['Time'] == "Same as the Time in Created Time field" or  input['Time'] == "Same as the Time in Modified Time Time field":
                        Calculated_Date=Calculated_Date
                        return Calculated_Date
                    # elif input['Time'] == ""
                    else:
                        minutes=int(input['Time'].split(":")[0])
                        secs=int(input['Time'].split(":")[1])
                        Calculated_Date=Calculated_Date+timedelta(minutes=minutes)
                        Calculated_Date=Calculated_Date+timedelta(seconds=secs)
                        return Calculated_Date
                except Exception as e:
                    print("Error localizing the created date:", str(e))
        except Exception as e:
            print("Error",e)

    def apply_instant_action(self,data, action_details ,input=None):
        print("inside2")
        # logger.info(f"Task started with arguments: {data}, {action_details}")
        Tak = action_details
        for t in Tak:
            if t['Task_Type'] == "Update Field":
                if input != None:
                    print("input",input)
                    calculated=self.ScheduledActionDate(data,action_details,input)
                    print("calculated",calculated)
                    local_tz = pytz.timezone('Asia/Kolkata')
                    Recur=input['Recur']
                    print("Recur",Recur)
                    try:
                        while True:
                            current_date_time = DT.datetime.now(local_tz)
                            print("current_date_time", current_date_time)
                            scheduled_time = calculated
                            print("scheduled_time", scheduled_time)

                            if Recur == "Once":
                                payload = t['Update_Payload']['modifiedupdate']
                                # schedule_Date(scheduled_time,data,payload)
                                print("payload",payload)
                                schedule_Date1(scheduled_time,data,payload)
                                # self.apply_update_action(data, payload)
                                break

                            elif Recur == "Every Week" :
                                payload = t['Update_Payload']['modifiedupdate']
                                # self.apply_update_action(data, payload)
                                schedule_Date1(scheduled_time,data,payload)
                                calculated += DT.timedelta(weeks=1)
                                break
                            elif Recur == "Every Month" :
                                payload = t['Update_Payload']['modifiedupdate']
                                # self.apply_update_action(data, payload)
                                schedule_Date1(scheduled_time,data,payload)
                                calculated += relativedelta(months=1)
                                break

                            elif Recur == "Every Year" :
                                payload = t['Update_Payload']['modifiedupdate']
                                # self.apply_update_action(data, payload)
                                schedule_Date1(scheduled_time,data,payload)
                                calculated += relativedelta(years=1)
                                break

                            time.sleep(10)

                    except Exception as e:
                        print("Error localizing the created date:", str(e))


                else:
                    payload = t['Update_Payload']['modifiedupdate']
                    return self.apply_update_action(data, payload)

            elif t['Task_Type'] == "Create Task":
                # print("Create Task", t['Task_Payload'])
                if input != None:
                    calculated=self.ScheduledActionDate(data,action_details,input)
                    print("calculated",calculated)
                    local_tz = pytz.timezone('Asia/Kolkata')
                    Recur=input['Recur']
                    print("Recur",Recur)
                    try:
                        while True:
                            current_date_time = DT.datetime.now(local_tz)
                            scheduled_time = calculated
                            print("scheduled_time", scheduled_time)
                            print("current_date_time", current_date_time)

                            if Recur == "Once" :
                                payload = t['Task_Payload']
                                print("payload",payload)
                                schedule_Date_CreateTask1(scheduled_time,data, payload)
                                break

                            elif Recur == "Every Week" :
                                payload = t['Task_Payload']
                                schedule_Date_CreateTask1(scheduled_time,data, payload)
                                calculated += DT.timedelta(weeks=1)
                                break

                            elif Recur == "Every Month":
                                payload = t['Task_Payload']
                                schedule_Date_CreateTask1(scheduled_time,data, payload)
                                calculated += relativedelta(months=1)
                                break

                            elif Recur == "Every Year":
                                payload = t['Task_Payload']
                                schedule_Date_CreateTask1(scheduled_time,data, payload)
                                calculated += relativedelta(years=1)
                                break
                            time.sleep(10)

                    except Exception as e:
                        print("Error localizing the created date:", str(e))


                else:
                    payload = t['Task_Payload']
                    return self.apply_Create_action(data, payload)

            else:
                print("Email Notification")
                if t['Task_Type'] == "Email Notification":
                    if input != None:
                        print("input",input)
                        calculated=self.ScheduledActionDate(data,action_details,input)
                        print("calculated",calculated)
                        local_tz = pytz.timezone('Asia/Kolkata')
                        Recur=input['Recur']
                        print("Recur",Recur)
                        try:
                            while True:
                                current_date_time = DT.datetime.now(local_tz)
                                print("current_date_time", current_date_time)
                                scheduled_time = calculated
                                print("scheduled_time", scheduled_time)

                                if Recur == "Once":
                                    payload = t['Email_Payload']
                                    # schedule_Date(scheduled_time,data,payload)
                                    print("payload",payload)
                                    schedule_EmailTask1(scheduled_time,payload,data)
                                    # self.apply_update_action(data, payload)
                                    break

                                elif Recur == "Every Week" :
                                    payload = t['Email_Payload']
                                    # self.apply_update_action(data, payload)
                                    schedule_EmailTask1(scheduled_time,payload,data)
                                    calculated += DT.timedelta(weeks=1)
                                    break
                                elif Recur == "Every Month" :
                                    payload = t['Email_Payload']
                                    # self.apply_update_action(data, payload)
                                    schedule_EmailTask1(scheduled_time,payload,data)
                                    calculated += relativedelta(months=1)
                                    break

                                elif Recur == "Every Year" :
                                    payload = t['Email_Payload']
                                    # self.apply_update_action(data, payload)
                                    schedule_EmailTask1(scheduled_time,payload,data)
                                    calculated += relativedelta(years=1)
                                    break

                                time.sleep(10)

                        except Exception as e:
                            print("Error localizing the created date:", str(e))

                    else:
                        print("Inside Email Notification")
                        payload = t['Email_Payload']
                        self.apply_Email_Action(payload,data)

    def apply_condition(self,entry, data, differences=None):
        selected_field = entry['selectedfield']
        print("selected_field",selected_field)
        entered_value = entry['enterfield']
        # print("entered_value",entered_value)
        comparison_operator = entry['modifiedfield']
        print("comparison_operator",comparison_operator)
        if differences:
            actual_value = differences.get(selected_field, '')
        else:
            # print("data",data)
            actual_value = data.get(selected_field, '')
            # print("actual_value",actual_value)

        if (
            (comparison_operator.lower() == 'any value') or
            (comparison_operator.lower() == 'the value' and str(actual_value) == entered_value) or
            (comparison_operator.lower() == 'a value containing' and entered_value in str(actual_value)) or
            (comparison_operator.lower() == 'a value start with' and str(actual_value).startswith(entered_value)) or
            (comparison_operator.lower() == 'a value ends with' and str(actual_value).endswith(entered_value)) or
            (comparison_operator == 'is' and str(actual_value) == entered_value) or
            (comparison_operator == 'isnt' and str(actual_value) != entered_value) or
            (comparison_operator == 'contain' and entered_value in str(actual_value)) or
            (comparison_operator == 'startwith' and str(actual_value).startswith(entered_value)) or
            (comparison_operator == 'endswith' and str(actual_value).endswith(entered_value))
        ):
            print("actual_value",actual_value)
            return actual_value
        else:
            return None

    def apply_workflow_rule(self,data, workflow_rule):
        # print("inside 1",workflow_rule['Based_on_Record_Details'])
        for k in workflow_rule['Based_on_Record_Details']:
            if k['Record_Type'] == "Create" or k['Record_Type'] == "Create or Edit":
                if k['Conditon_Creteria'] == "Leads matching certain conditions":
                    filtered_data = {}
                    for entry in k['Create_Specific_Field']:
                            result = self.apply_condition(entry, data)
                            if result is not None:
                                selected_field = entry['selectedfield']
                                filtered_data[selected_field] = result
                                print("filtered_data",filtered_data)
                            else:
                                return data
                    if filtered_data:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data, workflow_rule['Action_Details'])
                        else:
                            print("inisde schedule")
                            for sh in workflow_rule['Action_Details']:
                                scheduled=sh['ScheduledDate'].replace("T"," ")
                                print("scheduled",scheduled)
                                scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                schedule_mail1(scheduled_datetime,data,workflow_rule['Action_Details'])
                    else:
                        return data
                else:
                    if workflow_rule['Actions'] == "Instant Action":
                        return self.apply_instant_action(data, workflow_rule['Action_Details'])
                    else:
                        for sh in workflow_rule['Action_Details']:
                            scheduled=sh['ScheduledDate'].replace("T"," ")
                            print("scheduled",scheduled)
                            scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                            schedule_mail1(scheduled_datetime,data,workflow_rule['Action_Details'])
            else:
                print("Edit",k['Record_Type'])

    def WorkFlowFunction(self,data):
        try:
            # print("data", data)
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Leads"]
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        self.apply_workflow_rule(data, action)
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        print("check2")
                    elif action['Action_Basedon_Score'] == "Action_Basedon_Score":
                        print("check3")
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def apply_workflow_ruleEdit(self,data, workflow_rule, data2):
        for k in workflow_rule['Based_on_Record_Details']:
            if k['Record_Type'] in ["Create", "Delete", "Create or Edit"]:
                print("check")
            else:
                differences = {key: data2.get(key) for key, value1 in data.items() if value1 != data2.get(key)}
                print("Differences", differences)
                if k['Field_Type'].lower() == "any field gets method":
                    if k['Conditon_Creteria'] == "Leads matching certain conditions":
                        print("inside edit")
                        filtered_data = {}
                        for entry in k['Create_Specific_Field']:
                            result = self.apply_condition(entry, data2)
                            if result is not None:
                                selected_field = entry['selectedfield']
                                filtered_data[selected_field] = result
                                print("filtered_data",filtered_data)
                            else:
                                return data2

                        if filtered_data:
                            if workflow_rule['Actions'] == "Instant Action":
                                return self.apply_instant_action(data2, workflow_rule['Action_Details'])
                            else:
                                for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mail1(scheduled_datetime,data2,workflow_rule['Action_Details'])

                        else:
                            return data2
                    else:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data2, workflow_rule['Action_Details'])
                        else:
                            for sh in workflow_rule['Action_Details']:
                                scheduled=sh['ScheduledDate'].replace("T"," ")
                                print("scheduled",scheduled)
                                scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                schedule_mail1(scheduled_datetime,data2,workflow_rule['Action_Details'])

                elif k['Field_Type'].lower() == "specific field(s) gets method":
                    if differences:
                        specific_filter = {}
                        for entry in k['Edit_Extra_Condition']:
                            result = self.apply_condition(entry, data, differences=differences)
                            print("result",result)
                            if result is not None:
                                selected_field = entry['selectedfield']
                                specific_filter[selected_field] = result
                            else:
                                return data2
                        print("Specific filter:", specific_filter)
                        if specific_filter:
                            if k['Conditon_Creteria'] == "Leads matching certain conditions":
                                filtered_data = {}
                                for entry in k['Create_Specific_Field']:
                                    result = self.apply_condition(entry, data2)
                                    if result is not None:
                                        selected_field = entry['selectedfield']
                                        filtered_data[selected_field] = result
                                        print("filtered_data",filtered_data)
                                    else:
                                        return data2

                                if filtered_data:
                                    if workflow_rule['Actions'] == "Instant Action":
                                        return self.apply_instant_action(data2, workflow_rule['Action_Details'])
                                    else:
                                        for sh in workflow_rule['Action_Details']:
                                            scheduled=sh['ScheduledDate'].replace("T"," ")
                                            print("scheduled",scheduled)
                                            scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                            schedule_mail1(scheduled_datetime,data2,workflow_rule['Action_Details'])
                                else:
                                    return data2
                            else:
                                if workflow_rule['Actions'] == "Instant Action":
                                    return self.apply_instant_action(data2, workflow_rule['Action_Details'])
                                else:
                                    for sh in workflow_rule['Action_Details']:
                                            scheduled=sh['ScheduledDate'].replace("T"," ")
                                            print("scheduled",scheduled)
                                            scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                            schedule_mail1(scheduled_datetime,data2,workflow_rule['Action_Details'])
                    else:
                        print("No Difference")

    def WorkFlowFunctionEdit(self,data,data2):
        try:
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Leads"]
            # print("module",module)
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        self.apply_workflow_ruleEdit(data,action,data2)
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        print("check2")
                    elif action['Action_Basedon_Score'] == "Action_Basedon_Score":
                        print("check3")
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def apply_workflow_rule_Delete(self,data, workflow_rule):
        # print("inside 1",workflow_rule['Based_on_Record_Details'])
        for k in workflow_rule['Based_on_Record_Details']:
            if k['Record_Type'] == "Delete":
                if k['Conditon_Creteria'] == "Leads matching certain conditions":
                    filtered_data = {}
                    for entry in k['Create_Specific_Field']:
                            result = self.apply_condition(entry, data)
                            if result is not None:
                                selected_field = entry['selectedfield']
                                filtered_data[selected_field] = result
                                print("filtered_data",filtered_data)
                            else:
                                return data
                    if filtered_data:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data, workflow_rule['Action_Details'])
                        else:
                            print("Sheduled")
                    else:
                        return data
                else:
                    if workflow_rule['Actions'] == "Instant Action":
                        return self.apply_instant_action(data, workflow_rule['Action_Details'])
                    else:
                        print("Sheduled")
            else:
                print("Edit",k['Record_Type'])

    def WorkFlowFunctionDelete(self,data):
        try:
            # print("data", data)
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Leads"]
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        self.apply_workflow_rule_Delete(data, action)
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        print("check2")
                    elif action['Action_Basedon_Score'] == "Action_Basedon_Score":
                        print("check3")

        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

# Based on the Created Time

    def apply_workflow_rule_Date(self,data, workflow_rule):
        try:
            # print("check")
            for i in workflow_rule['Based_on_Action_DateDetails']:
                # print("Based_On_TimeField",i['Based_On_TimeField'])
                if i['Based_On_TimeField'] == "Created Time":
                    if i['Conditon_Creteria'] == "Leads matching certain conditions":
                        filtered_data = {}
                        for entry in i['Create_Specific_Field']:
                                result = self.apply_condition(entry, data)
                                if result is not None:
                                    selected_field = entry['selectedfield']
                                    filtered_data[selected_field] = result
                                    # print("filtered_data",filtered_data)
                                else:
                                    return data
                        if filtered_data:
                            if workflow_rule['Actions'] == "Instant Action":
                                print("Excution_Time",i['Excution_Time'],i['Time'],i['Recur'])
                                return self.apply_instant_action(data, workflow_rule['Action_Details'] ,input=i)
                            else:
                                for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mail1(scheduled_datetime,data,workflow_rule['Action_Details'])
                        else:
                            return data
                    else:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data, workflow_rule['Action_Details'])
                        else:
                            for sh in workflow_rule['Action_Details']:
                                scheduled=sh['ScheduledDate'].replace("T"," ")
                                print("scheduled",scheduled)
                                scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                schedule_mail1(scheduled_datetime,data,workflow_rule['Action_Details'])
                else:
                    print("Based on the Updated Field")
        except Exception as e:
            output =JSONRenderer().render({"Error":str(e)})
            return HttpResponse(output, content_type='application/json',status=status.HTTP_400_BAD_REQUEST)

# Based on the Updated Time

    def apply_workflow_rule_UpdateDate(self,data, workflow_rule):
        try:
            # print("check")
            for i in workflow_rule['Based_on_Action_DateDetails']:
                print("Based_On_TimeField",i['Based_On_TimeField'])
                if i['Based_On_TimeField'] == "Modified Time":
                    if i['Conditon_Creteria'] == "Leads matching certain conditions":
                        print("inside the modified Time")
                        filtered_data = {}
                        for entry in i['Create_Specific_Field']:
                                result = self.apply_condition(entry, data)
                                if result is not None:
                                    selected_field = entry['selectedfield']
                                    filtered_data[selected_field] = result
                                    # print("filtered_data",filtered_data)
                                else:
                                    return data
                        if filtered_data:
                            if workflow_rule['Actions'] == "Instant Action":
                                print("Excution_Time",i['Excution_Time'],i['Time'],i['Recur'])
                                return self.apply_instant_action(data, workflow_rule['Action_Details'] ,input=i)
                            else:
                                for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mail1(scheduled_datetime,data,workflow_rule['Action_Details'],input=i)
                        else:
                            return data
                    else:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data, workflow_rule['Action_Details'])
                        else:
                            for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mail1(scheduled_datetime,data,workflow_rule['Action_Details'])


                else:
                    print("Created Time")

        except Exception as e:
            output =JSONRenderer().render({"Error":str(e)})
            return HttpResponse(output, content_type='application/json',status=status.HTTP_400_BAD_REQUEST)

# Based on the Action Created and Updated Time

    def WorkFlowFunctionActionDate(self,data):
        try:
            # print("data", data)
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Leads"]
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        print("Check")
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        self.apply_workflow_rule_Date(data, action)
                    elif action['Action_Basedon_Score'] == "Action_Basedon_Score":
                        print("check3")
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def WorkFlowFunctionActionupdateDate(self,data):
        try:
            # print("data", data)
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Leads"]
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        print("Check")
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        self.apply_workflow_rule_UpdateDate(data, action)
                    elif action['Action_Basedon_Score'] == "Action_Basedon_Score":
                        print("check3")
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


# Lead Score Rule

    def apply_workflow_rule_Score(self,workflow_rule,data=None):
        try:
            print("workflow_rule_score",workflow_rule)
            for k in workflow_rule['Based_onthe_ScoreDetails']:
                print("workflow_rule",k)
                if k['Conditon_Creteria'] == "Leads matching certain conditions":
                    filtered_data={}
                    for entry in k['Create_Specific_Field']:
                        result=self.apply_condition(entry,data)
                        print(result)
                        try:
                            if result is not None:
                                    selected_field = entry['selectedfield']
                                    print("selected_field",selected_field)
                                    filtered_data[selected_field] = result
                                    print("filtered_data",filtered_data)
                            else:
                                print("Check the Data")
                        except Exception as e:
                            print("excetion Error",str(e))
                    if filtered_data:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data, workflow_rule['Action_Details'])
                        else:
                            for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mail1(scheduled_datetime,data,workflow_rule['Action_Details'],input=i)
                    else:
                        return data
                else:
                    if workflow_rule['Actions'] == "Instant Action":
                        return self.apply_instant_action(data, workflow_rule['Action_Details'])
                    else:
                        for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mail1(scheduled_datetime,data,workflow_rule['Action_Details'])

        except Exception as e:
            output =JSONRenderer().render({"Error":str(e)})
            return HttpResponse(output, content_type='application/json',status=status.HTTP_400_BAD_REQUEST)


    def WorkFlowFunctionActionScore(self,data=None):
        try:
            # print("data", data)
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Leads"]
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        print("Check")
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        print("Check 2")
                    elif action['Action_Basedon_Score'] == "Action Based on the Score":
                        print("check3")
                        self.apply_workflow_rule_Score(action,data)

        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def CreateStudentCred(self, lead_id):
        print("📥 CreateStudentCred called with lead_id:", lead_id)
        try:
            data = self.request.data
            lead = UserQualifiedLeads.objects.get(id=lead_id, Is_Deleted=False)
            Tenant = get_current_tenant()

            # --------------------------------------------------
            # ✅ Fetch Default LEAD Module Mail Configuration
            # --------------------------------------------------
            mail_config = UserModuleMailConfiguration.objects.filter(
                MailModuleType__iexact="Lead"
            ).first()

            if not mail_config:
                return Response({"error": "No LEAD mail configuration exists in system."},
                    status=status.HTTP_400_BAD_REQUEST)

            # LEAD module mapped user
            model = mail_config.User_Id

            # --------------------------------------------------
            # ✅ Create LeadEmailTracking
            # --------------------------------------------------
            tracking = LeadEmailTracking.objects.create(
                Lead_Id=lead,
                Lead_Name=lead.LeadFirstName,
                Lead_Owner_Id=model
            )

            # --------------------------------------------------
            # YES / NO Links
            # --------------------------------------------------
            yes_link = f"https://backend.crmfarm.app/{Tenant}/email/open/{tracking.id}/?action=yes"
            no_link = f"https://backend.crmfarm.app/{Tenant}/email/open/{tracking.id}/?action=no"

            subject = "Register Now for Admission – Secure Your Seat Today!"

            # --------------------------------------------------
            # ❗ YOUR TEMPLATE (UNCHANGED)
            # --------------------------------------------------
            body = f"""
            <html>
                <head>
                <style>
            .email-container {{
                font-family: Arial, sans-serif;
                color: #333;
                padding: 20px;
                border: 1px solid #E0E0E0;
                background-color: #F9F9F9;
                max-width: 600px;
                margin: auto;
                border-radius: 8px;
            }}
            .header {{
                background-color: #4CAF50;
                color: white;
                padding: 10px;
                text-align: center;
                border-radius: 8px 8px 0 0;
            }}
            .content {{
                padding: 20px;
            }}
            .footer {{
                margin-top: 20px;
                font-size: 12px;
                color: #777;
                text-align: center;
            }}
        </style>
        </head>
                <body>
                    <div class="email-container">
                        <div class="header">
                            <h2>Welcome to CRMFarm! 👋</h2>
                        </div>
                        <div class="content">
                            <p>Dear <strong>{lead.LeadFirstName}</strong>,</p>
                            <p>Greetings from:{data['CompanyName']}</p>
                            <p>We’re excited to have you on board.</p>
                            <p>CRMFarm is designed to help you manage your customers, streamline your operations, and grow your business more efficiently—all from one powerful platform.</p>
                            <br/><br/>
                            <p>Why choose: {data['CompanyName']}?</p>
                            <p>✅ Manage leads and customers effortlessly</p>
                            <p>✅ Track activities and sales in real time</p>
                            <p>✅ Improve team productivity and collaboration</p>
                            <p>✅ Make smarter decisions with clear insights</p>
                            <br/><br/>
                            <p><strong>Your details:</strong></p>

                            <table cellpadding="6" cellspacing="0" style="border-collapse: collapse;">
                                <tr>
                                    <td><strong>Lead Name</strong></td>
                                    <td>: {lead.LeadFirstName} {lead.LeadLastName}</td>
                                </tr>
                                <tr>
                                    <td><strong>Email</strong></td>
                                    <td>: {lead.EmailId}</td>
                                </tr>
                                <tr>
                                    <td><strong>Phone No</strong></td>
                                    <td>: {lead.PhoneNo}</td>
                                </tr>
                            </table>

                            <br>

                            <p><strong>Please confirm that the above details are correct:</strong></p>

                            <table cellpadding="0" cellspacing="0">
                            <tr>
                                <td>
                                <a href="{yes_link}"
                                    style="
                                    display:inline-block;
                                    padding:8px 14px;
                                    background-color:#28a745;
                                    color:#ffffff;
                                    text-decoration:none;
                                    border-radius:4px;
                                    font-size:14px;
                                    font-weight:600;
                                    ">
                                    YES
                                </a>
                                </td>

                                <td style="padding-left:8px;">
                                <a href="{no_link}"
                                    style="
                                    display:inline-block;
                                    padding:8px 14px;
                                    background-color:#dc3545;
                                    color:#ffffff;
                                    text-decoration:none;
                                    border-radius:4px;
                                    font-size:14px;
                                    font-weight:600;
                                    ">
                                    NO
                                </a>
                                </td>
                            </tr>
                            </table>

                        </div>

                        <div class="footer">
                            <strong>Warm regards,</strong>
                            <p>{model.first_name}</p>
                            <p>{model.Designation}</p>
                            <p>{model.PhoneNo}</p>
                        </div>
                    </div>
                </body>
            </html>
            """

            # --------------------------------------------------
            # ✅ Send Mail (From LEAD Module Config)
            # --------------------------------------------------
            response = SendMailStudentCredentials(
                subject=subject,
                From=mail_config.MailId,
                To=lead.EmailId,
                Body=body,
                Host=str(mail_config.SMTPHost),
                Port=str(mail_config.SMTPPort),
                Password=str(mail_config.MailPassword)
            )

            print("📤 Mail Send Response:", response)

            # --------------------------------------------------
            # ✅ Update Email_sent Status
            # --------------------------------------------------
            if response and response.get("success", True):
                tracking.Email_sent = True
                tracking.Email_sent_at = now()
                tracking.save()

            return Response({"message": "Mail processed."}, status=status.HTTP_200_OK)

        except Exception as e:
            import traceback
            traceback.print_exc()
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def userqualifiedleads_whatsapp_template(self, lead_id):
        try:
            import requests

            lead = UserQualifiedLeads.objects.get(id=lead_id)

            name = lead.LeadFirstName or ""
            country_code = (lead.MobileCountry_Id or "").replace("+", "").strip()
            phone = (lead.PhoneNo or "").strip()
            if not phone:
                print("❌ WhatsApp Failed: No phone number")
                return {"status": "failed", "reason": "No phone number"}

            if not country_code:
                print("❌ WhatsApp Failed: Missing country code")
                return {"status": "failed", "reason": "Missing country code"}

            full_phone = f"{country_code}{phone}"

            headers = {
                "Authorization": f"Bearer {Whatsapp_Access_Token}",
                "Content-Type": "application/json"
            }

            payload = {
                "messaging_product": "whatsapp",
                "to": full_phone,
                "type": "template",
                "template": {
                    "name": "create_new_lead",
                    "language": {"code": "en"},
                    "components": [
                        {
                            "type": "body",
                            "parameters": [
                                {"type": "text", "text": name},        # {{1}}
                                {"type": "text", "text": name},        # {{2}}
                                {"type": "text", "text": full_phone}   # {{3}}
                            ]
                        }
                    ]
                }
            }

            # API Call
            response = requests.post(Whatsapp_URL, headers=headers, json=payload)

            print("📤 WhatsApp API Called")
            print("PHONE:", full_phone)
            print("STATUS CODE:", response.status_code)

            res_data = response.json()

            # ✅ Success Case
            if response.status_code == 200 and "messages" in res_data:
                message_id = res_data["messages"][0].get("id")

                print("✅ WhatsApp Message Sent Successfully")
                return {
                    "status": "success",
                    "message_id": message_id
                }

            # ❌ Failure Case
            else:
                error_msg = res_data.get("error", {}).get("message", "Unknown error")

                print("❌ WhatsApp Message Failed")
                print("Error:", error_msg)

                return {
                    "status": "failed",
                    "error": error_msg
                }

        except UserQualifiedLeads.DoesNotExist:
            print("❌ WhatsApp Failed: Lead not found")
            return {"status": "failed", "reason": "Lead not found"}

        except Exception as e:
            print("❌ WhatsApp Exception:", str(e))
            return {"status": "error", "message": str(e)}

    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            last_lead = UserQualifiedLeads.objects.order_by('id').last()
            next_number = 1

            if last_lead:
                try:
                    next_number = int(last_lead.LeadId[3:]) + 1
                except:
                    pass  # fallback to 1 if format is wrong

            # Keep generating until unique
            while True:
                new_lead_id = f"LEA{str(next_number).zfill(9)}"
                if not UserQualifiedLeads.objects.filter(LeadId=new_lead_id).exists():
                    data['LeadId'] = new_lead_id
                    break
                next_number += 1

            if 'Currency' in data:
                lead_json = data.get('Lead_Json') or {}
                if not isinstance(lead_json, dict):
                    lead_json = {}
                lead_json['currency'] = data.get('Currency')
                data['Lead_Json'] = lead_json

            serialize = UserQualifiedLeadsSerializer(data=data)
            if serialize.is_valid():
                saved_instance=serialize.save()
                

                try:
                    from CRMUserAdmin.workflow_engine import trigger_crm_workflow
                    trigger_crm_workflow(instance=saved_instance, event_type='Create')
                except Exception as wfe:
                    import logging
                    logging.getLogger(__name__).error(f'Workflow trigger failed: {str(wfe)}')
                lead_id = saved_instance.id
                cred_response = self.CreateStudentCred(lead_id)
                self.userqualifiedleads_whatsapp_template(lead_id)  #added newly
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            else:
                output = JSONRenderer().render(serialize.errors)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)



    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            headers=request.headers
            id = data['id']
            module = UserQualifiedLeads.objects.select_related('Lead_Owner_Id', 'Created_By', 'Updated_By').get(id=id)
            serializer = UserQualifiedLeadsSerializer(module)
            output = JSONRenderer().render(serializer.data)
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, *args, **kwargs):
        try:
            data = request.data
            id = data.get("id")
            if not id:
                return HttpResponse(
                    JSONRenderer().render({"Error": "id is required"}),
                    content_type="application/json",
                    status=status.HTTP_400_BAD_REQUEST)
            try:
                module = UserQualifiedLeads.objects.get(id=id)
            except UserQualifiedLeads.DoesNotExist:
                return HttpResponse(
                    JSONRenderer().render({"Error": "Lead not found"}),
                    content_type="application/json",
                    status=status.HTTP_404_NOT_FOUND)
            # Old data for workflow comparison
            old_serializer = UserQualifiedLeadsSerializer(module)
            # Handle Base64 File
            if data.get("File"):
                file_data = str(data.get("File"))
                if file_data.startswith("data:"):
                    try:
                        _, file_data = file_data.split(";base64,")
                        # Fix Base64 padding
                        missing_padding = len(file_data) % 4
                        if missing_padding:
                            file_data += "=" * (4 - missing_padding)
                        data["File"] = ContentFile(
                            base64.b64decode(file_data),
                            name=data.get("FileName", "upload_file"))
                    except Exception as e:
                        return HttpResponse(
                            JSONRenderer().render(
                                {"Error": f"Invalid file data. {str(e)}"}),
                            content_type="application/json",
                            status=status.HTTP_400_BAD_REQUEST)
            else:
                # Remove File field if not updating it
                data.pop("File", None)

            if 'Currency' in data:
                lead_json = data.get('Lead_Json') or getattr(module, 'Lead_Json', {}) or {}
                if not isinstance(lead_json, dict):
                    lead_json = {}
                lead_json['currency'] = data.get('Currency')
                data['Lead_Json'] = lead_json

            serializer = UserQualifiedLeadsSerializer(instance=module,data=data,partial=True)
            if serializer.is_valid():
                serializer.save()
                new_data = serializer.data
                # Workflow functions
                self.WorkFlowFunctionEdit(old_serializer.data, new_data)
                self.WorkFlowFunctionActionupdateDate(new_data)
                return HttpResponse(
                    JSONRenderer().render(new_data),
                    content_type="application/json",
                    status=status.HTTP_200_OK)
            return HttpResponse(
                JSONRenderer().render(serializer.errors),
                content_type="application/json",
                status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return HttpResponse(
                JSONRenderer().render({"Error": str(e)}),
                content_type="application/json",
                status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request, *args, **kwargs):
        try:
            data=request.data
            id=data['id']
            module=UserQualifiedLeads.objects.get(id=id)
            seri = UserQualifiedLeadsSerializer(module)
            if data['File'] != '':
                decoded_data = base64.b64decode((data['File']))
                data['File'] = ContentFile(decoded_data, name=data['FileName'])
            print("seri",seri.data)
            seri=UserQualifiedLeadsSerializer(module,data=data,partial=True)
            if seri.is_valid():
                seri.save()
                return HttpResponse(JSONRenderer().render(seri.data) ,content_type='application/json')
            return HttpResponse(JSONRenderer().render(seri.errors), status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:

            output=JSONRenderer().render({"Error":str(e)})
            return HttpResponse(output,content_type="application/json",status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, *args, **kwargs):
        try:
            db=request.headers
            data=request.query_params
            # data = request
            id = data['id']
            module1 = UserQualifiedLeads.objects.get(id=id)
            seri = UserQualifiedLeadsSerializer(module1)
            print("seri",seri.data)
            module = UserQualifiedLeads.objects.get(id=id).delete()
            self.WorkFlowFunctionDelete(seri.data)
            output = JSONRenderer().render("Deleted Successfully")
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

@extend_schema_view(
    get=extend_schema(
        summary="List all qualified leads",
        parameters=[
            OpenApiParameter(name='Lead_Status', type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, required=False, description="Filter by Lead Status")
        ]
    )
)
class UserQualifiedLeadsList(ListAPIView):
    queryset = UserQualifiedLeads.objects.all()
    serializer_class = UserQualifiedLeadsSerializer
    def get_queryset(self):
        db = self.request.headers
        data = self.request.query_params
        module = UserQualifiedLeads.objects.filter(
            Q(Is_Deleted=False))
        Lead_Status = data.get("Lead_Status", "")
        if Lead_Status:
            module = module.filter(
                Lead_Status=Lead_Status)
        module = module.order_by('-id')
        return module

@extend_schema_view(
    get=extend_schema(
        summary="Search qualified leads",
        parameters=[
            OpenApiParameter(name='search', type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, required=True, description="Search term (first name, last name, phone, email, company, city, state, country, source)")
        ]
    )
)
class UserQualifiedLeadsSearch(ListAPIView):
    queryset=UserQualifiedLeads.objects.all()
    serializer_class = UserQualifiedLeadsSerializers

    def get_queryset(self):
        data = self.request.query_params
        search = data.get("search", "")
        queryset = UserQualifiedLeads.objects.filter(
            Q(Is_Deleted=False),
            (
                Q(LeadId__icontains=search) |
                Q(Ratings__icontains=search) |
                Q(Tags__icontains=search) |
                Q(Source_Details__icontains=search) |
                Q(Notes__icontains=search) |
                Q(Prefered_Contact_Method__icontains=search) |
                Q(Fax__icontains=search) |
                Q(LinkedIn_Profile__icontains=search) |
                Q(Twitter_Profile__icontains=search) |
                Q(Date_Of_Birth__icontains=search) |
                Q(Mobile_No__icontains=search) |
                Q(Salutation__icontains=search) |
                Q(LeadFirstName__icontains=search) |
                Q(LeadLastName__icontains=search) |
                Q(FileName__icontains=search) |
                Q(LeadType__icontains=search) |
                Q(Pincode__icontains=search) |
                Q(CompanyName__icontains=search) |
                Q(PhoneNo__icontains=search) |
                Q(EmailId__icontains=search) |
                Q(WebsiteURL__icontains=search) |
                Q(BuildingDoorNo__icontains=search) |
                Q(StreetName__icontains=search) |
                Q(AreaName__icontains=search) |
                Q(City__icontains=search) |
                Q(State__icontains=search) |
                Q(Country__icontains=search) |
                Q(LeadSource__icontains=search) |
                Q(LeadScore__icontains=search) |
                Q(Lead_Stage__icontains=search) |
                Q(Recommaned_Action__icontains=search) |
                Q(Lead_Status__icontains=search) |
                Q(LifeCycleStage__icontains=search) |
                Q(Maps__icontains=search) |
                Q(LeadDescription__icontains=search) |
                Q(Lead_Owner__icontains=search) |
                Q(Job_Title__icontains=search) |
                Q(Job_Role__icontains=search) |
                Q(Designation__icontains=search) |
                Q(Yrs_of_Experience__icontains=search) |
                Q(LeadNoOfEmployees__icontains=search) |
                Q(Lead_Industry__icontains=search) |
                Q(LeadCompanyTurnOver__icontains=search) |
                Q(Head_Quarter__icontains=search) |
                Q(LeadLocation__icontains=search) |
                Q(Year_of_Founded__icontains=search) |
                Q(Organization_structure__icontains=search) |
                Q(Budget_Availability__icontains=search) |
                Q(Budget__icontains=search) |
                Q(Level_of_detail_provided__icontains=search) |
                Q(Previous_purchases__icontains=search) |
                Q(Campaign_Id__icontains=search) |
                Q(ContactId__icontains=search) |
                Q(MobileCountry_Id__icontains=search) |
                Q(LeadGrowth__icontains=search) |
                Q(prediction__icontains=search)
            )
        ).order_by("-id")

        return queryset

@extend_schema_view(
    post=extend_schema(
        summary="Get CEO Leads & Sales Pipeline metrics",
        request=CEOSalesPipelineRequestSerializer,
        responses={200: CEOSalesPipelineResponseSerializer, 400: OpenApiTypes.OBJECT}
    )
)
class CEO_LeadsSalesPipeline(APIView):
    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            lead_qs = UserQualifiedLeads.objects.filter(
                Is_Deleted=False
            )

            deal_qs = Deal.objects.filter(
                Is_Deleted=False
            )

            start_date = data.get("start_date")
            end_date = data.get("end_date")

            if start_date and end_date:

                lead_qs = lead_qs.filter(
                    Created_Date__date__range=[start_date, end_date]
                )

                deal_qs = deal_qs.filter(
                    Created_Date__date__range=[start_date, end_date]
                )

            sales_pipeline = []

            # Total Leads
            total_leads = lead_qs.count()

            sales_pipeline.append({
                "Metric": "Leads",
                "Count": total_leads
            })

            # Lead Status Counts
            lead_status_data = (
                lead_qs
                .values("Lead_Status")
                .annotate(CountValue=Count("id"))
                .order_by("Lead_Status")
            )

            for item in lead_status_data:

                sales_pipeline.append({
                    "Metric": item["Lead_Status"] if item["Lead_Status"] else "Unknown",
                    "Count": item["CountValue"]
                })

            # Deal Stage Counts
            deal_stage_data = (
                deal_qs
                .values("Deal_Stage")
                .annotate(CountValue=Count("id"))
                .order_by("Deal_Stage")
            )

            for item in deal_stage_data:

                sales_pipeline.append({
                    "Metric": item["Deal_Stage"] if item["Deal_Stage"] else "Unknown",
                    "Count": item["CountValue"]
                })

            # Deal Type Counts
            deal_type_data = (
                deal_qs
                .values("Deal_Type")
                .annotate(CountValue=Count("id"))
                .order_by("Deal_Type")
            )

            won_count = 0

            for item in deal_type_data:

                sales_pipeline.append({
                    "Metric": item["Deal_Type"] if item["Deal_Type"] else "Unknown",
                    "Count": item["CountValue"]
                })

                if item["Deal_Type"] and str(item["Deal_Type"]).lower() == "won":
                    won_count = item["CountValue"]

            # Lead Conversion Rate
            conversion_rate = round(
                (won_count / total_leads) * 100,
                2
            ) if total_leads > 0 else 0

            # New Leads This Month
            today = timezone.now()

            new_leads_this_month = UserQualifiedLeads.objects.filter(
                Is_Deleted=False,
                Created_Date__year=today.year,
                Created_Date__month=today.month
            ).count()

            # New Leads Last 7 Days
            last_7_days = today - timedelta(days=7)

            new_leads_last_7_days = UserQualifiedLeads.objects.filter(
                Is_Deleted=False,
                Created_Date__gte=last_7_days
            ).count()

            response_data = {
                "SalesPipeline": sales_pipeline,
                "TotalLeads": total_leads,
                "ConvertedLeads": won_count,
                "LeadConversionRate": f"{conversion_rate}%",
                "NewLeadsThisMonth": new_leads_this_month,
                "NewLeadsLast7Days": new_leads_last_7_days
            }

            return Response(
                {
                    "status": True,
                    "data": response_data
                },
                status=status.HTTP_200_OK
            )

        except Exception as e:

            return Response(
                {
                    "status": False,
                    "message": str(e)
                },
                status=status.HTTP_400_BAD_REQUEST
            )


def Deal_I():
    last_note = Deal.objects.order_by('-id').first()
    if not last_note:
        return "DEL000000001"
    last_id = last_note.Deal_Id  # e.g. "TSK0000000007"
    numeric_part = ''.join(filter(str.isdigit, last_id))  # keep only digits
    new_id = int(numeric_part) + 1

    return "DEL" + str(new_id).zfill(9)
@extend_schema_view(
    get=extend_schema(
        summary="Retrieve a single deal",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the deal")
        ],
        responses={200: DealSerializers, 400: OpenApiTypes.OBJECT}
    ),
    post=extend_schema(
        summary="Create a new deal",
        request=DealSerializer,
        responses={201: DealSerializer, 400: OpenApiTypes.OBJECT}
    ),
    put=extend_schema(
        summary="Update an existing deal",
        request=DealSerializer,
        responses={201: DealSerializer, 400: OpenApiTypes.OBJECT}
    ),
    patch=extend_schema(
        summary="Partially update a deal",
        request=DealSerializer,
        responses={200: DealSerializer, 400: OpenApiTypes.OBJECT}
    ),
    delete=extend_schema(
        summary="Delete a deal",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the deal to delete")
        ],
        responses={200: OpenApiTypes.STR, 400: OpenApiTypes.OBJECT}
    )
)
class DealCRUD(APIView):

    def modify_content(self,template, user_details):
        print("user_details.username")
        # print("user_details.username", user_details)

        replacements = {
            "[Your Name]": user_details.username,
            "[Your Position/Title]": user_details.Designation,
            "[Your Company]": "Foyer Technology Private Limited",
            "[Contact Number]": user_details.PhoneNo,
            "[Email Address]": user_details.email,
            "[Website]": user_details.username,
            "[website link]": user_details.username,
            "[Contact Name]": "Sir/Madam",  # You need to provide the value for [Contact Name]
        }
        print("replacements",replacements)
        modified_content = template
        for placeholder, value in replacements.items():
            modified_content = modified_content.replace(placeholder, str(value))
        return modified_content

    def apply_Email_Action(self,payload,data):
        id1=data['id']
        email_id=payload['Email_Id']
        Tenant = get_current_tenant()
        user_details=User.objects.get(id=payload['Created_By'])
        try:
            modified=self.modify_content(payload['temp_obj']['Template_Content'],user_details)
        except Exception as e:
            print("Error",str(e))
        mail = UserMailConfiguration.objects.get(User_Id=payload['Created_By'])
        serializer = eval(JSONRenderer().render(UserMailConfigurationSerializer(mail).data))
        Mail= SendMailMeeting("Work Flow Mail",serializer['MailId'],payload['Email_Id'],
        modified,serializer['SMTPHost'],serializer['SMTPPort'],serializer['MailPassword'])
        print("Mail",Mail)
        if Mail == True:
            print("inside that one check it",payload)

            try:
                payload = {
                            "NotificationModule":"From Work Flow Rule",
                            "Notificationname": "Deal",
                            "NotificationMsg":f'Work Flow Rule Applied for this Deal record id is {id1} and Email Notification send to this Mail id '+f'{email_id}',
                            "Organization_Id":payload['Organization_Id'],
                            "Created_By":payload['Created_By'],
                            "Updated_By":payload['Created_By']
                        }
                print("payload",payload)
                ri=requests.post(
                        f'https://69.30.247.77:8000/{Tenant}/user/UserNotificationCRUD/',
                        data=json.dumps(payload),
                        headers={
                        'Content-Type': 'application/json',
                        "db":"crmuseradmin1"
                        },
                        timeout=30,
                        verify=False
                        )
                if ri:
                    print("Notification Created Successfully")
                else:
                    print(f"Error: {ri.status_code}, {ri.text}")
            except Exception as e:
                print("Error",str(e))

        else:
            print("Mail",Mail)
    def apply_Create_action(self,data, update_payload):
        print("Inside 4")
        print("update_payload",update_payload)
        Tenant = get_current_tenant()
        username=update_payload['Assign_toUsers']
        id=data['id']
        try:
            r=requests.post(
                            f'https://69.30.247.77:8000/{Tenant}/user/TaskCalendarCRUD/',
                            data=json.dumps(update_payload),
                            headers={
                            'Content-Type': 'application/json',
                            "db":"crmuseradmin1"
                            },
                            timeout=30,
                            verify=False
                        )

            print("r.status_code",r)
            if r:
                try:
                    print("inside that one")
                    payload = {
                            "NotificationModule":"From Work Flow Rule",
                            "Notificationname": "Deal",
                            "NotificationMsg":f'Work Flow Rule Applied for this Deal record id is {id} and Task Assigned for this user '+f'{username}',
                            "Organization_Id":data['Organization_Id'],
                            "Created_By":data['Created_By'],
                            "Updated_By":data['Updated_By']
                        }
                    ri=requests.post(
                        f'https://69.30.247.77:8000/{Tenant}/user/UserNotificationCRUD/',
                        data=json.dumps(payload),
                        headers={
                        'Content-Type': 'application/json',
                        "db":"crmuseradmin1"
                        },
                        timeout=30,
                        verify=False
                        )
                    if ri:
                        print("inside that one")
                    else:
                        print(f"Error: {ri.status_code}, {ri.text}")
                except Exception as e:
                    print("Error",str(e))
            else:
                print(f"Error: {r.status_code}, {r.text}")

        except Exception as e:
                print("Error",str(e))

    def apply_update_action(self,data, update_payload):
        print("inside 3")
        id1=data['id']
        upd1 = Deal.objects.get(id=data['id'])
        upd = Deal.objects.filter(id=data['id'])
        updseri = json.loads(JSONRenderer().render(AccountSerializer(upd, many=True).data))[0]
        fi=[]
        val=[]
        Tenant = get_current_tenant()
        if update_payload:
            for update_entry in update_payload:
                updated_field = update_entry['updatedfield']
                update_value = update_entry['updatevalue']
                if updated_field in updseri:
                    fi.append(updated_field)
                    val.append(update_value)
                    setattr(upd1, updated_field, update_value)
                    upd1.save()
                else:
                    print(f"Field {updated_field} not found in updseri.")
            upd = Deal.objects.get(id=data['id'])
            updseri =DealSerializer(upd)
            output = (JSONRenderer().render(updseri.data))
            print("updseri",output)
            if output:
                payload = {
                            "NotificationModule":"From Work Flow Rule",
                            "Notificationname": "Deal",
                            "NotificationMsg":f'Work Flow Rule Applied for this Deal Redord id is {id1} and the updated fields are '+''.join(fi)  +'& the updated values are '+''.join(val),
                            "Organization_Id":data['Organization_Id'],
                            "Created_By":data['Created_By'],
                            "Updated_By":data['Updated_By']
                        }
                try:
                    r=requests.post(
                        f'https://69.30.247.77:8000/{Tenant}/user/UserNotificationCRUD/',
                        data=json.dumps(payload),
                        headers={
                        'Content-Type': 'application/json',
                        "db":"crmuseradmin1"
                        },
                        timeout=30,
                        verify=False
                        )
                    if r:
                        print("inside that one")
                    else:
                        print(f"Error: {r.status_code}, {r.text}")
                except Exception as e:
                    print("Error",str(e))

            return output

    def calculate_new_datetime(self,base_datetime, condition):
        print("inside that one")
        if condition == "1 Days after":
            new_datetime = base_datetime + timedelta(days=1)
        elif condition == "1 Month after":
            new_datetime = base_datetime + timedelta(days=30)
        elif condition == "1 Week after":
            new_datetime = base_datetime + timedelta(weeks=1)
        else:
            # Handle other conditions if needed
            new_datetime = base_datetime

        return new_datetime

    def ScheduledActionDate(self,data,action_details,input):
        try:
                local_tz = pytz.timezone('Asia/Kolkata')
                try:
                    if input['Based_On_TimeField'] == "Created Time":
                        Created_Date=data['Created_Date']
                    else:
                        Created_Date=data['Updated_Date']
                    print("input['Time']",input['Based_On_TimeField'])
                    created_date1 = DT.datetime.strptime(Created_Date,"%Y-%m-%d")
                    print("created_date1",created_date1)
                    print("input['Excution_Time']",input['Excution_Time'])
                    Calculated_Date=self.calculate_new_datetime(created_date1,input['Excution_Time'])
                    print("Calculated_Date",Calculated_Date)
                    if input['Time'] == "Same as the Time in Created Time field" or  input['Time'] == "Same as the Time in Modified Time Time field":
                        Calculated_Date=Calculated_Date
                        return Calculated_Date
                    # elif input['Time'] == ""
                    else:
                        minutes=int(input['Time'].split(":")[0])
                        secs=int(input['Time'].split(":")[1])
                        Calculated_Date=Calculated_Date+timedelta(minutes=minutes)
                        Calculated_Date=Calculated_Date+timedelta(seconds=secs)
                        return Calculated_Date
                except Exception as e:
                    print("Error localizing the created date:", str(e))
        except Exception as e:
            print("Error",e)

    def apply_instant_action(self,data, action_details ,input=None):
        print("inside2")
        # logger.info(f"Task started with arguments: {data}, {action_details}")
        Tak = action_details
        for t in Tak:
            if t['Task_Type'] == "Update Field":
                if input != None:
                    print("input",input)
                    calculated=self.ScheduledActionDate(data,action_details,input)
                    print("calculated",calculated)
                    local_tz = pytz.timezone('Asia/Kolkata')
                    Recur=input['Recur']
                    print("Recur",Recur)
                    try:
                        while True:
                            current_date_time = DT.datetime.now(local_tz)
                            print("current_date_time", current_date_time)
                            scheduled_time = calculated
                            print("scheduled_time", scheduled_time)

                            if Recur == "Once":
                                payload = t['Update_Payload']['modifiedupdate']
                                # schedule_Date(scheduled_time,data,payload)
                                print("payload",payload)
                                schedule_DateDeal(scheduled_time,data,payload)
                                # self.apply_update_action(data, payload)
                                break

                            elif Recur == "Every Week" :
                                payload = t['Update_Payload']['modifiedupdate']
                                # self.apply_update_action(data, payload)
                                schedule_DateDeal(scheduled_time,data,payload)
                                calculated += DT.timedelta(weeks=1)
                                break
                            elif Recur == "Every Month" :
                                payload = t['Update_Payload']['modifiedupdate']
                                # self.apply_update_action(data, payload)
                                schedule_DateDeal(scheduled_time,data,payload)
                                calculated += relativedelta(months=1)
                                break

                            elif Recur == "Every Year" :
                                payload = t['Update_Payload']['modifiedupdate']
                                # self.apply_update_action(data, payload)
                                schedule_DateDeal(scheduled_time,data,payload)
                                calculated += relativedelta(years=1)
                                break

                            time.sleep(10)

                    except Exception as e:
                        print("Error localizing the created date:", str(e))


                else:
                    payload = t['Update_Payload']['modifiedupdate']
                    return self.apply_update_action(data, payload)

            elif t['Task_Type'] == "Create Task":
                # print("Create Task", t['Task_Payload'])
                if input != None:
                    calculated=self.ScheduledActionDate(data,action_details,input)
                    print("calculated",calculated)
                    local_tz = pytz.timezone('Asia/Kolkata')
                    Recur=input['Recur']
                    print("Recur",Recur)
                    try:
                        while True:
                            current_date_time = DT.datetime.now(local_tz)
                            scheduled_time = calculated
                            print("scheduled_time", scheduled_time)
                            print("current_date_time", current_date_time)

                            if Recur == "Once" :
                                payload = t['Task_Payload']
                                print("payload",payload)
                                schedule_Date_CreateTaskDeal(scheduled_time,data, payload)
                                break

                            elif Recur == "Every Week" :
                                payload = t['Task_Payload']
                                schedule_Date_CreateTaskDeal(scheduled_time,data, payload)
                                calculated += DT.timedelta(weeks=1)
                                break

                            elif Recur == "Every Month":
                                payload = t['Task_Payload']
                                schedule_Date_CreateTaskDeal(scheduled_time,data, payload)
                                calculated += relativedelta(months=1)
                                break

                            elif Recur == "Every Year":
                                payload = t['Task_Payload']
                                schedule_Date_CreateTaskDeal(scheduled_time,data, payload)
                                calculated += relativedelta(years=1)
                                break
                            time.sleep(10)

                    except Exception as e:
                        print("Error localizing the created date:", str(e))


                else:
                    payload = t['Task_Payload']
                    return self.apply_Create_action(data, payload)

            else:
                print("Email Notification")
                if t['Task_Type'] == "Email Notification":
                    if input != None:
                        print("input",input)
                        calculated=self.ScheduledActionDate(data,action_details,input)
                        print("calculated",calculated)
                        local_tz = pytz.timezone('Asia/Kolkata')
                        Recur=input['Recur']
                        print("Recur",Recur)
                        try:
                            while True:
                                current_date_time = DT.datetime.now(local_tz)
                                print("current_date_time", current_date_time)
                                scheduled_time = calculated
                                print("scheduled_time", scheduled_time)

                                if Recur == "Once":
                                    payload = t['Email_Payload']
                                    # schedule_Date(scheduled_time,data,payload)
                                    print("payload",payload)
                                    schedule_EmailTaskDeal(scheduled_time,payload,data)
                                    # self.apply_update_action(data, payload)
                                    break

                                elif Recur == "Every Week" :
                                    payload = t['Email_Payload']
                                    # self.apply_update_action(data, payload)
                                    schedule_EmailTaskDeal(scheduled_time,payload,data)
                                    calculated += DT.timedelta(weeks=1)
                                    break
                                elif Recur == "Every Month" :
                                    payload = t['Email_Payload']
                                    # self.apply_update_action(data, payload)
                                    schedule_EmailTaskDeal(scheduled_time,payload,data)
                                    calculated += relativedelta(months=1)
                                    break

                                elif Recur == "Every Year" :
                                    payload = t['Email_Payload']
                                    # self.apply_update_action(data, payload)
                                    schedule_EmailTaskDeal(scheduled_time,payload,data)
                                    calculated += relativedelta(years=1)
                                    break

                                time.sleep(10)

                        except Exception as e:
                            print("Error localizing the created date:", str(e))

                    else:
                        print("Inside Email Notification")
                        payload = t['Email_Payload']
                        self.apply_Email_Action(payload,data)

    def apply_condition(self,entry, data, differences=None):
        selected_field = entry['selectedfield']
        print("selected_field",selected_field)
        entered_value = entry['enterfield']
        # print("entered_value",entered_value)
        comparison_operator = entry['modifiedfield']
        print("comparison_operator",comparison_operator)
        if differences:
            actual_value = differences.get(selected_field, '')
        else:
            # print("data",data)
            actual_value = data.get(selected_field, '')
            # print("actual_value",actual_value)

        if (
            (comparison_operator.lower() == 'any value') or
            (comparison_operator.lower() == 'the value' and str(actual_value) == entered_value) or
            (comparison_operator.lower() == 'a value containing' and entered_value in str(actual_value)) or
            (comparison_operator.lower() == 'a value start with' and str(actual_value).startswith(entered_value)) or
            (comparison_operator.lower() == 'a value ends with' and str(actual_value).endswith(entered_value)) or
            (comparison_operator == 'is' and str(actual_value) == entered_value) or
            (comparison_operator == 'isnt' and str(actual_value) != entered_value) or
            (comparison_operator == 'contain' and entered_value in str(actual_value)) or
            (comparison_operator == 'startwith' and str(actual_value).startswith(entered_value)) or
            (comparison_operator == 'endswith' and str(actual_value).endswith(entered_value))
        ):
            print("actual_value",actual_value)
            return actual_value
        else:
            return None

    def apply_workflow_rule(self,data, workflow_rule):
        # print("inside 1",workflow_rule['Based_on_Record_Details'])
        for k in workflow_rule['Based_on_Record_Details']:
            if k['Record_Type'] == "Create" or k['Record_Type'] == "Create or Edit":
                if k['Conditon_Creteria'] == "Deals matching certain conditions":
                    filtered_data = {}
                    for entry in k['Create_Specific_Field']:
                            result = self.apply_condition(entry, data)
                            if result is not None:
                                selected_field = entry['selectedfield']
                                filtered_data[selected_field] = result
                                print("filtered_data",filtered_data)
                            else:
                                return data
                    if filtered_data:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data, workflow_rule['Action_Details'])
                        else:
                            print("inisde schedule")
                            for sh in workflow_rule['Action_Details']:
                                scheduled=sh['ScheduledDate'].replace("T"," ")
                                print("scheduled",scheduled)
                                scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                schedule_mailDeal(scheduled_datetime,data,workflow_rule['Action_Details'])
                    else:
                        return data
                else:
                    if workflow_rule['Actions'] == "Instant Action":
                        return self.apply_instant_action(data, workflow_rule['Action_Details'])
                    else:
                        for sh in workflow_rule['Action_Details']:
                            scheduled=sh['ScheduledDate'].replace("T"," ")
                            print("scheduled",scheduled)
                            scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                            schedule_mailDeal(scheduled_datetime,data,workflow_rule['Action_Details'])
            else:
                print("Edit",k['Record_Type'])

    def WorkFlowFunction(self,data):
        try:
            # print("data", data)
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Deals"]
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        self.apply_workflow_rule(data, action)
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        print("check2")
                    elif action['Action_Basedon_Score'] == "Action Based on the Score":
                        print("check3")
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def apply_workflow_ruleEdit(self,data, workflow_rule, data2):
        for k in workflow_rule['Based_on_Record_Details']:
            if k['Record_Type'] in ["Create", "Delete", "Create or Edit"]:
                print("check")
            else:
                differences = {key: data2.get(key) for key, value1 in data.items() if value1 != data2.get(key)}
                print("Differences", differences)
                if k['Field_Type'].lower() == "any field gets method":
                    if k['Conditon_Creteria'] == "Deals matching certain conditions":
                        print("inside edit")
                        filtered_data = {}
                        for entry in k['Create_Specific_Field']:
                            result = self.apply_condition(entry, data2)
                            if result is not None:
                                selected_field = entry['selectedfield']
                                filtered_data[selected_field] = result
                                print("filtered_data",filtered_data)
                            else:
                                return data2

                        if filtered_data:
                            if workflow_rule['Actions'] == "Instant Action":
                                return self.apply_instant_action(data2, workflow_rule['Action_Details'])
                            else:
                                for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mailDeal(scheduled_datetime,data2,workflow_rule['Action_Details'])

                        else:
                            return data2
                    else:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data2, workflow_rule['Action_Details'])
                        else:
                            for sh in workflow_rule['Action_Details']:
                                scheduled=sh['ScheduledDate'].replace("T"," ")
                                print("scheduled",scheduled)
                                scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                schedule_mailDeal(scheduled_datetime,data2,workflow_rule['Action_Details'])

                elif k['Field_Type'].lower() == "specific field(s) gets method":
                    if differences:
                        specific_filter = {}
                        for entry in k['Edit_Extra_Condition']:
                            result = self.apply_condition(entry, data, differences=differences)
                            print("result",result)
                            if result is not None:
                                selected_field = entry['selectedfield']
                                specific_filter[selected_field] = result
                            else:
                                return data2
                        print("Specific filter:", specific_filter)
                        if specific_filter:
                            if k['Conditon_Creteria'] == "Leads matching certain conditions":
                                filtered_data = {}
                                for entry in k['Create_Specific_Field']:
                                    result = self.apply_condition(entry, data2)
                                    if result is not None:
                                        selected_field = entry['selectedfield']
                                        filtered_data[selected_field] = result
                                        print("filtered_data",filtered_data)
                                    else:
                                        return data2

                                if filtered_data:
                                    if workflow_rule['Actions'] == "Instant Action":
                                        return self.apply_instant_action(data2, workflow_rule['Action_Details'])
                                    else:
                                        for sh in workflow_rule['Action_Details']:
                                            scheduled=sh['ScheduledDate'].replace("T"," ")
                                            print("scheduled",scheduled)
                                            scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                            schedule_mailDeal(scheduled_datetime,data2,workflow_rule['Action_Details'])
                                else:
                                    return data2
                            else:
                                if workflow_rule['Actions'] == "Instant Action":
                                    return self.apply_instant_action(data2, workflow_rule['Action_Details'])
                                else:
                                    for sh in workflow_rule['Action_Details']:
                                            scheduled=sh['ScheduledDate'].replace("T"," ")
                                            print("scheduled",scheduled)
                                            scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                            schedule_mailDeal(scheduled_datetime,data2,workflow_rule['Action_Details'])
                    else:
                        print("No Difference")

    def WorkFlowFunctionEdit(self,data,data2):
        try:
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Deals"]
            # print("module",module)
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        self.apply_workflow_ruleEdit(data,action,data2)
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        print("check2")
                    elif action['Action_Basedon_Score'] == "Action_Basedon_Score":
                        print("check3")
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def apply_workflow_rule_Delete(self,data, workflow_rule):
        # print("inside 1",workflow_rule['Based_on_Record_Details'])
        for k in workflow_rule['Based_on_Record_Details']:
            if k['Record_Type'] == "Delete":
                if k['Conditon_Creteria'] == "Deals matching certain conditions":
                    filtered_data = {}
                    for entry in k['Create_Specific_Field']:
                            result = self.apply_condition(entry, data)
                            if result is not None:
                                selected_field = entry['selectedfield']
                                filtered_data[selected_field] = result
                                print("filtered_data",filtered_data)
                            else:
                                return data
                    if filtered_data:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data, workflow_rule['Action_Details'])
                        else:
                            print("Sheduled")
                    else:
                        return data
                else:
                    if workflow_rule['Actions'] == "Instant Action":
                        return self.apply_instant_action(data, workflow_rule['Action_Details'])
                    else:
                        print("Sheduled")
            else:
                print("Edit",k['Record_Type'])

    def WorkFlowFunctionDelete(self,data):
        try:
            # print("data", data)
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Deals"]
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        self.apply_workflow_rule_Delete(data, action)
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        print("check2")
                    elif action['Action_Basedon_Score'] == "Action_Basedon_Score":
                        print("check3")

        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

# Based on the Created Time

    def apply_workflow_rule_Date(self,data, workflow_rule):
        try:
            # print("check")
            for i in workflow_rule['Based_on_Action_DateDetails']:
                # print("Based_On_TimeField",i['Based_On_TimeField'])
                if i['Based_On_TimeField'] == "Created Time":
                    if i['Conditon_Creteria'] == "Deals matching certain conditions":
                        filtered_data = {}
                        for entry in i['Create_Specific_Field']:
                                result = self.apply_condition(entry, data)
                                if result is not None:
                                    selected_field = entry['selectedfield']
                                    filtered_data[selected_field] = result
                                    # print("filtered_data",filtered_data)
                                else:
                                    return data
                        if filtered_data:
                            if workflow_rule['Actions'] == "Instant Action":
                                print("Excution_Time",i['Excution_Time'],i['Time'],i['Recur'])
                                return self.apply_instant_action(data, workflow_rule['Action_Details'] ,input=i)
                            else:
                                for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mailDeal(scheduled_datetime,data,workflow_rule['Action_Details'])
                        else:
                            return data
                    else:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data, workflow_rule['Action_Details'])
                        else:
                            for sh in workflow_rule['Action_Details']:
                                scheduled=sh['ScheduledDate'].replace("T"," ")
                                print("scheduled",scheduled)
                                scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                schedule_mailDeal(scheduled_datetime,data,workflow_rule['Action_Details'])
                else:
                    print("Based on the Updated Field")
        except Exception as e:
            output =JSONRenderer().render({"Error":str(e)})
            return HttpResponse(output, content_type='application/json',status=status.HTTP_400_BAD_REQUEST)

# Based on the Updated Time

    def apply_workflow_rule_UpdateDate(self,data, workflow_rule):
        try:
            # print("check")
            for i in workflow_rule['Based_on_Action_DateDetails']:
                print("Based_On_TimeField",i['Based_On_TimeField'])
                if i['Based_On_TimeField'] == "Modified Time":
                    if i['Conditon_Creteria'] == "Deals matching certain conditions":
                        print("inside the modified Time")
                        filtered_data = {}
                        for entry in i['Create_Specific_Field']:
                                result = self.apply_condition(entry, data)
                                if result is not None:
                                    selected_field = entry['selectedfield']
                                    filtered_data[selected_field] = result
                                    # print("filtered_data",filtered_data)
                                else:
                                    return data
                        if filtered_data:
                            if workflow_rule['Actions'] == "Instant Action":
                                print("Excution_Time",i['Excution_Time'],i['Time'],i['Recur'])
                                return self.apply_instant_action(data, workflow_rule['Action_Details'] ,input=i)
                            else:
                                for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mailDeal(scheduled_datetime,data,workflow_rule['Action_Details'],input=i)
                        else:
                            return data
                    else:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data, workflow_rule['Action_Details'])
                        else:
                            for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mailDeal(scheduled_datetime,data,workflow_rule['Action_Details'])


                else:
                    print("Created Time")

        except Exception as e:
            output =JSONRenderer().render({"Error":str(e)})
            return HttpResponse(output, content_type='application/json',status=status.HTTP_400_BAD_REQUEST)



# Based on the Action Created and Updated Time

    def WorkFlowFunctionActionDate(self,data):
        try:
            # print("data", data)
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Deals"]
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        print("Check")
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        self.apply_workflow_rule_Date(data, action)
                    elif action['Action_Basedon_Score'] == "Action_Basedon_Score":
                        print("check3")
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def WorkFlowFunctionActionupdateDate(self,data):
        try:
            # print("data", data)
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Deals"]
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        print("Check")
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        self.apply_workflow_rule_UpdateDate(data, action)
                    elif action['Action_Basedon_Score'] == "Action_Basedon_Score":
                        print("check3")
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


# Deal Score Rule

    def apply_workflow_rule_Score(self,workflow_rule,data=None):
        try:
            print("workflow_rule_score",workflow_rule)
            for k in workflow_rule['Based_onthe_ScoreDetails']:
                print("workflow_rule",k)
                if k['Conditon_Creteria'] == "Deals matching certain conditions":
                    filtered_data={}
                    for entry in k['Create_Specific_Field']:
                        result=self.apply_condition(entry,data)
                        print(result)
                        try:
                            if result is not None:
                                    selected_field = entry['selectedfield']
                                    print("selected_field",selected_field)
                                    filtered_data[selected_field] = result
                                    print("filtered_data",filtered_data)
                            else:
                                print("Check the Data")
                        except Exception as e:
                            print("excetion Error",str(e))
                    if filtered_data:
                        if workflow_rule['Actions'] == "Instant Action":
                            return self.apply_instant_action(data, workflow_rule['Action_Details'])
                        else:
                            for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mailDeal(scheduled_datetime,data,workflow_rule['Action_Details'],input=i)
                    else:
                        return data
                else:
                    if workflow_rule['Actions'] == "Instant Action":
                        return self.apply_instant_action(data, workflow_rule['Action_Details'])
                    else:
                        for sh in workflow_rule['Action_Details']:
                                    scheduled=sh['ScheduledDate'].replace("T"," ")
                                    print("scheduled",scheduled)
                                    scheduled_datetime = datetime.strptime(scheduled, '%Y-%m-%d %H:%M')
                                    schedule_mailDeal(scheduled_datetime,data,workflow_rule['Action_Details'])

        except Exception as e:
            output =JSONRenderer().render({"Error":str(e)})
            return HttpResponse(output, content_type='application/json',status=status.HTTP_400_BAD_REQUEST)




    def WorkFlowFunctionActionScore(self,data=None):
        try:
            # print("data", data)
            li = WorkFlowRule.objects.all()
            dumpli = json.dumps(WorkFlowRuleSerializer(li, many=True).data)
            li1 = json.loads(dumpli)
            module = [i for i in li1 if i['Module'] == "Deals"]
            if module:
                for action in module:
                    if action['Action_Basedon_Record'] == "Action Based on the Records":
                        print("Check")
                    elif action['Action_Basedon_date'] == "Action Based on the Date":
                        print("Check 2")
                    elif action['Action_Basedon_Score'] == "Action Based on the Score":
                        print("check3")
                        self.apply_workflow_rule_Score(action,data)

        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)




    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            print("data",data)
            db=request.headers
            # data['Deal_Id'] = 'DEL' + str(ID(Deal,DealSerializer,db['db'],'Deal_Id'))
            #data['Deal_Id']=Transaction_Series(data['Organization_Id'],Deal,"Deal","Deal_Id",data['Deal_Id'])
            data['Deal_Id']=Deal_I()
            print("check")
            # Handle Base64 File Upload
            if 'Attachfile' in data and data['Attachfile']:
                decoded_data = base64.b64decode(data['Attachfile'])
                file_name = data.get('Attachfile_Name', 'attachment')
                ext = file_name.split('.')[-1]
                data['Attachfile'] = ContentFile(
                    decoded_data,
                    name=f"Deal_Attachment.{ext}")
                if 'Attachfile_Name' in data:
                    del data['Attachfile_Name']
            else:
                data['Attachfile'] = None
            serialize = DealSerializer(data=data)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                output1=json.loads(output)
                self.WorkFlowFunction(output1)
                self.WorkFlowFunctionActionDate(output1)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            headers=request.headers
            id = data['id']
            module = Deal.objects.get(id=id)
            serializer = DealSerializers(module)
            output = JSONRenderer().render(serializer.data)
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, *args, **kwargs):
        try:
            data = request.data
            # data = request
            db=request.headers
            id = data['id']
            module = Deal.objects.get(id=id)
            if 'Attachfile' in data and data['Attachfile']:
                decoded_data = base64.b64decode(data['Attachfile'])
                file_name = data.get('Attachfile_Name', 'attachment')
                ext = file_name.split('.')[-1]
                data['Attachfile'] = ContentFile(
                    decoded_data,
                    name=f"Deal_Attachment.{ext}")
                if 'Attachfile_Name' in data:
                    del data['Attachfile_Name']
            else:
                data['Attachfile'] = None
            seri = DealSerializer(module)
            print("seri",seri.data)
            serialize = DealSerializer(instance=module, data=request.data)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                output1=json.loads(output)
                self.WorkFlowFunctionEdit(seri.data,output1)
                self.WorkFlowFunctionActionupdateDate(output1)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


    def patch(self, request, *args, **kwargs):
        try:
            data = request.data
            # data = request
            db=request.headers
            id = data['id']
            module = Deal.objects.get(id=id)
            if 'Attachfile' in data and data['Attachfile']:
                decoded_data = base64.b64decode(data['Attachfile'])
                file_name = data.get('Attachfile_Name', 'attachment')
                ext = file_name.split('.')[-1]
                data['Attachfile'] = ContentFile(
                    decoded_data,
                    name=f"Deal_Attachment.{ext}")
                if 'Attachfile_Name' in data:
                    del data['Attachfile_Name']
            else:
                data['Attachfile'] = None
            serializer = DealSerializer(module, data=data, partial=True)
            print("serializer",serializer)
            if serializer.is_valid():
                print("check")
                serializer.save()
                return HttpResponse(JSONRenderer().render(serializer.data), content_type='application/json')
            return HttpResponse(JSONRenderer().render(serializer.errors), status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, *args, **kwargs):
        try:
            db=request.headers
            data=request.query_params
            id = data['id']
            module1 = Deal.objects.get(id=id)
            seri =DealSerializer(module1)
            print("seri",seri.data)
            module = Deal.objects.filter(id=id).update(Is_Deleted=True)
            # self.WorkFlowFunctionDelete(seri.data)
            output = JSONRenderer().render("Deleted Successfully")
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

@extend_schema_view(
    get=extend_schema(
        summary="List all active deals"
    )
)
class DealAdditional(ListAPIView):
    queryset=Deal.objects.all()
    serializer_class=DealSerializers
    # authentication_classes = [JWTAuthentication]
    # permission_classes=[DjangoModelPermissions]
    def get_queryset(self):
        lead_id = self.request.query_params.get('Lead_Id') or self.request.query_params.get('lead_id')
        module = Deal.objects.filter(Q(Is_Deleted=False)).select_related('Lead_Id', 'Created_By', 'Updated_By', 'Contact_Id').order_by('-Created_Date')
        if lead_id:
            if str(lead_id).isdigit():
                module = module.filter(Q(Lead_Id__id=int(lead_id)) | Q(Lead_Id__LeadId=str(lead_id)))
            else:
                module = module.filter(Lead_Id__LeadId=str(lead_id))
        return module

@extend_schema_view(
    get=extend_schema(
        summary="Get Deal screen KPIs (Total value, won, lost counts)",
        responses={200: DealKPIsResponseSerializer, 500: OpenApiTypes.OBJECT}
    )
)
class DealScreenKPIsAPI(APIView):
    def get(self, request, *args, **kwargs):
        try:
            deals = Deal.objects.filter(Is_Deleted=False)

            total_deals = deals.count()
            total_value = deals.aggregate(total=Sum('Amount'))['total'] or 0

            won_deals = deals.filter(Deal_Type__icontains="Won").count()
            lost_deals = deals.filter(Deal_Type__icontains="Lost").count()

            return Response({
                "status": True,
                "data": {
                    "Total_Deals": total_deals,
                    "Total_Pipeline_Value": total_value,
                    "Won_Deals": won_deals,
                    "Lost_Deals": lost_deals
                }
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"status": False, "message": str(e)}, status=status.HTTP_500_INTERNAL_SERVER_ERROR)


@extend_schema_view(
    get=extend_schema(
        summary="List deals created by a specific user",
        parameters=[
            OpenApiParameter(name='Created_By', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="User ID who created the deals")
        ]
    )
)
class DealMyAdditional(ListAPIView):
    queryset=Deal.objects.all()
    serializer_class=DealSerializers
    def get_queryset(self):
        try:
            user_id = int(self.request.GET.get("Created_By"))
            module = Deal.objects.filter(
                Q(Is_Deleted=False),
                Q(Created_By__id=user_id)
            ).order_by('-id').distinct()
            return module
        except Exception as e:
            print("DealMyAdditional Error:", e)
            return Deal.objects.none()


@extend_schema_view(
    get=extend_schema(
        summary="Retrieve a single lead note",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the lead note")
        ],
        responses={200: UserLeadNotesSerializer, 400: OpenApiTypes.OBJECT}
    ),
    post=extend_schema(
        summary="Create a new lead note",
        request=UserLeadNotesSerializer,
        responses={201: UserLeadNotesSerializer, 400: OpenApiTypes.OBJECT}
    ),
    put=extend_schema(
        summary="Update an existing lead note",
        request=UserLeadNotesSerializer,
        responses={201: UserLeadNotesSerializer, 400: OpenApiTypes.OBJECT}
    ),
    delete=extend_schema(
        summary="Delete a lead note",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the lead note to delete")
        ],
        responses={200: OpenApiTypes.STR, 400: OpenApiTypes.OBJECT}
    )
)
class UserLeadNotesCRUD(APIView):
    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            Organizatio = UserLeadNotes.objects.all().order_by('id').last()

            if not Organizatio:
                data['LeadNotes_Id'] = "LNT000000001"
            else:
                Organizati = Organizatio.LeadNotes_Id
                Organizat = int(Organizati[4:].split('-')[0])
                Organiza = Organizat + 1
                Configur = "LNT" + str(Organiza).zfill(9)
                data['LeadNotes_Id'] = Configur

            serialize = UserLeadNotesSerializer(data=data)

            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)

            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            db=request.headers
            id = data['id']
            module = UserLeadNotes.objects.get(id=id)
            serializer = UserLeadNotesSerializer(module)
            output = JSONRenderer().render(serializer.data)
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, *args, **kwargs):
        try:
            data = request.data
            # data = request
            db=request.headers
            id = data['id']
            module = UserLeadNotes.objects.get(id=id)
            serialize = UserLeadNotesSerializer(instance=module, data=request.data)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, *args, **kwargs):
        try:
            db=request.headers
            data=request.query_params
            # data = request
            id = data['id']
            module1 = UserLeadNotes.objects.get(id=id)
            module = UserLeadNotes.objects.filter(id=id).update(Is_Deleted=True)
            output = JSONRenderer().render("Deleted Successfully")
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

@extend_schema_view(
    get=extend_schema(
        summary="List all notes for a specific lead",
        parameters=[
            OpenApiParameter(name='Lead_Id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the lead to get notes for")
        ],
        responses={201: UserLeadNotesSerializer(many=True)}
    )
)
class LeadNotesMyAdditional(APIView):

    def get(self,request,*args,**kwargs):
        lead_id = request.query_params.get("Lead_Id")
        if not lead_id:
            return HttpResponse(JSONRenderer().render([]), content_type='application/json', status=status.HTTP_200_OK)
        module = UserLeadNotes.objects.filter(Q(Is_Deleted=False) & Q(Lead_Id=lead_id)).select_related('Lead_Id', 'Created_By', 'Updated_By').order_by('-Created_Date')
        serialize = UserLeadNotesSerializer(module, many=True)
        output = JSONRenderer().render(serialize.data)
        return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)

def UserLeadMailMaster_I():
    last_note = UserLeadMailMaster.objects.order_by('-id').first()
    if not last_note:
        return "UMM000000001"

    last_id = last_note.MailId  # e.g. "TSK0000000007"
    numeric_part = ''.join(filter(str.isdigit, last_id))  # keep only digits
    new_id = int(numeric_part) + 1

    return "UMM" + str(new_id).zfill(9)

@extend_schema_view(
    get=extend_schema(
        summary="List all lead mail masters"
    ),
    post=extend_schema(
        summary="Create a new lead mail master entry",
        request=UserLeadMailMasterSerializer,
        responses={201: UserLeadMailMasterSerializer, 400: OpenApiTypes.OBJECT}
    )
)
class UserLeadMailMasterCRUD(ListAPIView):
    queryset = UserLeadMailMaster.objects.all()
    serializer_class = UserLeadMailMasterSerializer

    def post(self, request, *args, **kwargs):
        try:
            data = request.data.copy()

            # Parameter Normalization / Aliases
            if 'RecevierMailId' not in data or not data.get('RecevierMailId'):
                data['RecevierMailId'] = (
                    data.get('ReceiverMailId') or
                    data.get('receiver_email') or
                    data.get('to_email') or
                    data.get('email') or
                    data.get('recipient')
                )
            if 'MailSubject' not in data:
                data['MailSubject'] = data.get('subject') or data.get('Mail_Subject') or ''
            if 'MailBody' not in data:
                data['MailBody'] = data.get('body') or data.get('message') or data.get('content') or data.get('Mail_Body') or ''
            if 'Lead_Id' not in data or not data.get('Lead_Id'):
                data['Lead_Id'] = data.get('lead_id') or data.get('LeadId')

            # Automatically fill required Created_By and Updated_By fields if not explicitly passed
            default_user_id = None
            if request.user and request.user.is_authenticated:
                default_user_id = request.user.id
            elif 'Created_By' in data and data.get('Created_By'):
                default_user_id = data['Created_By']
            else:
                first_user = User.objects.first()
                if first_user:
                    default_user_id = first_user.id

            if default_user_id:
                if 'Created_By' not in data or not data.get('Created_By'):
                    data['Created_By'] = default_user_id
                if 'Updated_By' not in data or not data.get('Updated_By'):
                    data['Updated_By'] = default_user_id

            # Extract non-model parameters such as CC emails
            raw_cc = data.get('cc') or data.get('cc_email')
            cc_emails = []
            if raw_cc:
                if isinstance(raw_cc, list):
                    cc_emails = raw_cc
                elif isinstance(raw_cc, str):
                    cc_emails = [email.strip() for email in raw_cc.split(',') if email.strip()]

            if not data.get('MailId'):
                data['MailId'] = UserLeadMailMaster_I()

            serialize = UserLeadMailMasterSerializer(data=data)
            if serialize.is_valid():
                mail_instance = serialize.save()

                receiver_email = mail_instance.RecevierMailId
                subject = mail_instance.MailSubject or ""
                body = mail_instance.MailBody or ""
                file_path = mail_instance.file

                email_sent = False
                mail_error = None

                if receiver_email:
                    try:
                        from mailapp.models import EmailConfiguration, EmailMessage
                        from mailapp.services.smtp_service import send_smtp_email
                        from mailapp.services.imap_service import get_or_create_system_folders
                        from django.utils import timezone

                        # 1. Look for user's or active EmailConfiguration
                        config = None
                        if request.user and request.user.is_authenticated:
                            config = EmailConfiguration.objects.filter(user=request.user, is_active=True).first()
                        if not config and mail_instance.Created_By:
                            config = EmailConfiguration.objects.filter(user=mail_instance.Created_By, is_active=True).first()
                        if not config:
                            config = EmailConfiguration.objects.filter(is_active=True).first()

                        if config:
                            # Prepare attachments if any
                            attachments_data = []
                            if file_path:
                                resolved_path = str(file_path)
                                if not os.path.exists(resolved_path) and hasattr(settings, 'MEDIA_ROOT'):
                                    resolved_path = os.path.join(settings.MEDIA_ROOT, resolved_path.lstrip('/\\'))
                                if os.path.exists(resolved_path):
                                    import mimetypes
                                    fname = os.path.basename(resolved_path)
                                    ctype, _ = mimetypes.guess_type(resolved_path)
                                    with open(resolved_path, 'rb') as f:
                                        attachments_data.append((fname, f.read(), ctype or 'application/octet-stream'))

                            msg_id = send_smtp_email(
                                config=config,
                                to_emails=[receiver_email],
                                subject=subject,
                                body=body,
                                html_body=body if ('<' in body and '>' in body) else None,
                                cc_emails=cc_emails if cc_emails else None,
                                attachments=attachments_data if attachments_data else None
                            )
                            email_sent = True
                            mail_instance.MailBouned = False
                            mail_instance.save(update_fields=['MailBouned'])

                            # Save to mailapp Sent folder so it syncs with Indra ERP Mail system
                            try:
                                tenant_id = None
                                if config.user and hasattr(config.user, 'com_key'):
                                    tenant_id = config.user.com_key
                                elif request.user and hasattr(request.user, 'com_key'):
                                    tenant_id = request.user.com_key

                                folders = get_or_create_system_folders(tenant_id)
                                sent_folder = folders.get('Sent')
                                if sent_folder:
                                    EmailMessage.objects.create(
                                        tenant_id=tenant_id,
                                        email_configuration=config,
                                        message_id=msg_id,
                                        folder=sent_folder,
                                        from_email=config.email_address,
                                        to_email=receiver_email,
                                        cc_email=", ".join(cc_emails) if cc_emails else None,
                                        subject=subject,
                                        body=body,
                                        html_body=body if ('<' in body and '>' in body) else None,
                                        sent_date=timezone.now(),
                                        received_date=timezone.now(),
                                        is_read=True
                                    )
                            except Exception as sync_err:
                                print(f"[Lead Mail Sent Sync Warning] {sync_err}")

                        else:
                            # Fallback if no EmailConfiguration in DB, check Django global settings
                            host_user = getattr(settings, 'EMAIL_HOST_USER', '')
                            host_pwd = getattr(settings, 'EMAIL_HOST_PASSWORD', '')
                            if host_user and host_pwd:
                                from django.core.mail import EmailMultiAlternatives, get_connection
                                from_email = getattr(settings, 'DEFAULT_FROM_EMAIL', '') or host_user
                                connection = get_connection(
                                    backend='django.core.mail.backends.smtp.EmailBackend',
                                    host=getattr(settings, 'EMAIL_HOST', 'smtp.gmail.com'),
                                    port=getattr(settings, 'EMAIL_PORT', 587),
                                    username=host_user,
                                    password=host_pwd,
                                    use_tls=getattr(settings, 'EMAIL_USE_TLS', True),
                                    fail_silently=False
                                )
                                email_msg = EmailMultiAlternatives(
                                    subject=subject,
                                    body=body,
                                    from_email=from_email,
                                    to=[receiver_email],
                                    cc=cc_emails,
                                    connection=connection
                                )
                                email_msg.attach_alternative(body, "text/html")
                                if file_path and os.path.exists(str(file_path)):
                                    email_msg.attach_file(str(file_path))
                                email_msg.send(fail_silently=False)
                                email_sent = True
                                mail_instance.MailBouned = False
                                mail_instance.save(update_fields=['MailBouned'])
                            else:
                                raise Exception("No active Email Configuration found to send email.")

                    except Exception as mail_err:
                        mail_error = str(mail_err)
                        mail_instance.MailBouned = True
                        mail_instance.save(update_fields=['MailBouned'])
                        print(f"[Mail Error] Failed to send email to {receiver_email}: {mail_error}")

                response_data = serialize.data
                response_data['email_sent'] = email_sent
                if mail_error:
                    response_data['mail_error'] = mail_error

                output = JSONRenderer().render(response_data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)

            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, *args, **kwargs):
        try:
            data = request.data
            id = data.get('id') or request.query_params.get('id')
            if not id:
                return HttpResponse(JSONRenderer().render({"Error": "Missing id parameter"}), content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
            module = UserLeadMailMaster.objects.get(id=id)
            serialize = UserLeadMailMasterSerializer(instance=module, data=request.data, partial=True)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, *args, **kwargs):
        try:
            id = request.query_params.get('id') or request.data.get('id')
            if not id:
                return HttpResponse(JSONRenderer().render({"Error": "Missing id parameter"}), content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
            UserLeadMailMaster.objects.filter(id=id).delete()
            output = JSONRenderer().render({"message": "Deleted Successfully"})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


#Lead  Mail List API

@extend_schema_view(
    get=extend_schema(
        summary="List lead mail master entries for a specific lead",
        parameters=[
            OpenApiParameter(name='Lead_Id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the lead")
        ]
    )
)
class LeadMailListAdditional(ListAPIView):
    queryset = UserLeadMailMaster.objects.all()
    serializer_class = UserLeadMailMasterSerializer
    authentication_classes = [JWTAuthentication]
    # permission_classes = [DjangoModelPermissions]

    def get(self,request,*args,**kwargs):
        try:
            lead_id = request.query_params.get('Lead_Id')
            if not lead_id:
                return HttpResponse(JSONRenderer().render([]), content_type='application/json', status=status.HTTP_200_OK)
            module = UserLeadMailMaster.objects.filter(Lead_Id=lead_id).select_related('Lead_Id', 'Created_By', 'Updated_By').order_by('-Created_Date')
            serialize = UserLeadMailMasterSerializer(module, many=True)
            output = JSONRenderer().render(serialize.data)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

def DealActivities_I():
    last_note = DealActivities.objects.order_by('-DealActivities_Id').first()
    if not last_note:
        return "DAS000000001"

    last_id = last_note.DealActivities_Id  # e.g. "TSK0000000007"
    numeric_part = ''.join(filter(str.isdigit, last_id))  # keep only digits
    new_id = int(numeric_part) + 1

    return "DAS" + str(new_id).zfill(9)

@extend_schema_view(
    post=extend_schema(
        summary="Create a deal activity",
        description="Creates a deal activity. Optional Reminder_Payload can be supplied in the request body to create a corresponding reminder.",
        request=DealActivitiesSerializer,
        responses={201: DealActivitiesSerializer, 400: OpenApiTypes.OBJECT}
    ),
    get=extend_schema(
        summary="Retrieve a deal activity",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the activity")
        ],
        responses={200: DealActivitiesSerializer, 400: OpenApiTypes.OBJECT}
    ),
    put=extend_schema(
        summary="Update a deal activity",
        request=DealActivitiesSerializer,
        responses={201: DealActivitiesSerializer, 400: OpenApiTypes.OBJECT}
    ),
    patch=extend_schema(
        summary="Partially update a deal activity",
        request=DealActivitiesSerializer,
        responses={200: DealActivitiesSerializer, 400: OpenApiTypes.OBJECT}
    ),
    delete=extend_schema(
        summary="Soft-delete a deal activity",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the activity to soft-delete")
        ],
        responses={200: OpenApiTypes.STR, 400: OpenApiTypes.OBJECT}
    )
)
class DealActivitiesCRUD(APIView):

    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            db=request.headers
            if data['Reminder_Payload'] != " " and data['Reminder_Payload'] != None:
                reminder=data['Reminder_Payload']
                reminder['Remainder_Id']=UserRemainder_I()#'REN'+ str(ID(UserRemainder,UserRemainderSerializer,db['db'],'Remainder_Id'))
                reminder['Created_By']=User.objects.get(id=data['Created_By'])
                reminder['Updated_By']=User.objects.get(id=data['Updated_By'])
                module=UserRemainder.objects.create(**reminder)
                reminderid=module.pk
                print("reminderid",reminderid)
                data['Reminder_Id'] =reminderid
                print("data['Reminder_Id']",data['Reminder_Id'])
            del data['Reminder_Payload']
            # data['DealActivities_Id'] = 'DEA' + str(ID(DealActivities,DealActivitiesSerializer,db['db'],'DealActivities_Id'))
            # data['DealActivities_Id']=Transaction_Series(data['Organization_Id'],DealActivities,"Deal_Activities","DealActivities_Id",data['DealActivities_Id'])

            Organizatio = DealActivities.objects.all().order_by('id').last()

            if not Organizatio or not Organizatio.DealActivities_Id:
                data['DealActivities_Id'] = "DLA000000001"
            else:
                try:
                    last_id = Organizatio.DealActivities_Id
                    numeric_part = int(last_id[3:])  # assuming prefix is always 'DLA'
                    next_id = numeric_part + 1
                    data['DealActivities_Id'] = "DLA" + str(next_id).zfill(9)
                except Exception as e:
                    output = JSONRenderer().render({"Error": f"ID parsing error: {str(e)}"})
                    return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

            serialize = DealActivitiesSerializer(data=data)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            headers=request.headers
            id = data['id']
            module = DealActivities.objects.get(id=id)
            serializer = DealActivitiesSerializer(module)
            output = JSONRenderer().render(serializer.data)
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, *args, **kwargs):
        try:
            data = request.data
            # data = request
            db=request.headers
            id = data['id']
            if data['Reminder_Id'] !=" " and data['Reminder_Id'] is not None:
                Reminder_Id=data['Reminder_Id']
                if 'id' in Reminder_Id:
                    # print("Reminder_Id",Reminder_Id)
                    Reminder=UserRemainder.objects.get(id=Reminder_Id['id'])
                    seriReminder=UserRemainderSerializer(Reminder,data=data['Reminder_Id'],partial=True)
                    if seriReminder.is_valid():
                        seriReminder.save()
                        del data['Reminder_Id']
                        # print("Reminder",Reminder.id)
                        data['Reminder_Id']=Reminder.id
                    else:
                        return HttpResponse(JSONRenderer().render(seriReminder.errors), status=status.HTTP_400_BAD_REQUEST)

                else:
                    reminder=data['Reminder_Id']
                    reminder['Remainder_Id']=UserRemainder_I()#'REN'+ str(ID(UserRemainder,UserRemainderSerializer,db['db'],'Remainder_Id'))
                    reminder['Created_By']=User.objects.get(id=data['Created_By'])
                    reminder['Updated_By']=User.objects.get(id=data['Updated_By'])
                    module=UserRemainder.objects.create(**reminder)
                    reminderid=module.pk
                    # print("reminderid",reminderid)
                    data['Reminder_Id'] =reminderid

            module = DealActivities.objects.get(id=id)
            serialize = DealActivitiesSerializer(instance=module, data=request.data,partial=True)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def patch(self, request, *args, **kwargs):
        try:
            data=request.data
            id=data['id']
            module=DealActivities.objects.get(id=id)
            seri=DealActivitiesSerializer(module,data=data,partial=True)
            if seri.is_valid():
                seri.save()
                return HttpResponse(JSONRenderer().render(seri.data) ,content_type='application/json')
            return HttpResponse(JSONRenderer().render(seri.errors), status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output=JSONRenderer().render({"Error":str(e)})
            return HttpResponse(output,content_type="application/json",status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, *args, **kwargs):
        try:
            db=request.headers
            data=request.query_params
            # data = request
            id = data['id']
            module1 = DealActivities.objects.get(id=id)
            module = DealActivities.objects.filter(id=id).update(Is_Deleted=True)
            output = JSONRenderer().render("Deleted Successfully")
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


@extend_schema_view(
    get=extend_schema(
        summary="Filter deal activities by date range",
        parameters=[
            OpenApiParameter(name='Deal_Id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the deal"),
            OpenApiParameter(name='fromdate', type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, required=True, description="Start date (YYYY-MM-DD)"),
            OpenApiParameter(name='todate', type=OpenApiTypes.DATE, location=OpenApiParameter.QUERY, required=True, description="End date (YYYY-MM-DD)"),
        ],
        responses={200: DealActivitiesSerializer(many=True), 400: OpenApiTypes.OBJECT}
    )
)
class DealActivitiesFilter(APIView):

    def get(self,request,*args,**kwargs):
        try:
            data=request.query_params
            # ## print(data['search'])
            db=request.headers
            Deal_Id=data['Deal_Id']
            Created_Date=[data['fromdate'],data['todate']]
            # ## print(db)
            module=DealActivities.objects.filter(Q(Created_Date__range=Created_Date)&Q(Q(Is_Deleted=False) &Q(Deal_Id = Deal_Id)&Q(Active_Flag=False)))
            # ## print(module)
            serialize=DealActivitiesSerializer(module,many=True)
            output = JSONRenderer().render(serialize.data)
            # ## print(serialize.data)
            return HttpResponse(output,content_type='application/json',status=status.HTTP_200_OK)

        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

@extend_schema_view(
    get=extend_schema(
        summary="Search deal activities",
        parameters=[
            OpenApiParameter(name='Deal_Id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the deal"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, required=True, description="Search term for task title/description/date"),
        ],
        responses={200: DealActivitiesSerializer(many=True), 400: OpenApiTypes.OBJECT}
    )
)
class DealActivitiesSearch(APIView):
    def get(self,request,*args,**kwargs):
        try:
            data=request.query_params
            db=request.headers

            module=DealActivities.objects.filter(
                                                            Q(Task__icontains=data['search']) |Q(Task_Description__icontains=data['search']) |
                                                            Q(Expected_Date__icontains=data['search'])&Q(Q(Is_Deleted=False) &Q(Deal_Id = data['Deal_Id'])&Q(Active_Flag=False))
                                                            )
            serialize=DealActivitiesSerializer(module,many=True)
            output = JSONRenderer().render(serialize.data)
            return HttpResponse(output,content_type='application/json',status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

def UserCallCenterList_I():
    last_note = UserCallCenterList.objects.order_by('-id').first()
    if not last_note:
        return "UCC000000001"

    last_id = last_note.ContactListId  # e.g. "TSK0000000007"
    numeric_part = ''.join(filter(str.isdigit, last_id))  # keep only digits
    new_id = int(numeric_part) + 1

    return "UCC" + str(new_id).zfill(9)

@extend_schema_view(
    post=extend_schema(
        summary="Create a new call center contact list",
        description="Creates a new call center list. Expects 'ListName', 'Industry', 'Location', 'Created_By', 'Updated_By', and one of 'l' (contacts list), 'Vennilacontact' (leads list), or 'EducationalLeadContact'.",
        request=inline_serializer(
            name="UserCallCenterListCreateRequest",
            fields={
                "ListName": serializers.CharField(required=True),
                "Industry": serializers.CharField(required=False),
                "Location": serializers.JSONField(required=False),
                "Created_By": serializers.IntegerField(required=True),
                "Updated_By": serializers.IntegerField(required=True),
                "l": serializers.ListField(child=serializers.IntegerField(), required=False),
                "Vennilacontact": serializers.ListField(child=serializers.IntegerField(), required=False),
                "EducationalLeadContact": serializers.ListField(child=serializers.IntegerField(), required=False)
            }
        ),
        responses={201: OpenApiTypes.STR, 400: OpenApiTypes.OBJECT, 417: OpenApiTypes.OBJECT}
    ),
    get=extend_schema(
        summary="Retrieve a call center contact list",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the contact list")
        ],
        responses={200: UserCallCenterListSerializers, 400: OpenApiTypes.OBJECT}
    ),
    put=extend_schema(
        summary="Move contact to leads",
        description="Moves a contact from today's list to UserQualifiedLeads list, and updates flag.",
        request=inline_serializer(
            name="UserCallCenterListMoveRequest",
            fields={
                "id": serializers.IntegerField(required=True, help_text="Contact ID to move"),
                "Created_Date": serializers.CharField(required=True, help_text="Created Date for today list filtering"),
                "User_Id": serializers.IntegerField(required=True, help_text="ID of user performing action")
            }
        ),
        responses={200: OpenApiTypes.STR, 400: OpenApiTypes.OBJECT}
    ),
    delete=extend_schema(
        summary="Delete a call center list",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the call center list to delete")
        ],
        responses={200: OpenApiTypes.STR, 400: OpenApiTypes.OBJECT}
    ))
class UserCallCenterListCRUD(APIView):
    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            db=request.headers
            data['ContactListId'] = UserCallCenterList_I() # 'CCI' + str(ID(UserCallCenterList,UserCallCenterListSerializer,db['db'],'ContactListId'))
            print("data",data)
            payload = {
                    'ListName': data['ListName'],
                    'ListIndustry': data['Industry'],
                    'Location':data['Location'],
                    'Created_By':data['Created_By'], 'Updated_By':data['Updated_By'],
                    'ContactListId':data['ContactListId']
                    }
            if data.get('l') and len(data['l']) > 0:
                payload['Contact'] = data['l']
                payload['TotalLeads'] = len(data['l'])
            elif data.get('Vennilacontact') and len(data['Vennilacontact']) > 0:
                payload['Vennilacontact'] = data['Vennilacontact']
                payload['TotalLeads'] = len(data['Vennilacontact'])
            elif data.get('EducationalLeadContact') and len(data['EducationalLeadContact']) > 0:
                payload['EducationalLeadContact'] = data['EducationalLeadContact']
                payload['TotalLeads'] = len(data['EducationalLeadContact'])
            else:
                return JsonResponse(
                    {"Error": "Either 'l' or 'Vennilacontact' must have at least one item."},
                    status=400
                )
            serialize = UserCallCenterListSerializer(data=payload)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render("Created Successfully")
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            return HttpResponse(JSONRenderer().render({"Error": str(e)}), content_type='application/json',
                                status=status.HTTP_417_EXPECTATION_FAILED)


    def get(self, request, *args, **kwargs):
        try:
            data=request.query_params
            id = data['id']
            module = UserCallCenterList.objects.get(id=id)
            serialize=UserCallCenterListSerializers(module)
            output = JSONRenderer().render(serialize.data)
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def put(self,request,*args,**kwargs):
        try:
            data=request.data
            conctmodule=Contact.objects.filter(id=data['id'])
            update=conctmodule.update(Lead_Flag=True)
            print("update",update)
            module=UserCallCenterList.objects.filter(Contact__id=data['id'])
            serialize=UserCallCenterListSerializer(module,many=True)
            for i in serialize.data:
                module1=UserCallCenterList.objects.get(id=i['id'])
                module1.Contact.remove(data['id'])
                module1.save()
            todaymod=UserTodayList.objects.filter(Q(Created_Date=data['Created_Date'])&Q(Today_List__contains=[{"id":data['id']}])).last()
            todayserialize=UserTodayListSerializer(todaymod)
            out=todayserialize.data
            new_today_list = []
            ContleadId= UserQualifiedLeads_I()#Transaction_Series(data['Organization_Id'],UserQualifiedLeads,"UserLeadfrom_contacts","ContleadId",'ContleadId')
            for y in out['Today_List']:
                if y['id']==data['id']:
                    data1={"ContleadId":ContleadId,"Organization_Id":y['Organization_Id'],"Salutation":"","LeadFirstName":y['Name'],"LeadLastName":"","CompanyName":y["Company_Name"],"PhoneNo":y['Mobile_Number'],
                           "EmailId":y['Email_Id'],"WebsiteURL":"","BuildingDoorNo":0,"StreetName":"","AreaName":"","City":y['City'],"State":y['State'],
                           "Country":y['Country'],"LeadSource":"","LeadIndustry":y['Industry_Type'],"LeadLocation":"","Job_Title":"","Lead_Status":"open",
                           "Lead_Owner":"","LeadCompanyTurnOver":0.0,"LeadNoOfEmployees":0,"Maps":"","LeadDescription":"","LeadType":"Others",
                           "ContactId":data['id'],"Created_By":data['User_Id'],"Updated_By":data['User_Id']}
                    leadmod=UserQualifiedLeadsSerializer(data=data1)
                    print(leadmod.is_valid())
                    print(leadmod.errors)
                    if leadmod.is_valid():
                        leadmod.save()
                else:
                    new_today_list.append(y)
            todaymod.Today_List = new_today_list
            todaymod.save()
            output=JSONRenderer().render("Lead Moved successfully")
            return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


    def delete(self, request, *args, **kwargs):
        try:
            db=request.headers
            data=request.query_params
            # data = request
            id = data['id']
            module = UserCallCenterList.objects.get(id=id).delete()
            output = JSONRenderer().render("Deleted Successfully")
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

@extend_schema_view(
    get=extend_schema(
        summary="List active call center lists for a user",
        parameters=[
            OpenApiParameter(name='Created_By', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the user who created the lists"),
            OpenApiParameter(name='Is_Deleted', type=OpenApiTypes.BOOL, location=OpenApiParameter.QUERY, required=False, description="Is deleted filter")
        ],
        responses={200: UserCallCenterListSerializers(many=True)}
    )
)
class UserCallCenterListAdditional(ListAPIView):
    queryset = UserCallCenterList.objects.all()
    serializer_class = UserCallCenterListSerializers
    authentication_classes = [JWTAuthentication]
    # permission_classes = [DjangoModelPermissions]

    def get_queryset(self):

        try:
            Created_By = self.request.GET.get('Created_By')
            Is_Deleted = self.request.GET.get('Is_Deleted')
            db=self.request.headers
            return UserCallCenterList.objects.filter(Q(Created_By=Created_By)&Q(Is_Deleted=False)).order_by('-Created_Date')
        except:
            return UserCallCenterList.objects.none()

@extend_schema_view(
    get=extend_schema(
        summary="List active call center lists without pagination",
        parameters=[
            OpenApiParameter(name='Created_By', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the user who created the lists"),
            OpenApiParameter(name='Organization_Id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the organization")
        ],
        responses={200: UserCallCenterListSerializers(many=True), 400: OpenApiTypes.OBJECT}
    )
)
class UserCallCenterListwithoutpagination(APIView):
    def get(self,request,*args,**kwargs):
        try:
            data=request.query_params
            module = UserCallCenterList.objects.filter(Q(Created_By=data['Created_By'])&Q(Is_Deleted=False)&Q(Organization_Id=data['Organization_Id'])).order_by("-id")
            serialize = UserCallCenterListSerializers(module,many=True)
            output = JSONRenderer().render(serialize.data)
            return HttpResponse(output, content_type='application/json',status=status.HTTP_200_OK)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class CallListPagination(PageNumberPagination):
    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100
@extend_schema_view(
    post=extend_schema(
        summary="Retrieve dashboard statistics for call center lists",
        description="Returns paginated call center list metrics like completed, pending, overdue, and follow-ups within organization / date-range / user filter.",
        request=inline_serializer(
            name="UserCallCenterListDashboardRequest",
            fields={
                "Organization_Id": serializers.IntegerField(required=False, allow_null=True),
                "StartDate": serializers.DateField(required=False, allow_null=True),
                "EndDate": serializers.DateField(required=False, allow_null=True),
                "UserId": serializers.IntegerField(required=False, allow_null=True),
                "AssignedId": serializers.IntegerField(required=False, allow_null=True),
            }
        ),
        responses={
            200: inline_serializer(
                name="UserCallCenterListDashboardResponse",
                fields={
                    "count": serializers.IntegerField(),
                    "next": serializers.CharField(allow_null=True),
                    "previous": serializers.CharField(allow_null=True),
                    "results": inline_serializer(
                        name="CallListDashboardItem",
                        fields={
                            "Id": serializers.IntegerField(),
                            "CallListName": serializers.CharField(),
                            "ListId": serializers.CharField(),
                            "Date": serializers.DateField(),
                            "TotalLeads": serializers.IntegerField(),
                            "Completed": serializers.IntegerField(),
                            "Pending": serializers.IntegerField(),
                            "Overdue": serializers.IntegerField(),
                            "FollowUps": serializers.IntegerField(),
                            "CompletionPercentage": serializers.FloatField(),
                            "Description": serializers.CharField()
                        },
                        many=True
                    )
                }
            ),
            400: OpenApiTypes.OBJECT
        }
    )
)
class UserCallCenterListDashboard(APIView):


    def post(self, request, *args, **kwargs):
        try:
            organization_id = request.data.get("Organization_Id")
            start_date = request.data.get("StartDate")
            end_date = request.data.get("EndDate")
            user_id = request.data.get("UserId")          # Created_By
            assigned_id = request.data.get("AssignedId")  # Assign_Id

            queryset = UserCallCenterList.objects.filter(
                Is_Deleted=False
            )

            if organization_id:
                queryset = queryset.filter(
                    Organization_Id_id=organization_id
                )

            if start_date:
                queryset = queryset.filter(
                    Created_Date__date__gte=start_date
                )

            if end_date:
                queryset = queryset.filter(
                    Created_Date__date__lte=end_date
                )

            if user_id:
                queryset = queryset.filter(
                    Created_By_id=user_id
                )

            queryset = queryset.order_by("-Created_Date")

            paginator = CallListPagination()
            page = paginator.paginate_queryset(queryset, request)

            today = date.today()

            response_data = []

            for obj in page:

                completed = 0
                pending = 0
                overdue = 0
                followups = 0

                industry_data = obj.ListIndustry or []

                total_leads = 0

                for item in industry_data:

                    # Assigned User Filter
                    if assigned_id:
                        if str(item.get("Assign_Id")) != str(assigned_id):
                            continue

                    total_leads += 1

                    call_status = str(
                        item.get("Call_Status", "")
                    ).strip().lower()

                    if call_status == "completed":
                        completed += 1

                    elif call_status == "pending":
                        pending += 1

                    elif call_status in [
                        "follow up",
                        "followup",
                        "follow-up"
                    ]:
                        followups += 1

                # Overdue Calculation
                if obj.Call_Date and obj.Call_Date < today:
                    overdue = pending
                    pending = 0

                completion_percentage = 0

                if total_leads:
                    completion_percentage = round(
                        (completed / total_leads) * 100,
                        2
                    )

                response_data.append({
                    "Id": obj.id,
                    "CallListName": obj.ListName,
                    "ListId": obj.ContactListId,
                    "Date": obj.Call_Date,
                    "TotalLeads": total_leads,
                    "Completed": completed,
                    "Pending": pending,
                    "Overdue": overdue,
                    "FollowUps": followups,
                    "CompletionPercentage": completion_percentage,
                    "Description": obj.Description
                })

            return paginator.get_paginated_response(
                response_data
            )

        except Exception as e:
            return Response(
                {
                    "message": str(e)
                },
                status=status.HTTP_400_BAD_REQUEST
            )

@extend_schema_view(
    post=extend_schema(
        summary="Create a new deal note",
        request=DealNotesSerializer,
        responses={201: DealNotesSerializer, 400: OpenApiTypes.OBJECT}
    ),
    get=extend_schema(
        summary="Retrieve a deal note",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the deal note")
        ],
        responses={200: DealNotesSerializer, 400: OpenApiTypes.OBJECT}
    ),
    put=extend_schema(
        summary="Update a deal note",
        request=DealNotesSerializer,
        responses={201: DealNotesSerializer, 400: OpenApiTypes.OBJECT}
    ),
    delete=extend_schema(
        summary="Soft-delete a deal note",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the deal note to soft-delete")
        ],
        responses={200: OpenApiTypes.STR, 400: OpenApiTypes.OBJECT}
    )
)
class DealNotesCRUD(APIView):
    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            db=request.headers
            # # data['DealNotes_Id'] = 'DEN' + str(ID(DealNotes,DealNotesSerializer,db['db'],'DealNotes_Id'))
            # data['DealNotes_Id']=Transaction_Series(data['Organization_Id'],DealNotes,"Deal_Notes","DealNotes_Id",data['DealNotes_Id'])
            Organizatio=DealNotes.objects.all().order_by('id').last()
            if not Organizatio:
                data['DealNotes_Id'] = "DEN000000001"
            Organizati = Organizatio.DealNotes_Id
            Organizat=int(Organizati[4:])
            Organiza=Organizat + 1
            Configur = "DEN" + str(Organiza).zfill(9)
            data['DealNotes_Id']= Configur
            serialize = DealNotesSerializer(data=data)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            db=request.headers
            id = data['id']
            module = DealNotes.objects.get(id=id)
            serializer = DealNotesSerializer(module)
            output = JSONRenderer().render(serializer.data)
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
    def put(self, request, *args, **kwargs):
        try:
            data = request.data
            # data = request
            db=request.headers
            id = data['id']
            module = DealNotes.objects.get(id=id)
            serialize = DealNotesSerializer(instance=module, data=request.data)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
    def delete(self, request, *args, **kwargs):
        try:
            db=request.headers
            data=request.query_params
            # data = request
            id = data['id']
            module1 = DealNotes.objects.get(id=id)
            module = DealNotes.objects.filter(id=id).update(Is_Deleted=True)
            output = JSONRenderer().render("Deleted Successfully")
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

# Deal Notes Additional Operation

@extend_schema_view(
    get=extend_schema(
        summary="List active notes for a specific deal",
        parameters=[
            OpenApiParameter(name='Deal_Id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the deal"),
            OpenApiParameter(name='Is_Deleted', type=OpenApiTypes.BOOL, location=OpenApiParameter.QUERY, required=True, description="Filter deleted or non-deleted notes"),
        ],
        responses={200: DealNotesSerializers(many=True)}
    )
)
class DealNotesMyAdditional(APIView):

    def get(self,request,*args,**kwargs):
        Is_Deleted=self.request.GET.get("Is_Deleted")
        Deal_Id=self.request.GET.get("Deal_Id")
        module=DealNotes.objects.filter(Q(Is_Deleted=Is_Deleted),Q(Deal_Id=Deal_Id)).order_by('-Created_Date')
        serialize=DealNotesSerializers(module,many=True)
        output = JSONRenderer().render(serialize.data)
        return HttpResponse(output, content_type='application/json')

# DealNotes search Operation
@extend_schema_view(
    get=extend_schema(
        summary="Search deal notes",
        parameters=[
            OpenApiParameter(name='Deal_Id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the deal"),
            OpenApiParameter(name='search', type=OpenApiTypes.STR, location=OpenApiParameter.QUERY, required=True, description="Search keyword in notes content")
        ],
        responses={200: DealNotesSerializer(many=True), 400: OpenApiTypes.OBJECT}
    )
)
class DealNotesSearch(ListAPIView):
    queryset=DealNotes.objects.all()
    authentication_classes = [JWTAuthentication]
    permission_classes=[DjangoModelPermissions]
    def get(self,request,*args,**kwargs):

        try:
            data=request.query_params
            db=request.headers
            module=DealNotes.objects.filter(Q(Notes__icontains=data['search']),Q(Is_Deleted__exact=False),Q(Deal_Id=data['Deal_Id']))

            # ## print(module)
            serialize=DealNotesSerializer(module,many=True)
            output = JSONRenderer().render(serialize.data)
            # ## print(serialize.data)
            return HttpResponse(output,content_type='application/json',status=status.HTTP_200_OK)

        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

@extend_schema_view(
    post=extend_schema(
        summary="Create a new Knowlarity configuration",
        request=KnowlarityConfigurationSerializer,
        responses={201: KnowlarityConfigurationSerializer, 400: OpenApiTypes.OBJECT}
    ),
    get=extend_schema(
        summary="Retrieve Knowlarity configuration for a user",
        parameters=[
            OpenApiParameter(name='User_Id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the user")
        ],
        responses={200: KnowlarityConfigurationSerializer, 400: OpenApiTypes.OBJECT}
    ),
    put=extend_schema(
        summary="Update a Knowlarity configuration",
        request=KnowlarityConfigurationSerializer,
        responses={201: KnowlarityConfigurationSerializer, 400: OpenApiTypes.OBJECT}
    ),
    delete=extend_schema(
        summary="Delete a Knowlarity configuration",
        parameters=[
            OpenApiParameter(name='id', type=OpenApiTypes.INT, location=OpenApiParameter.QUERY, required=True, description="ID of the configuration to delete")
        ],
        responses={200: OpenApiTypes.STR, 400: OpenApiTypes.OBJECT}
    )
)
class KnowlarityConfigurationCRUD(APIView):

    def post(self, request, *args, **kwargs):
        try:
            data = request.data
            db=request.headers
            serialize = KnowlarityConfigurationSerializer(data=data)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            headers=request.headers
            id = data['User_Id']
            module = KnowlarityConfiguration.objects.get(User_Id=id)
            serializer = KnowlarityConfigurationSerializer(module)
            output = JSONRenderer().render(serializer.data)
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, *args, **kwargs):
        try:
            data = request.data
            db=request.headers
            id=data['id']
            module = KnowlarityConfiguration.objects.get(id=id)
            serialize = KnowlarityConfigurationSerializer(instance=module, data=request.data)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_201_CREATED)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, *args, **kwargs):
        try:
            db=request.headers
            data=request.query_params
            # data = request
            id = data['id']
            module1 = KnowlarityConfiguration.objects.get(id=id).delete()
            output = JSONRenderer().render("Deleted Successfully")
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)


def UserRemainder_I():
    last_reminder = UserRemainder.objects.order_by('id').last()
    if not last_reminder or not getattr(last_reminder, 'Remainder_Id', None):
        return 'REM000000001'
    try:
        last_reminder_id = last_reminder.Remainder_Id
        new_reminder_number = int(last_reminder_id[3:]) + 1
        return 'REM' + str(new_reminder_number).zfill(9)
    except Exception:
        return f'REM{last_reminder.id + 1:09d}'


class UserQualifiedLeadsActivitiesCRUD(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    @transaction.atomic
    def post(self, request, *args, **kwargs):
        try:
            data = request.data.copy()
            last_task = UserQualifiedLeadsActivities.objects.order_by('id').last()
            if not last_task or not getattr(last_task, 'UserQualifiedLeadsActivities_Id', None):
                data["UserQualifiedLeadsActivities_Id"] = 'UAC000000001'
            else:
                try:
                    last_id = last_task.UserQualifiedLeadsActivities_Id
                    new_id_number = int(last_id[3:]) + 1
                    data["UserQualifiedLeadsActivities_Id"] = 'UAC' + str(new_id_number).zfill(9)
                except Exception:
                    data["UserQualifiedLeadsActivities_Id"] = f'UAC{last_task.id + 1:09d}'

            reminder_payload = data.get("Reminder_Payload")

            if isinstance(reminder_payload, dict) and reminder_payload:
                allowed_fields = {
                    "RemainderDueDate",
                    "Repeat_EveryDay",
                    "DueDate",
                    "ReminderFor",
                    "RemainderMessage",
                    "Status"
                }

                cleaned_payload = {
                    key: value
                    for key, value in reminder_payload.items()
                    if key in allowed_fields
                }

                if cleaned_payload:
                    cleaned_payload["Remainder_Id"] = UserRemainder_I()
                    if "Created_By" in data and data["Created_By"]:
                        user_cb = data["Created_By"]
                        cleaned_payload["Created_By"] = User.objects.get(id=user_cb) if isinstance(user_cb, int) or (isinstance(user_cb, str) and user_cb.isdigit()) else request.user
                    else:
                        cleaned_payload["Created_By"] = request.user

                    if "Updated_By" in data and data["Updated_By"]:
                        user_ub = data["Updated_By"]
                        cleaned_payload["Updated_By"] = User.objects.get(id=user_ub) if isinstance(user_ub, int) or (isinstance(user_ub, str) and user_ub.isdigit()) else request.user
                    else:
                        cleaned_payload["Updated_By"] = request.user

                    if "DueDate" not in cleaned_payload:
                        cleaned_payload["DueDate"] = date.today()

                    reminder_instance = UserRemainder.objects.create(**cleaned_payload)
                    data["Reminder_Id"] = reminder_instance.pk

            data.pop("Reminder_Payload", None)
            serializer = UserQualifiedLeadsActivitiesSerializer(data=data)

            if serializer.is_valid():
                serializer.save()
                return HttpResponse(JSONRenderer().render(serializer.data), content_type="application/json", status=status.HTTP_201_CREATED)

            return HttpResponse(JSONRenderer().render(serializer.errors), content_type="application/json", status=status.HTTP_400_BAD_REQUEST)

        except Exception as e:
            return HttpResponse(JSONRenderer().render({"Error": str(e)}), content_type="application/json", status=status.HTTP_400_BAD_REQUEST)

    def get(self, request, *args, **kwargs):
        try:
            data = request.query_params
            id = data.get('id')
            module = UserQualifiedLeadsActivities.objects.get(id=id)
            serializer = UserQualifiedLeadsActivitiesSerializers(module)
            output = JSONRenderer().render(serializer.data)
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def put(self, request, *args, **kwargs):
        try:
            data = request.data.copy() if hasattr(request.data, 'copy') else dict(request.data)
            id = data.get('id')
            if 'Reminder_Id' in data and data['Reminder_Id'] != " " and data['Reminder_Id'] is not None:
                Reminder_Id = data['Reminder_Id']
                if isinstance(Reminder_Id, dict) and 'id' in Reminder_Id:
                    Reminder = UserRemainder.objects.get(id=Reminder_Id['id'])
                    seriReminder = UserRemainderSerializer(Reminder, data=data['Reminder_Id'], partial=True)
                    if seriReminder.is_valid():
                        seriReminder.save()
                        data['Reminder_Id'] = Reminder.id
                    else:
                        return HttpResponse(JSONRenderer().render(seriReminder.errors), status=status.HTTP_400_BAD_REQUEST)
                elif isinstance(Reminder_Id, dict):
                    reminder = Reminder_Id
                    reminder['Remainder_Id'] = UserRemainder_I()
                    if 'Created_By' in data and data['Created_By']:
                        user_cb = data['Created_By']
                        reminder['Created_By'] = User.objects.get(id=user_cb) if isinstance(user_cb, int) or (isinstance(user_cb, str) and user_cb.isdigit()) else request.user
                    else:
                        reminder['Created_By'] = request.user

                    if 'Updated_By' in data and data['Updated_By']:
                        user_ub = data['Updated_By']
                        reminder['Updated_By'] = User.objects.get(id=user_ub) if isinstance(user_ub, int) or (isinstance(user_ub, str) and user_ub.isdigit()) else request.user
                    else:
                        reminder['Updated_By'] = request.user

                    module_rem = UserRemainder.objects.create(**reminder)
                    data['Reminder_Id'] = module_rem.pk

            module = UserQualifiedLeadsActivities.objects.get(id=id)
            serialize = UserQualifiedLeadsActivitiesSerializer(instance=module, data=data, partial=True)
            if serialize.is_valid():
                serialize.save()
                output = JSONRenderer().render(serialize.data)
                return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)
            output = JSONRenderer().render(serialize.errors)
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

    def delete(self, request, *args, **kwargs):
        try:
            data = request.query_params
            id = data.get('id')
            module1 = UserQualifiedLeadsActivities.objects.get(id=id)
            if module1.Reminder_Id is not None:
                try:
                    UserRemainder.objects.filter(id=module1.Reminder_Id.id).update(Is_Deleted=True)
                except Exception as reminder_error:
                    print("Reminder Delete Error :", reminder_error)
            UserQualifiedLeadsActivities.objects.filter(id=id).update(Is_Deleted=True)
            output = JSONRenderer().render("Deleted Successfully")
            return HttpResponse(output, content_type='application/json')
        except Exception as e:
            output = JSONRenderer().render({"Error": str(e)})
            return HttpResponse(output, content_type='application/json', status=status.HTTP_400_BAD_REQUEST)

class UserQualifiedLeadsActivitiesMyAdditional(APIView):
    def get(self,request,*args,**kwargs):
        Lead_Id = self.request.GET.get("Lead_Id")
        if not Lead_Id:
            return HttpResponse(JSONRenderer().render([]), content_type='application/json', status=status.HTTP_200_OK)
        module = UserQualifiedLeadsActivities.objects.filter(Q(Is_Deleted=False) & Q(Lead_Id=Lead_Id)).select_related('Lead_Id', 'Created_By', 'Updated_By').order_by('-Created_Date')
        serialize = UserQualifiedLeadsActivitiesSerializers(module, many=True)
        output = JSONRenderer().render(serialize.data)
        return HttpResponse(output, content_type='application/json', status=status.HTTP_200_OK)


@extend_schema(
    parameters=[
        OpenApiParameter(name='search', type=OpenApiTypes.STR, required=False, description="Search keyword (Deal Name, Code, Type, Company, Lead, Contact, Phone, Status, Stage, Source)"),
        OpenApiParameter(name='User_Id', type=OpenApiTypes.INT, required=False, description="Filter deals created by specific User ID"),
        OpenApiParameter(name='page', type=OpenApiTypes.INT, required=False, description="Page number (default: 1)"),
    ],
    responses={200: DealSerializers(many=True)}
)
class DealSearch(ListAPIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]
    queryset = Deal.objects.all()
    serializer_class = DealSerializers

    def get_queryset(self):
        search_query = (self.request.query_params.get('search') or self.request.GET.get('search') or '').strip()
        user_id = self.request.query_params.get('User_Id') or self.request.GET.get('User_Id')

        module = Deal.objects.filter(Is_Deleted=False)

        if search_query:
            text_filter = (
                Q(Lead_Id__CompanyName__icontains=search_query) |
                Q(Lead_Id__PhoneNo__icontains=search_query) |
                Q(Lead_Id__EmailId__icontains=search_query) |
                Q(Deal_Name__icontains=search_query) |
                Q(Deal_Code__icontains=search_query) |
                Q(Deal_Type__icontains=search_query) |
                Q(Account_Name__icontains=search_query) |
                Q(Lead_Name__icontains=search_query) |
                Q(Contact_Person__icontains=search_query) |
                Q(Phoene__icontains=search_query) |
                Q(Deal_Owner__icontains=search_query) |
                Q(Current_Status__icontains=search_query) |
                Q(Deal_Stage__icontains=search_query) |
                Q(Lead_Source__icontains=search_query) |
                Q(Deal_Probablity__icontains=search_query)
            )
            if search_query.isdigit():
                text_filter |= Q(Amount=int(search_query))
            module = module.filter(text_filter)

        if user_id and str(user_id).strip().isdigit():
            module = module.filter(Created_By=int(user_id))

        return module.order_by('-Created_Date')


@extend_schema(
    request=inline_serializer(
        name='UserQualifiedLeadsFilterRequest',
        fields={
            'LeadId': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Lead ID / Code"),
            'LeadFirstName': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Lead First Name"),
            'LeadLastName': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Lead Last Name"),
            'CompanyName': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Company Name"),
            'Lead_Owner': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Lead Owner Name"),
            'owner_id': serializers.IntegerField(required=False, allow_null=True, help_text="Filter by Lead Owner User ID"),
            'Country': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Country"),
            'City': serializers.CharField(required=False, allow_blank=True, help_text="Filter by City"),
            'LeadSource': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Lead Source"),
            'Lead_Industry': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Industry"),
            'Lead_Status': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Lead Status"),
            'Created_Date': serializers.JSONField(required=False, help_text="Date string or date range list [start_date, end_date]"),
            'from': serializers.CharField(required=False, allow_blank=True, help_text="Start date (YYYY-MM-DD)"),
            'to': serializers.CharField(required=False, allow_blank=True, help_text="End date (YYYY-MM-DD)"),
            'page': serializers.IntegerField(required=False, default=1, help_text="Page number")
        }
    ),
    responses={200: OpenApiTypes.OBJECT}
)
class UserQualifiedLeadsFilter(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        try:
            data = request.data if isinstance(request.data, dict) else {}

            filters = {"Is_Deleted": False}

            if data.get("LeadId"):
                filters["LeadId__icontains"] = str(data["LeadId"]).strip()

            if data.get("LeadFirstName"):
                filters["LeadFirstName__icontains"] = str(data["LeadFirstName"]).strip()

            if data.get("LeadLastName"):
                filters["LeadLastName__icontains"] = str(data["LeadLastName"]).strip()

            if data.get("CompanyName"):
                filters["CompanyName__icontains"] = str(data["CompanyName"]).strip()

            if data.get("Lead_Owner"):
                filters["Lead_Owner__icontains"] = str(data["Lead_Owner"]).strip()

            if data.get("owner_id") and str(data["owner_id"]).isdigit():
                filters["Lead_Owner_Id_id"] = int(data["owner_id"])

            if data.get("Country"):
                filters["Country__icontains"] = str(data["Country"]).strip()

            if data.get("City"):
                filters["City__icontains"] = str(data["City"]).strip()

            if data.get("LeadSource"):
                filters["LeadSource__icontains"] = str(data["LeadSource"]).strip()

            if data.get("Lead_Industry"):
                filters["Lead_Industry__icontains"] = str(data["Lead_Industry"]).strip()

            if data.get("Lead_Status"):
                filters["Lead_Status__icontains"] = str(data["Lead_Status"]).strip()

            # Flexible date range support
            from_val = data.get('from') or data.get('start_date')
            to_val = data.get('to') or data.get('end_date')
            created_date_param = data.get("Created_Date")

            if isinstance(created_date_param, list) and len(created_date_param) == 2:
                filters["Created_Date__range"] = created_date_param
            elif from_val and to_val:
                filters["Created_Date__range"] = [from_val, to_val]
            elif from_val:
                filters["Created_Date__gte"] = from_val
            elif to_val:
                filters["Created_Date__lte"] = to_val
            elif isinstance(created_date_param, str) and created_date_param.strip():
                filters["Created_Date__date"] = created_date_param.strip()

            page = data.get("page", 1)

            return requestget(
                model=UserQualifiedLeads,
                serializer=UserQualifiedLeadsSerializers,
                data=filters,
                page=page,
                Operator="and"
            )

        except Exception as e:
            return HttpResponse(
                JSONRenderer().render({"Error": str(e)}),
                content_type='application/json',
                status=status.HTTP_400_BAD_REQUEST
            )


@extend_schema(
    request=inline_serializer(
        name='DealFilterRequest',
        fields={
            'Deal_Name': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Deal Name"),
            'Deal_Stage': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Deal Stage"),
            'Deal_Type': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Deal Type"),
            'Company': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Company / Account Name"),
            'Contact': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Contact Person"),
            'Deal_Owner': serializers.CharField(required=False, allow_blank=True, help_text="Filter by Deal Owner Name"),
            'Min_Value': serializers.FloatField(required=False, allow_null=True, help_text="Minimum Deal Amount"),
            'Max_Value': serializers.FloatField(required=False, allow_null=True, help_text="Maximum Deal Amount"),
            'Created_By': serializers.IntegerField(required=False, allow_null=True, help_text="Filter by Creator User ID"),
            'Expected_Close_Date': serializers.CharField(required=False, allow_blank=True, help_text="Expected Close Date (YYYY-MM-DD)"),
            'from': serializers.CharField(required=False, allow_blank=True, help_text="Start date boundary"),
            'to': serializers.CharField(required=False, allow_blank=True, help_text="End date boundary"),
            'page': serializers.IntegerField(required=False, default=1, help_text="Page number")
        }
    ),
    responses={200: OpenApiTypes.OBJECT}
)
class DealFilter(APIView):
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        try:
            data = request.data if isinstance(request.data, dict) else {}
            filters = {"Is_Deleted": False}

            if data.get("Deal_Name"):
                filters["Deal_Name__icontains"] = str(data["Deal_Name"]).strip()

            if data.get("Deal_Stage"):
                filters["Deal_Stage__icontains"] = str(data["Deal_Stage"]).strip()

            if data.get("Deal_Type"):
                filters["Deal_Type__icontains"] = str(data["Deal_Type"]).strip()

            if data.get("Company"):
                filters["Account_Name__icontains"] = str(data["Company"]).strip()

            if data.get("Contact"):
                filters["Contact_Person__icontains"] = str(data["Contact"]).strip()

            if data.get("Deal_Owner"):
                filters["Deal_Owner__icontains"] = str(data["Deal_Owner"]).strip()

            if data.get("Min_Value") is not None and str(data.get("Min_Value")).strip() != "":
                filters["Amount__gte"] = float(data["Min_Value"])

            if data.get("Max_Value") is not None and str(data.get("Max_Value")).strip() != "":
                filters["Amount__lte"] = float(data["Max_Value"])

            if data.get("Created_By") and str(data["Created_By"]).isdigit():
                filters["Created_By"] = int(data["Created_By"])

            if data.get("Expected_Close_Date"):
                filters["ExpClosing_Date__date"] = str(data["Expected_Close_Date"]).strip()

            from_val = data.get('from') or data.get('start_date')
            to_val = data.get('to') or data.get('end_date')
            if from_val and to_val:
                filters["Created_Date__range"] = [from_val, to_val]

            page = data.get("page", 1)
            return requestget(model=Deal, serializer=DealSerializers, data=filters, page=page, Operator='and')
        except Exception as e:
            return HttpResponse(
                JSONRenderer().render({"Error": str(e)}),
                content_type='application/json',
                status=status.HTTP_400_BAD_REQUEST
            )


@extend_schema_view(
    post=extend_schema(
        summary="Manual Lead Assignment to a Lead Owner",
        request=inline_serializer(
            name='UserQualifiedLeadManualAssignRequest',
            fields={
                'lead_ids': serializers.ListField(child=serializers.IntegerField(), required=True, help_text="List of Lead IDs or single integer/string"),
                'lead_owner_id': serializers.IntegerField(required=True, help_text="User ID of the new Lead Owner")
            }
        ),
        responses={200: OpenApiTypes.OBJECT, 400: OpenApiTypes.OBJECT, 404: OpenApiTypes.OBJECT}
    )
)
class userqualifiedlead_manual_assigning_CRUD(ListAPIView):
    queryset = UserQualifiedLeads.objects.all()
    serializer_class = UserQualifiedLeadsSerializer
    authentication_classes = [JWTAuthentication]
    permission_classes = [IsAuthenticated]

    def post(self, request, *args, **kwargs):
        try:
            payload = request.data
            lead_ids = payload.get("lead_ids")
            lead_owner_id = payload.get("lead_owner_id")

            if not lead_ids:
                return Response({"error": "lead_ids required"}, status=status.HTTP_400_BAD_REQUEST)

            if not lead_owner_id:
                return Response({"error": "lead_owner_id required"}, status=status.HTTP_400_BAD_REQUEST)

            if isinstance(lead_ids, (int, str)):
                if isinstance(lead_ids, str) and "," in lead_ids:
                    lead_ids = [int(x.strip()) for x in lead_ids.split(",") if x.strip()]
                else:
                    lead_ids = [int(lead_ids)]

            lead_owner = User.objects.filter(id=lead_owner_id).first()
            if not lead_owner:
                return Response({"error": f"Lead owner user with ID {lead_owner_id} not found"}, status=status.HTTP_404_NOT_FOUND)

            leads = list(UserQualifiedLeads.objects.filter(id__in=lead_ids, Is_Deleted=False))

            if not leads:
                return Response({"error": "No leads found"}, status=status.HTTP_404_NOT_FOUND)

            owner_full_name = f"{lead_owner.first_name or ''} {lead_owner.last_name or ''}".strip() or lead_owner.username
            updated_by_user = request.user if (request.user and request.user.is_authenticated) else lead_owner

            for lead in leads:
                lead.Lead_Owner = owner_full_name
                lead.Lead_Owner_Id = lead_owner
                lead.Updated_By = updated_by_user
                lead.Updated_Date = timezone.now()

            UserQualifiedLeads.objects.bulk_update(
                leads,
                ["Lead_Owner", "Lead_Owner_Id", "Updated_By", "Updated_Date"]
            )

            return Response({
                "message": "Leads assigned successfully",
                "assigned_count": len(leads),
                "lead_owner": owner_full_name
            }, status=status.HTTP_200_OK)

        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)


class UserQualifiedLeadsExport(APIView):
    """
    Export leads to CSV.
    GET  → exports all active leads.
    POST → accepts filter params (same as UserQualifiedLeadsFilter) and exports filtered results.
    Optional POST body params: LeadId, LeadFirstName, LeadLastName, CompanyName,
    Lead_Owner, Country, City, LeadSource, Lead_Industry, Lead_Status, from, to, ids (list).
    """

    def _build_queryset(self, data):
        qs = UserQualifiedLeads.objects.filter(Is_Deleted=False).order_by('-id')

        # Filter by specific ids list if provided
        ids = data.get('ids')
        if ids:
            if isinstance(ids, str):
                ids = [i.strip() for i in ids.split(',') if i.strip()]
            qs = qs.filter(id__in=ids)
            return qs

        if data.get('LeadId'):
            qs = qs.filter(LeadId__icontains=data['LeadId'])
        if data.get('LeadFirstName'):
            qs = qs.filter(LeadFirstName__icontains=data['LeadFirstName'])
        if data.get('LeadLastName'):
            qs = qs.filter(LeadLastName__icontains=data['LeadLastName'])
        if data.get('CompanyName'):
            qs = qs.filter(CompanyName__icontains=data['CompanyName'])
        if data.get('Lead_Owner'):
            qs = qs.filter(Lead_Owner__icontains=data['Lead_Owner'])
        if data.get('Country'):
            qs = qs.filter(Country__icontains=data['Country'])
        if data.get('City'):
            qs = qs.filter(City__icontains=data['City'])
        if data.get('LeadSource'):
            qs = qs.filter(LeadSource__icontains=data['LeadSource'])
        if data.get('Lead_Industry'):
            qs = qs.filter(Lead_Industry__icontains=data['Lead_Industry'])
        if data.get('Lead_Status'):
            qs = qs.filter(Lead_Status__icontains=data['Lead_Status'])
        if data.get('from'):
            qs = qs.filter(Created_Date__date__gte=data['from'])
        if data.get('to'):
            qs = qs.filter(Created_Date__date__lte=data['to'])

        return qs

    def _write_csv(self, queryset):
        response = HttpResponse(content_type='text/csv; charset=utf-8')
        response['Content-Disposition'] = 'attachment; filename="leads_export.csv"'
        response['Access-Control-Expose-Headers'] = 'Content-Disposition'

        # Write UTF-8 BOM for Microsoft Excel / WPS Office compatibility
        response.write('\ufeff')

        writer = csv.writer(response)
        writer.writerow([
            'Lead ID', 'First Name', 'Last Name', 'Email',
            'Phone', 'Mobile', 'Company', 'Job Title',
            'Lead Source', 'Lead Status', 'Lead Stage',
            'Industry', 'Country', 'State', 'City',
            'Pincode', 'Lead Owner', 'Lead Score',
            'Created Date',
        ])

        for lead in queryset.values(
            'LeadId', 'LeadFirstName', 'LeadLastName', 'EmailId',
            'PhoneNo', 'Mobile_No', 'CompanyName', 'Job_Title',
            'LeadSource', 'Lead_Status', 'Lead_Stage',
            'Lead_Industry', 'Country', 'State', 'City',
            'Pincode', 'Lead_Owner', 'LeadScore',
            'Created_Date',
        ):
            writer.writerow([
                lead.get('LeadId', ''),
                lead.get('LeadFirstName', ''),
                lead.get('LeadLastName', ''),
                lead.get('EmailId', ''),
                lead.get('PhoneNo', ''),
                lead.get('Mobile_No', ''),
                lead.get('CompanyName', ''),
                lead.get('Job_Title', ''),
                lead.get('LeadSource', ''),
                lead.get('Lead_Status', ''),
                lead.get('Lead_Stage', ''),
                lead.get('Lead_Industry', ''),
                lead.get('Country', ''),
                lead.get('State', ''),
                lead.get('City', ''),
                lead.get('Pincode', ''),
                lead.get('Lead_Owner', ''),
                lead.get('LeadScore', ''),
                str(lead.get('Created_Date', ''))[:10] if lead.get('Created_Date') else '',
            ])

        return response

    def get(self, request, *args, **kwargs):
        try:
            qs = self._build_queryset({})
            return self._write_csv(qs)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)

    def post(self, request, *args, **kwargs):
        try:
            qs = self._build_queryset(request.data)
            return self._write_csv(qs)
        except Exception as e:
            return Response({"error": str(e)}, status=status.HTTP_400_BAD_REQUEST)