import re
from django.core.management.base import BaseCommand
from django.db import transaction
from django.apps import apps
from notificationapp.models.workflow import (
    NotificationEvent,
    NotificationWorkflow,
    NotificationTemplate
)

def build_html_template(event_name, event_code):
    """
    Generates a clean, professional HTML email template string for any notification event.
    """
    formatted_title = event_name if event_name else event_code.replace('_', ' ').title()
    
    html = f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <title>{formatted_title}</title>
    <style>
        body {{ font-family: 'Segoe UI', Tahoma, Geneva, Verdana, sans-serif; background-color: #f4f6f8; color: #333333; margin: 0; padding: 0; }}
        .container {{ max-width: 600px; margin: 40px auto; background: #ffffff; border-radius: 8px; overflow: hidden; box-shadow: 0 4px 15px rgba(0, 0, 0, 0.05); }}
        .header {{ background-color: #4f46e5; color: #ffffff; padding: 25px 30px; text-align: center; }}
        .header h1 {{ margin: 0; font-size: 22px; font-weight: 600; }}
        .header p {{ margin: 5px 0 0 0; font-size: 13px; opacity: 0.9; }}
        .content {{ padding: 30px; }}
        .intro {{ font-size: 15px; line-height: 1.5; margin-bottom: 20px; }}
        .detail-table {{ width: 100%; border-collapse: collapse; margin: 20px 0; }}
        .detail-table td {{ padding: 12px; border-bottom: 1px solid #eef2f6; font-size: 14px; }}
        .detail-table td.label {{ font-weight: 600; color: #4b5563; width: 35%; background-color: #f9fafb; }}
        .detail-table td.value {{ color: #1f2937; }}
        .footer {{ background-color: #f9fafb; text-align: center; padding: 20px; font-size: 12px; color: #9ca3af; border-top: 1px solid #f3f4f6; }}
        .badge {{ display: inline-block; padding: 4px 8px; background-color: #e0e7ff; color: #3730a3; border-radius: 4px; font-size: 12px; font-weight: 600; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1>{formatted_title}</h1>
            <p>Indra ERP Notification System</p>
        </div>
        <div class="content">
            <p class="intro">Hello,</p>
            <p class="intro">A new event <strong>{formatted_title}</strong> has been registered in the system. Details below:</p>
            
            <table class="detail-table">
                <tr>
                    <td class="label">Document Reference</td>
                    <td class="value"><span class="badge">{{{{ document_reference|default:schedule_code|default:cr_code|default:rfq_code|default:e_code|default:q_code|default:so_code|default:s_code|default:sh_code|default:code|default:id }}}}</span></td>
                </tr>
                <tr>
                    <td class="label">Created By (Who)</td>
                    <td class="value">{{{{ created_by_name|default:creator_email|default:"System User" }}}}</td>
                </tr>
                {{% if amount_received %}}
                <tr>
                    <td class="label">Amount Received</td>
                    <td class="value"><strong style="color: #059669; font-size: 14px;">{{{{ amount_received }}}}</strong></td>
                </tr>
                {{% endif %}}
                {{% if commission_amount %}}
                <tr>
                    <td class="label">Commission Amount</td>
                    <td class="value"><strong>{{{{ commission_amount }}}}</strong></td>
                </tr>
                {{% endif %}}
                {{% if total_value and not amount_received %}}
                <tr>
                    <td class="label">Total Value / Qty</td>
                    <td class="value"><strong>{{{{ total_value }}}}</strong></td>
                </tr>
                {{% endif %}}
                {{% if customer_name or party_name or e_customer_id_name %}}
                <tr>
                    <td class="label">Customer / Party</td>
                    <td class="value"><strong>{{{{ customer_name|default:party_name|default:e_customer_id_name }}}}</strong></td>
                </tr>
                {{% endif %}}
                {{% if shipment_code %}}
                <tr>
                    <td class="label">Shipment Reference</td>
                    <td class="value"><span class="badge" style="background-color: #f1f5f9; color: #475569;">{{{{ shipment_code }}}}</span></td>
                </tr>
                {{% endif %}}
                {{% if sales_person_name %}}
                <tr>
                    <td class="label">Sales Person</td>
                    <td class="value">{{{{ sales_person_name }}}}</td>
                </tr>
                {{% endif %}}
            </table>

            <p class="intro">Please log in to the Indra ERP portal to inspect full record details.</p>
        </div>
        <div class="footer">
            <p>This is an automated notification from Indra ERP. Please do not reply directly to this email.</p>
        </div>
    </div>
</body>
</html>"""
    return html

class Command(BaseCommand):
    help = "Creates or updates NotificationTemplate database records for ALL NotificationEvents and NotificationWorkflows."

    def add_arguments(self, parser):
        parser.add_argument(
            '--force',
            action='store_true',
            help='Overwrite existing NotificationTemplate contents with newly generated template HTML.'
        )

    def handle(self, *args, **options):
        force = options.get('force', False)
        
        events = NotificationEvent.objects.filter(app_name='agencyapp')
        if not events.exists():
            self.stdout.write(self.style.WARNING("No NotificationEvent records found in the database."))
            return

        self.stdout.write(self.style.MIGRATE_HEADING(f"Found {events.count()} NotificationEvent records in database. Processing templates..."))

        total_created = 0
        total_updated = 0

        with transaction.atomic():
            for event in events:
                self.stdout.write(f"\nProcessing Event: {event.event_code} ({event.event_name})")

                # Fetch or create a default workflow if event has no workflows
                workflows = NotificationWorkflow.objects.filter(event=event)
                if not workflows.exists():
                    default_wf = NotificationWorkflow.objects.create(
                        event=event,
                        workflow_name=f"{event.event_name} Default Workflow",
                        workflow_type="NOTIFICATION",
                        is_active=True,
                        priority=1
                    )
                    workflows = [default_wf]
                    self.stdout.write(self.style.SUCCESS(f"  Created default workflow '{default_wf.workflow_name}' (ID: {default_wf.id})"))

                for wf in workflows:
                    template_html = build_html_template(event.event_name, event.event_code)
                    subject_str = f"Notification: {event.event_name} - {{{{ e_code|default:q_code|default:so_code|default:s_code|default:sh_code|default:code|default:id }}}}"

                    tpl, created = NotificationTemplate.objects.get_or_create(
                        workflow=wf,
                        defaults={
                            "subject": subject_str,
                            "template_file": template_html,
                            "html_enabled": True
                        }
                    )

                    if created:
                        total_created += 1
                        self.stdout.write(self.style.SUCCESS(f"  [CREATED] NotificationTemplate ID {tpl.id} for Workflow '{wf.workflow_name}' (ID: {wf.id})"))
                    else:
                        # Update template content if empty, standard path, or if --force flag is passed
                        needs_update = False
                        if force or not tpl.template_file or tpl.template_file.endswith('.html') or len(tpl.template_file.strip()) < 50:
                            tpl.template_file = template_html
                            needs_update = True
                        
                        if not tpl.subject:
                            tpl.subject = subject_str
                            needs_update = True

                        if needs_update:
                            tpl.html_enabled = True
                            tpl.save()
                            total_updated += 1
                            self.stdout.write(self.style.SUCCESS(f"  [UPDATED] NotificationTemplate ID {tpl.id} for Workflow '{wf.workflow_name}' (ID: {wf.id})"))
                        else:
                            self.stdout.write(f"  [EXISTS] NotificationTemplate ID {tpl.id} for Workflow '{wf.workflow_name}' (ID: {wf.id})")

        self.stdout.write(self.style.SUCCESS(
            f"\n============================================================\n"
            f"Successfully finished seeding NotificationTemplate records in DB!\n"
            f"Created: {total_created} | Updated: {total_updated}\n"
            f"============================================================"
        ))
