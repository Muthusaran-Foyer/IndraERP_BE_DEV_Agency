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
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{formatted_title}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #1e293b; -webkit-font-smoothing: antialiased;">
  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color: #f1f5f9; padding: 32px 16px;">
    <tr>
      <td align="center">
        <table width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 10px 25px -5px rgba(8, 118, 184, 0.12), 0 8px 10px -6px rgba(0, 0, 0, 0.05); border: 1px solid #e2e8f0; text-align: left;">
          <tr>
            <td style="background: linear-gradient(135deg, #0876b8 0%, #1e40af 100%); padding: 28px 32px; color: #ffffff; text-align: center;">
              <div style="display: inline-block; background-color: rgba(255, 255, 255, 0.18); border: 1px solid rgba(255, 255, 255, 0.3); color: #ffffff; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.9px; padding: 4px 12px; border-radius: 20px; margin-bottom: 10px;">
                Eurotextiles Notification
              </div>
              <h1 style="margin: 0 0 6px 0; font-size: 22px; font-weight: 700; letter-spacing: -0.3px; color: #ffffff;">{formatted_title}</h1>
              <p style="margin: 0; font-size: 13px; color: #dbeafe;">Eurotextile Notification System</p>
            </td>
          </tr>
          <tr>
            <td style="padding: 26px 32px 10px 32px;">
              <p style="margin: 0 0 10px 0; font-size: 14px; line-height: 1.6; color: #334155;">Hello,</p>
              <p style="margin: 0; font-size: 14px; line-height: 1.6; color: #334155;">
                A new <strong>{formatted_title}</strong> update has been registered in Eurotextiles. Details are summarized below:
              </p>
            </td>
          </tr>
          <tr>
            <td style="padding: 14px 32px 24px 32px;">
              <table width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse: separate; border-spacing: 0; border: 1px solid #e2e8f0; border-radius: 10px; overflow: hidden; font-size: 13px;">
                <tr style="background-color: #f8fafc;">
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; width: 38%; border-bottom: 1px solid #e2e8f0;">Document Reference</td>
                  <td style="padding: 12px 16px; font-weight: 700; color: #0f172a; border-bottom: 1px solid #e2e8f0;">
                    <span style="display: inline-block; background-color: #e0f2fe; color: #0369a1; padding: 4px 10px; border-radius: 6px; font-family: monospace; font-size: 12px; font-weight: 700;">
                      {{{{ document_reference|default:schedule_code|default:cr_code|default:rfq_code|default:e_code|default:q_code|default:so_code|default:s_code|default:sh_code|default:code|default:id }}}}
                    </span>
                  </td>
                </tr>
                <tr>
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Created By</td>
                  <td style="padding: 12px 16px; font-weight: 600; color: #0f172a; border-bottom: 1px solid #e2e8f0;">{{{{ created_by_name|default:creator_email|default:"System User" }}}}</td>
                </tr>
                {{% if amount_received %}}
                <tr style="background-color: #f8fafc;">
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Amount Received</td>
                  <td style="padding: 12px 16px; font-weight: 700; color: #059669; border-bottom: 1px solid #e2e8f0;">{{{{ amount_received }}}}</td>
                </tr>
                {{% endif %}}
                {{% if commission_amount %}}
                <tr>
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Commission Amount</td>
                  <td style="padding: 12px 16px; font-weight: 700; color: #0f172a; border-bottom: 1px solid #e2e8f0;">{{{{ commission_amount }}}}</td>
                </tr>
                {{% endif %}}
                {{% if total_value and not amount_received %}}
                <tr style="background-color: #f8fafc;">
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Total Value / Qty</td>
                  <td style="padding: 12px 16px; font-weight: 700; color: #059669; border-bottom: 1px solid #e2e8f0;">{{{{ total_value }}}}</td>
                </tr>
                {{% endif %}}
                {{% if customer_name or party_name or e_customer_id_name %}}
                <tr>
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Customer / Party</td>
                  <td style="padding: 12px 16px; font-weight: 600; color: #0f172a; border-bottom: 1px solid #e2e8f0;">{{{{ customer_name|default:party_name|default:e_customer_id_name }}}}</td>
                </tr>
                {{% endif %}}
                {{% if shipment_code %}}
                <tr style="background-color: #f8fafc;">
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Shipment Reference</td>
                  <td style="padding: 12px 16px; border-bottom: 1px solid #e2e8f0;"><span style="display: inline-block; background-color: #f1f5f9; color: #334155; padding: 3px 8px; border-radius: 6px; font-family: monospace; font-size: 12px;">{{{{ shipment_code }}}}</span></td>
                </tr>
                {{% endif %}}
                {{% if sales_person_name %}}
                <tr>
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b;">Sales Person</td>
                  <td style="padding: 12px 16px; color: #0f172a;">{{{{ sales_person_name }}}}</td>
                </tr>
                {{% endif %}}
              </table>
            </td>
          </tr>
          <tr>
            <td style="padding: 0 32px 26px 32px;">
              <p style="margin: 0; font-size: 13px; color: #64748b; line-height: 1.5;">Please log in to the Eurotextiles portal to inspect full record details.</p>
            </td>
          </tr>
          <tr>
            <td style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 18px 32px; text-align: center;">
              <p style="margin: 0; font-size: 12px; color: #94a3b8;">This is an automated notification from <strong>Eurotextile Notification System</strong>. Please do not reply directly to this email.</p>
            </td>
          </tr>
        </table>
      </td>
    </tr>
  </table>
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
