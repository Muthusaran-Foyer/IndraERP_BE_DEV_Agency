from django.core.management.base import BaseCommand
from django.db import transaction
from notificationapp.models.workflow import (
    NotificationEvent,
    NotificationWorkflow,
    NotificationTemplate
)

HTML_TEMPLATE_CONTENT = """<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>New Agency Enquiry Created</title>
    <style>
        body { font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f4f6f8; color: #333333; margin: 0; padding: 0; }
        .container { max-width: 600px; margin: 40px auto; background: #ffffff; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 15px rgba(0, 0, 0, 0.05); }
        .header { background-color: #4f46e5; color: #ffffff; padding: 25px 30px; text-align: center; }
        .header h1 { margin: 0; font-size: 22px; font-weight: 600; }
        .header p { margin: 5px 0 0 0; font-size: 13px; opacity: 0.9; }
        .content { padding: 30px; }
        .intro { font-size: 15px; line-height: 1.5; margin-bottom: 20px; }
        .detail-table { width: 100%; border-collapse: collapse; margin: 20px 0; }
        .detail-table td { padding: 12px; border-bottom: 1px solid #eef2f6; font-size: 14px; }
        .detail-table td.label { font-weight: 600; color: #4b5563; width: 35%; background-color: #f9fafb; }
        .detail-table td.value { color: #1f2937; }
        .footer { background-color: #f9fafb; text-align: center; padding: 20px; font-size: 12px; color: #9ca3af; border-top: 1px solid #f3f4f6; }
        .badge { display: inline-block; padding: 4px 8px; background-color: #e0e7ff; color: #3730a3; border-radius: 4px; font-size: 12px; font-weight: 600; }
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>New Agency Enquiry Created</h1>
            <p>Indra ERP Notification System</p>
        </div>
        <div class="content">
            <p class="intro">Hello,</p>
            <p class="intro">A new Agency Enquiry has been registered in the system. Below are the details:</p>
            
            <table class="detail-table">
                <tr>
                    <td class="label">Enquiry Code</td>
                    <td class="value"><span class="badge">{{ e_code|default:id }}</span></td>
                </tr>
                <tr>
                    <td class="label">Enquiry Date</td>
                    <td class="value">{{ e_date|default:"N/A" }}</td>
                </tr>
                <tr>
                    <td class="label">Customer Name</td>
                    <td class="value"><strong>{{ e_customer_id_name|default:customer_name|default:"N/A" }}</strong></td>
                </tr>
                <tr>
                    <td class="label">Contact Person</td>
                    <td class="value">{{ e_contact_id_name|default:"N/A" }}</td>
                </tr>
                <tr>
                    <td class="label">Sales Person</td>
                    <td class="value">{{ sales_person_name|default:e_sales_person_name|default:"N/A" }}</td>
                </tr>
                <tr>
                    <td class="label">Created By</td>
                    <td class="value">{{ created_by_name|default:creator_email|default:"N/A" }}</td>
                </tr>
                {% if total_value %}
                <tr>
                    <td class="label">Total Quantity</td>
                    <td class="value"><strong>{{ total_value }}</strong></td>
                </tr>
                {% endif %}
            </table>

            <p class="intro">Please log in to the Indra ERP portal to inspect full details.</p>
        </div>
        <div class="footer">
            <p>This is an automated notification from Indra ERP. Please do not reply directly to this email.</p>
        </div>
    </div>
</body>
</html>"""

class Command(BaseCommand):
    help = "Creates or updates NotificationEvent, NotificationWorkflow, and NotificationTemplate for Agency Enquiry Creation."

    def handle(self, *args, **options):
        with transaction.atomic():
            # 1. Get or Create NotificationEvent for AGENCY_ENQUIRY_CREATED
            event, created_event = NotificationEvent.objects.update_or_create(
                event_code="AGENCY_ENQUIRY_CREATED",
                defaults={
                    "event_name": "Agency Enquiry Created",
                    "app_name": "agencyapp",
                    "model_name": "tblenquiryheader",
                    "is_active": True
                }
            )
            event_status = "Created" if created_event else "Updated"
            self.stdout.write(self.style.SUCCESS(f"{event_status} NotificationEvent: {event.event_code}"))

            # 2. Get or Create NotificationWorkflow
            workflow, created_wf = NotificationWorkflow.objects.update_or_create(
                event=event,
                workflow_name="Agency Enquiry Creation Notification",
                defaults={
                    "workflow_type": "NOTIFICATION",
                    "is_active": True,
                    "priority": 1,
                    "stop_after_match": False
                }
            )
            wf_status = "Created" if created_wf else "Updated"
            self.stdout.write(self.style.SUCCESS(f"{wf_status} NotificationWorkflow: {workflow.workflow_name}"))

            # 3. Create or Update NotificationTemplate with raw HTML in template_file
            template, created_tpl = NotificationTemplate.objects.update_or_create(
                workflow=workflow,
                defaults={
                    "subject": "New Agency Enquiry Created: {{ e_code }}",
                    "template_file": HTML_TEMPLATE_CONTENT,
                    "html_enabled": True
                }
            )
            tpl_status = "Created" if created_tpl else "Updated"
            self.stdout.write(self.style.SUCCESS(f"{tpl_status} NotificationTemplate ID {template.id} for workflow '{workflow.workflow_name}'"))

            # Also update workflow 56 if present
            wf56 = NotificationWorkflow.objects.filter(event=event, workflow_name="agency creation").first()
            if wf56:
                NotificationTemplate.objects.update_or_create(
                    workflow=wf56,
                    defaults={
                        "subject": "New Agency Enquiry Created: {{ e_code }}",
                        "template_file": HTML_TEMPLATE_CONTENT,
                        "html_enabled": True
                    }
                )
                self.stdout.write(self.style.SUCCESS(f"Updated NotificationTemplate for workflow 'agency creation' (ID {wf56.id})"))

        self.stdout.write(self.style.SUCCESS("Successfully created/updated NotificationTemplate record in database!"))

