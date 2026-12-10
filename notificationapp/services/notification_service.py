import logging
import threading
import uuid
from typing import Optional
from django.conf import settings
from django.db import close_old_connections
from django.template import Template, Context
from django.template.loader import render_to_string
from django.utils import timezone
from asgiref.sync import async_to_sync
from channels.layers import get_channel_layer

class TolerantContext(Context):
    """
    A Django template Context that returns empty string for missing variables
    and reports True for __contains__, preventing VariableDoesNotExist errors
    when templates use chained filters like {{ e_code|default:q_code|default:so_code }}
    where filter arguments are unquoted variable names not present in the payload.
    """
    def __getitem__(self, key):
        for d in reversed(self.dicts):
            if key in d:
                return d[key]
        return ''

    def __contains__(self, key):
        return True

import re
from authapp.models import User
from ..models.notification import Notification
from ..models.email_log import EmailLog
from ..models.approval import ApprovalRequest
from ..repositories.notification_repo import NotificationRepository
from ..repositories.email_log_repo import EmailLogRepository
from ..kafka.producer import KafkaNotificationProducer

logger = logging.getLogger(__name__)

def generate_clean_notification_message(data: dict, subject: str, body_content: str = "", event_name: str = "") -> str:
    """
    Generates a clean, concise, human-readable notification message for in-app bell notifications
    and real-time WebSockets, avoiding raw HTML, CSS styles, or unrendered template code.
    """
    code = (
        data.get('e_code') or 
        data.get('q_code') or 
        data.get('so_code') or 
        data.get('s_code') or 
        data.get('sh_code') or 
        data.get('code') or 
        data.get('reference_no') or 
        (f"#{data.get('id')}" if data.get('id') else "")
    )
    customer = (
        data.get('customer_name') or 
        data.get('e_customer_id_name') or 
        data.get('supplier_name') or 
        data.get('party_name') or 
        data.get('com_name') or 
        data.get('lead_name') or 
        ""
    )
    creator = (
        data.get('created_by_name') or 
        data.get('creator_name') or 
        data.get('created_by_username') or 
        ""
    )
    total_val = data.get('total_value') or ""

    if code and customer:
        msg = f"{code} for {customer}"
    elif code:
        msg = f"Record {code} has been created"
    elif customer:
        msg = f"New record for {customer}"
    else:
        # Strip HTML and CSS styles from body_content if present
        clean_text = re.sub(r'(?is)<style.*?>.*?</style>', '', body_content or '')
        clean_text = re.sub(r'(?is)<script.*?>.*?</script>', '', clean_text)
        clean_text = re.sub(r'<[^>]+>', ' ', clean_text)
        clean_text = re.sub(r'body\s*\{[^}]*\}', '', clean_text)
        clean_text = re.sub(r'\s+', ' ', clean_text).strip()
        clean_text = re.sub(r'^Workflow Notification:\s*', '', clean_text, flags=re.I)
        clean_text = re.sub(r'payload:\s*\{.*$', '', clean_text, flags=re.I)
        if clean_text and not clean_text.startswith('{') and len(clean_text) > 3:
            msg = clean_text[:200].strip()
        else:
            msg = subject or event_name or "New system notification"

    if total_val:
        msg += f" (Value: {total_val})"
    if creator:
        msg += f" by {creator}"

    return msg

def get_standard_fallback_template(event_name: str, event_code: str, is_approval: bool = False, email_approval_enabled: bool = False) -> str:
    """
    Renders a high-fidelity, responsive HTML/CSS email template for system notifications
    and approval notices. Approval emails display who requested it, for what, document
    references, and provide a direct link to review and approve within the Indra ERP portal.
    """
    if is_approval:
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>Approval Required: {event_name}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #1e293b; -webkit-font-smoothing: antialiased;">
  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color: #f1f5f9; padding: 32px 16px;">
    <tr>
      <td align="center">
        <table width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.05), 0 8px 10px -6px rgba(0, 0, 0, 0.04); border: 1px solid #e2e8f0; text-align: left;">
          
          <!-- Header Banner -->
          <tr>
            <td style="background: linear-gradient(135deg, #0f172a 0%, #1e293b 100%); padding: 28px 32px; color: #ffffff;">
              <div style="display: inline-block; background-color: rgba(59, 130, 246, 0.2); border: 1px solid rgba(147, 197, 253, 0.3); color: #93c5fd; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.8px; padding: 4px 10px; border-radius: 20px; margin-bottom: 12px;">
                Approval Required &bull; Step {{{{ approval_step|default:"1" }}}}
              </div>
              <h1 style="margin: 0 0 6px 0; font-size: 22px; font-weight: 700; letter-spacing: -0.3px; color: #ffffff;">{event_name}</h1>
              <p style="margin: 0; font-size: 13px; color: #94a3b8;">Indra ERP &bull; Workflow Approval Management</p>
            </td>
          </tr>

          <!-- Notification Callout -->
          <tr>
            <td style="padding: 26px 32px 14px 32px;">
              <div style="background-color: #eff6ff; border-left: 4px solid #3b82f6; border-radius: 6px; padding: 14px 18px;">
                <p style="margin: 0; font-size: 14px; font-weight: 700; color: #1e3a8a;">
                  Action Required: Document Awaiting Your Approval
                </p>
                <p style="margin: 4px 0 0 0; font-size: 12px; color: #2563eb; line-height: 1.5;">
                  A new request has been assigned to you. Please review the details below and log in to the Indra ERP portal to record your decision.
                </p>
              </div>
            </td>
          </tr>

          <!-- Details Table -->
          <tr>
            <td style="padding: 10px 32px 24px 32px;">
              <div style="font-size: 11px; font-weight: 700; text-transform: uppercase; color: #64748b; letter-spacing: 0.6px; margin-bottom: 10px;">
                Approval Details
              </div>
              <table width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse: separate; border-spacing: 0; border: 1px solid #e2e8f0; border-radius: 10px; overflow: hidden; font-size: 13px;">
                <tr style="background-color: #f8fafc;">
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; width: 38%; border-bottom: 1px solid #e2e8f0;">Document Reference</td>
                  <td style="padding: 12px 16px; font-weight: 700; color: #0f172a; border-bottom: 1px solid #e2e8f0;">
                    <span style="display: inline-block; background-color: #e0e7ff; color: #3730a3; padding: 3px 8px; border-radius: 4px; font-family: monospace; font-size: 12px;">
                      {{{{ document_reference|default:schedule_code|default:cr_code|default:rfq_code|default:e_code|default:q_code|default:so_code|default:s_code|default:sh_code|default:code|default:id }}}}
                    </span>
                  </td>
                </tr>
                <tr>
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Requested By (Who)</td>
                  <td style="padding: 12px 16px; font-weight: 600; color: #0f172a; border-bottom: 1px solid #e2e8f0;">
                    {{{{ created_by_name|default:creator_name|default:created_by_username|default:creator_email|default:"System User" }}}}
                  </td>
                </tr>
                <tr style="background-color: #f8fafc;">
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">For What (Party / Entity)</td>
                  <td style="padding: 12px 16px; font-weight: 600; color: #0f172a; border-bottom: 1px solid #e2e8f0;">
                    {{{{ e_customer_id_name|default:customer_name|default:supplier_name|default:party_name|default:com_name|default:event_name }}}}
                  </td>
                </tr>
                <tr>
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Workflow Stage</td>
                  <td style="padding: 12px 16px; color: #0f172a; border-bottom: 1px solid #e2e8f0;">
                    <span style="display: inline-block; background-color: #fef3c7; color: #92400e; padding: 2px 8px; border-radius: 4px; font-weight: 700; font-size: 11px;">
                      Step {{{{ approval_step|default:"1" }}}} Approval
                    </span>
                  </td>
                </tr>
                {{% if total_value %}}
                <tr style="background-color: #f8fafc;">
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Total Value / Amount</td>
                  <td style="padding: 12px 16px; font-weight: 700; color: #059669; border-bottom: 1px solid #e2e8f0;">
                    {{{{ total_value }}}}
                  </td>
                </tr>
                {{% endif %}}
                <tr>
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b;">Assigned Approver</td>
                  <td style="padding: 12px 16px; color: #334155;">
                    You (Designated Reviewer)
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Portal Action Callout -->
          <tr>
            <td style="padding: 0 32px 30px 32px; text-align: center;">
              <div style="background-color: #f8fafc; border: 1px dashed #cbd5e1; border-radius: 12px; padding: 22px; text-align: center;">
                <p style="margin: 0 0 14px 0; font-size: 13px; color: #475569; font-weight: 600;">
                  Approvals are submitted directly inside Indra ERP.
                </p>
                <a href="{{{{ base_url|default:'http://localhost:8000' }}}}" style="display: inline-block; background: linear-gradient(135deg, #2563eb 0%, #1d4ed8 100%); color: #ffffff; text-decoration: none; padding: 13px 32px; border-radius: 8px; font-size: 14px; font-weight: 700; box-shadow: 0 4px 10px rgba(37, 99, 235, 0.25); letter-spacing: 0.2px;">
                  Log In to Indra ERP to Review &amp; Approve &rarr;
                </a>
                <p style="margin: 14px 0 0 0; font-size: 11px; color: #94a3b8;">
                  Please log in using your authorized company credentials to approve or reject this request.
                </p>
              </div>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 18px 32px; text-align: center;">
              <p style="margin: 0; font-size: 12px; color: #94a3b8;">
                This automated approval notification was generated by the <strong>Indra ERP Notification Engine</strong>.
              </p>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""
    else:
        return f"""<!DOCTYPE html>
<html>
<head>
    <meta charset="utf-8">
    <meta name="viewport" content="width=device-width, initial-scale=1.0">
    <title>{event_name}</title>
</head>
<body style="margin: 0; padding: 0; background-color: #f1f5f9; font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, Helvetica, Arial, sans-serif; color: #1e293b; -webkit-font-smoothing: antialiased;">
  <table width="100%" cellpadding="0" cellspacing="0" border="0" style="background-color: #f1f5f9; padding: 32px 16px;">
    <tr>
      <td align="center">
        <table width="100%" cellpadding="0" cellspacing="0" border="0" style="max-width: 600px; background: #ffffff; border-radius: 16px; overflow: hidden; box-shadow: 0 10px 25px -5px rgba(0, 0, 0, 0.05), 0 8px 10px -6px rgba(0, 0, 0, 0.04); border: 1px solid #e2e8f0; text-align: left;">
          
          <!-- Header Banner -->
          <tr>
            <td style="background: linear-gradient(135deg, #1e293b 0%, #0f172a 100%); padding: 28px 32px; color: #ffffff;">
              <div style="display: inline-block; background-color: rgba(99, 102, 241, 0.25); border: 1px solid rgba(165, 180, 252, 0.3); color: #c7d2fe; font-size: 11px; font-weight: 700; text-transform: uppercase; letter-spacing: 0.8px; padding: 4px 10px; border-radius: 20px; margin-bottom: 12px;">
                System Event Alert
              </div>
              <h1 style="margin: 0 0 6px 0; font-size: 22px; font-weight: 700; letter-spacing: -0.3px; color: #ffffff;">{event_name}</h1>
              <p style="margin: 0; font-size: 13px; color: #94a3b8;">Indra ERP &bull; Real-Time Notification Gateway</p>
            </td>
          </tr>

          <!-- Summary Intro -->
          <tr>
            <td style="padding: 26px 32px 14px 32px;">
              <p style="margin: 0; font-size: 14px; line-height: 1.6; color: #334155;">
                Hello, an event <strong>{event_name}</strong> has been logged in Indra ERP. Details are summarized below:
              </p>
            </td>
          </tr>

          <!-- Details Table -->
          <tr>
            <td style="padding: 10px 32px 24px 32px;">
              <table width="100%" cellpadding="0" cellspacing="0" border="0" style="border-collapse: separate; border-spacing: 0; border: 1px solid #e2e8f0; border-radius: 10px; overflow: hidden; font-size: 13px;">
                <tr style="background-color: #f8fafc;">
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; width: 38%; border-bottom: 1px solid #e2e8f0;">Document / Record ID</td>
                  <td style="padding: 12px 16px; font-weight: 700; color: #0f172a; border-bottom: 1px solid #e2e8f0;">
                    <span style="display: inline-block; background-color: #e0e7ff; color: #3730a3; padding: 3px 8px; border-radius: 4px; font-family: monospace; font-size: 12px;">
                      {{{{ document_reference|default:schedule_code|default:cr_code|default:rfq_code|default:e_code|default:q_code|default:so_code|default:s_code|default:sh_code|default:code|default:id }}}}
                    </span>
                  </td>
                </tr>
                <tr>
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Customer / Party</td>
                  <td style="padding: 12px 16px; font-weight: 600; color: #0f172a; border-bottom: 1px solid #e2e8f0;">
                    {{{{ e_customer_id_name|default:customer_name|default:supplier_name|default:party_name|default:com_name|default:"N/A" }}}}
                  </td>
                </tr>
                <tr style="background-color: #f8fafc;">
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Created By</td>
                  <td style="padding: 12px 16px; font-weight: 600; color: #0f172a; border-bottom: 1px solid #e2e8f0;">
                    {{{{ created_by_name|default:creator_email|default:"N/A" }}}}
                  </td>
                </tr>
                <tr>
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Sales Representative</td>
                  <td style="padding: 12px 16px; color: #0f172a; border-bottom: 1px solid #e2e8f0;">
                    {{{{ sales_person_name|default:e_sales_person_name|default:"N/A" }}}}
                  </td>
                </tr>
                {{% if total_value %}}
                <tr style="background-color: #f8fafc;">
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b; border-bottom: 1px solid #e2e8f0;">Total Value</td>
                  <td style="padding: 12px 16px; font-weight: 700; color: #059669; border-bottom: 1px solid #e2e8f0;">
                    {{{{ total_value }}}}
                  </td>
                </tr>
                {{% endif %}}
                <tr>
                  <td style="padding: 12px 16px; font-weight: 600; color: #64748b;">Event Code</td>
                  <td style="padding: 12px 16px; color: #64748b;">
                    <code>{event_code}</code>
                  </td>
                </tr>
              </table>
            </td>
          </tr>

          <!-- Portal Link Button -->
          <tr>
            <td style="padding: 0 32px 30px 32px; text-align: center;">
              <a href="{{{{ base_url|default:'http://localhost:8000' }}}}" style="display: inline-block; background: #0f172a; color: #ffffff; text-decoration: none; padding: 12px 28px; border-radius: 8px; font-size: 13px; font-weight: 600;">
                View Details in Indra ERP &rarr;
              </a>
            </td>
          </tr>

          <!-- Footer -->
          <tr>
            <td style="background-color: #f8fafc; border-top: 1px solid #e2e8f0; padding: 18px 32px; text-align: center;">
              <p style="margin: 0; font-size: 12px; color: #94a3b8;">
                This automated notification was generated by the <strong>Indra ERP Notification Engine</strong>.
              </p>
            </td>
          </tr>

        </table>
      </td>
    </tr>
  </table>
</body>
</html>"""

class INotificationService:
    """
    Interface for Notification Service.
    """
    def publish_notification_event(self, event_code: str, data: dict) -> bool:
        pass

    def process_notification_event(self, event_code: str, data: dict) -> bool:
        pass

class NotificationService(INotificationService):
    """
    Service layer containing all notification processing business logic.
    Decoupled from direct web API calls via Kafka event broker.
    """
    def __init__(
        self,
        notification_repo=None,
        email_log_repo=None,
        kafka_producer=None,
        init_kafka: bool = True,
    ):
        self.notification_repo = notification_repo or NotificationRepository()
        self.email_log_repo = email_log_repo or EmailLogRepository()
        self.kafka_enabled = bool(init_kafka and getattr(settings, 'KAFKA_ENABLED', True))
        if self.kafka_enabled:
            self.kafka_producer = kafka_producer or KafkaNotificationProducer()
        else:
            self.kafka_producer = None

    def publish_notification_event(self, event_code: str, data: dict) -> bool:
        """
        Publishes a generic notification event to Kafka (or executes synchronously if disabled).
        """
        if not self.kafka_enabled:
            logger.info(f"Kafka is disabled. Executing event {event_code} synchronously.")
            return self.process_notification_event(event_code, data)

        try:
            event_id = str(uuid.uuid4())
            topic = getattr(settings, 'KAFKA_NOTIFICATION_TOPIC', 'notifications')
            
            logger.info(f"Publishing generic event {event_code} with ID {event_id}")
            return self.kafka_producer.publish_event(
                topic=topic,
                event_id=event_id,
                event_type=event_code,
                data=data
            )
        except Exception as e:
            logger.error(f"Failed to publish generic event {event_code} to Kafka: {str(e)}", exc_info=True)
            return False

    def process_notification_event(self, event_code: str, data: dict) -> bool:
        """
        Publishes a generic event and triggers evaluations.
        """
        logger.info(f"Received generic notification event {event_code} to process.")
        if 'event_type' not in data:
            data['event_type'] = event_code
        return self.process_notification_workflows(event_code, data)

    def process_notification_workflows(self, event_code: str, data: dict) -> bool:
        """
        Evaluates and executes active NotificationWorkflows for a given event_code.
        Returns True if at least one workflow matched.
        """
        from ..models.workflow import NotificationWorkflow
        
        # Normalize event_code aliases if needed
        if event_code:
            code_upper = event_code.upper()
            if code_upper == 'TRADING_ENQUIRY_CREATION':
                event_code = 'TRADING_ENQUIRY_CREATED'
            elif code_upper == 'STORE_YEAR_END_PROCESSING_YEP_CREATED':
                event_code = 'STORE_RECONCILIATION_CREATED'
            elif code_upper == 'STORE_YEAR_END_PROCESSING_YEP_UPDATED':
                event_code = 'STORE_RECONCILIATION_UPDATED'
        
        # Look for workflows matching this event_code (case-insensitive)
        workflows = NotificationWorkflow.objects.filter(
            event__event_code__iexact=event_code,
            event__is_active=True,
            is_active=True
        ).order_by('priority')
        
        if not workflows.exists():
            return False
            
        logger.info(f"Found {workflows.count()} active workflows for event {event_code}. Evaluating...")
        
        matched_any = False
        for workflow in workflows:
            if self._evaluate_workflow_conditions(workflow, data):
                logger.info(f"Workflow '{workflow.workflow_name}' matched! Executing actions...")
                matched_any = True
                
                # Execute notification dispatch based on workflow type
                if workflow.workflow_type == 'APPROVAL':
                    self._execute_approval_actions(workflow, data)
                else:
                    self._execute_workflow_actions(workflow, data)
                
                if workflow.stop_after_match:
                    logger.info(f"Workflow '{workflow.workflow_name}' has stop_after_match=True. Aborting further evaluation.")
                    break
        
        return matched_any

    def _evaluate_workflow_conditions(self, workflow, data: dict) -> bool:
        return self.evaluate_workflow_conditions(workflow, data)

    @staticmethod
    def evaluate_workflow_conditions(workflow, data: dict) -> bool:
        conditions = list(workflow.conditions.all().order_by('display_order'))
        if not conditions:
            # A workflow with no conditions is a default match
            return True
            
        # Helper to evaluate a single condition
        def eval_cond(cond) -> bool:
            actual_val = data.get(cond.field_name)
            expected_val_str = cond.value
            op = cond.operator.strip()
            
            # Type coercion helper
            try:
                actual_num = float(actual_val)
                expected_num = float(expected_val_str)
                is_numeric = True
            except (ValueError, TypeError):
                is_numeric = False
                
            if is_numeric:
                if op in ('=', '=='): return actual_num == expected_num
                elif op == '!=': return actual_num != expected_num
                elif op == '>': return actual_num > expected_num
                elif op == '<': return actual_num < expected_num
                elif op == '>=': return actual_num >= expected_num
                elif op == '<=': return actual_num <= expected_num
            else:
                act = str(actual_val).strip() if actual_val is not None else ""
                exp = str(expected_val_str).strip()
                if op in ('=', '=='): return act.lower() == exp.lower()
                elif op == '!=': return act.lower() != exp.lower()
                elif op == 'contains': return exp.lower() in act.lower()
                elif op == '>': return act > exp
                elif op == '<': return act < exp
                elif op == '>=': return act >= exp
                elif op == '<=': return act <= exp
                
            return False

        # Evaluate the first condition
        is_match = eval_cond(conditions[0])
        
        # Chain subsequent conditions
        for i in range(1, len(conditions)):
            prev_cond = conditions[i - 1]
            curr_cond = conditions[i]
            logical_op = (prev_cond.logical_operator or "AND").upper().strip()
            
            curr_match = eval_cond(curr_cond)
            
            if logical_op == "AND":
                is_match = is_match and curr_match
            elif logical_op == "OR":
                is_match = is_match or curr_match
                
        return is_match

    def _execute_workflow_actions(self, workflow, data: dict):
        from ..models.workflow import NotificationLog
        from django.core.mail import send_mail
        from django.apps import apps
        import threading
        from django.db import close_old_connections
        
        # 1. Retrieve template
        template = getattr(workflow, 'template', None)
        if not template:
            try:
                template = workflow.template
            except Exception:
                template = None
            
        # 2. Retrieve recipients
        recipients = list(workflow.recipients.filter(is_active=True).select_related('user'))
        if not recipients:
            logger.warning(f"No active recipients configured for workflow '{workflow.workflow_name}'.")
            return

        # 3. Render subject and body dynamically using django template engine with TolerantContext!
        ctx = TolerantContext(data)
        subject = f"{workflow.event.event_name or 'System Notification'}"
        if template and template.subject:
            try:
                subject_tpl = Template(template.subject)
                subject = subject_tpl.render(ctx)
            except Exception as e:
                logger.warning(f"Failed to render subject template: {e}")
                subject = template.subject
        
        body_content = ""
        if template and template.template_file:
            is_inline_template = (
                "<" in template.template_file or
                "{{" in template.template_file or
                "{%" in template.template_file or
                "\n" in template.template_file
            )

            if is_inline_template:
                try:
                    body_tpl = Template(template.template_file)
                    body_content = body_tpl.render(ctx)
                except Exception as inner_e:
                    logger.error(f"Failed to render inline template for workflow '{workflow.workflow_name}': {inner_e}")
                    body_content = ""
            else:
                try:
                    body_content = render_to_string(template.template_file, data)
                except Exception:
                    try:
                        body_tpl = Template(template.template_file)
                        body_content = body_tpl.render(ctx)
                    except Exception as inner_e:
                        logger.error(f"Failed to render template file for workflow '{workflow.workflow_name}': {inner_e}")
                        body_content = ""

        # Guaranteed rich HTML fallback if custom template was missing or failed
        if not body_content:
            try:
                event_name = workflow.event.event_name if (workflow.event and workflow.event.event_name) else workflow.workflow_name
                event_code = workflow.event.event_code if (workflow.event and workflow.event.event_code) else "NOTIFICATION"
                fallback_html = get_standard_fallback_template(event_name, event_code, is_approval=False)
                body_content = Template(fallback_html).render(ctx)
            except Exception as fb_err:
                logger.error(f"Failed to render standard fallback template: {fb_err}")
                body_content = f"Workflow Notification: {subject}"

        # 4. Generate clean human-readable in-app / WebSocket notification message
        clean_message = generate_clean_notification_message(
            data=data,
            subject=subject,
            body_content=body_content,
            event_name=workflow.event.event_name
        )

        # 5. INSTANT IN-APP & WEBSOCKET DISPATCH (ZERO DELAY)
        tenant_id = data.get('tenant_id')
        channel_layer = None
        try:
            channel_layer = get_channel_layer()
        except Exception as e:
            logger.warning(f"Failed to get channel layer: {str(e)}")

        now_iso = timezone.now().isoformat()
        for r in recipients:
            if r.user:
                user_id = r.user.id
                db_notif = None
                try:
                    # Create DB Notification record with clean, professional message
                    db_notif = Notification.objects.create(
                        tenant_id=tenant_id,
                        user=r.user,
                        title=subject,
                        message=clean_message,
                        notification_type=workflow.event.event_code
                    )
                    logger.info(f"Database Notification record created for user {r.user.username} (ID: {user_id})")
                except Exception as db_e:
                    logger.error(f"Failed to create DB notification for user {r.user.username}: {str(db_e)}")
                    continue

                # Broadcast real-time WebSocket notification immediately to the recipient
                if channel_layer and db_notif:
                    try:
                        clean_user_id = str(user_id).strip()
                        group_name = f"user_{clean_user_id}"
                        safe_data = {}
                        if isinstance(data, dict):
                            for k, v in data.items():
                                if isinstance(v, (str, int, float, bool)) or v is None:
                                    safe_data[k] = v
                                else:
                                    safe_data[k] = str(v)

                        async_to_sync(channel_layer.group_send)(
                            group_name,
                            {
                                "type": "send_notification",
                                "notification_id": db_notif.id,
                                "id": db_notif.id,
                                "title": subject,
                                "message": clean_message,
                                "notification_type": workflow.event.event_code,
                                "created_at": now_iso,
                                "data": safe_data,
                            }
                        )
                        logger.info(f"WebSocket broadcast successfully sent to group {group_name}")
                    except Exception as ws_e:
                        logger.error(f"Failed to broadcast WebSocket for user {r.user.username}: {str(ws_e)}", exc_info=True)

        # 6. ASYNCHRONOUS EMAIL DISPATCH (NON-BLOCKING BACKGROUND THREAD)
        from adminapp.models import TblSystemsetup
        setup = TblSystemsetup.objects.first()
        if setup and setup.email_notification_enabled is False:
            logger.info(f"System email notifications are disabled globally in System Setup. Skipping email dispatch for workflow '{workflow.workflow_name}'.")
            return

        to_emails = [r.user.email for r in recipients if r.recipient_type == 'TO' and r.user and r.user.email]
        cc_emails = [r.user.email for r in recipients if r.recipient_type == 'CC' and r.user and r.user.email]
        bcc_emails = [r.user.email for r in recipients if r.recipient_type == 'BCC' and r.user and r.user.email]

        if to_emails and body_content:
            def _send_emails_bg():
                close_old_connections()
                try:
                    email_sent = False
                    error_msg = ""
                    try:
                        plain_summary = f"{workflow.event.event_name or 'System Notification'}: {clean_message}"
                        from services.system_email_service import send_system_email
                        logger.info("Dispatching workflow notification email via System Setup SMTP configuration")
                        is_html = bool((template and template.html_enabled) or ("<html" in body_content.lower()) or ("<table" in body_content.lower()))
                        success, err = send_system_email(
                            to_emails=to_emails,
                            subject=subject,
                            body=plain_summary,
                            html_body=body_content if is_html else None,
                            cc_emails=cc_emails,
                            bcc_emails=bcc_emails,
                            setup=setup
                        )
                        email_sent = success
                        if not success:
                            error_msg = err
                    except Exception as e:
                        error_msg = str(e)
                        logger.error(f"Error sending workflow email via System Setup: {error_msg}")
                    except Exception as e:
                        error_msg = str(e)
                        logger.error(f"Error sending workflow email: {error_msg}")

                    for email in (to_emails + cc_emails + bcc_emails):
                        try:
                            NotificationLog.objects.create(
                                workflow=workflow,
                                recipient=email,
                                subject=subject,
                                status="SENT" if email_sent else "FAILED",
                                error_message=error_msg
                            )
                        except Exception:
                            pass
                        try:
                            EmailLog.objects.create(
                                tenant_id=tenant_id,
                                recipient=email,
                                subject=subject,
                                body=body_content,
                                html_body=body_content if (template and template.html_enabled) else None,
                                status="SENT" if email_sent else "FAILED",
                                error_message=error_msg
                            )
                        except Exception as el_e:
                            logger.error(f"Failed to create EmailLog record: {str(el_e)}")
                finally:
                    close_old_connections()

            import sys
            from django.conf import settings
            if getattr(settings, 'IS_TESTING', False) or 'test' in sys.argv:
                _send_emails_bg()
            else:
                threading.Thread(target=_send_emails_bg, daemon=True).start()


    def _execute_approval_actions(self, workflow, data: dict):
        from ..models.approval import ApprovalRequest
        from django.contrib.contenttypes.models import ContentType
        from django.apps import apps

        try:
            # 1. Dynamically retrieve target model instance
            ModelClass = apps.get_model(workflow.event.app_name, workflow.event.model_name)
            target_record = ModelClass.objects.filter(pk=data['id']).first()
            if target_record is None:
                logger.warning(f"Approval System: Target model {workflow.event.app_name}.{workflow.event.model_name} PK {data['id']} not found; skipping.")
                return
        except Exception as e:
            logger.error(f"Approval System: Failed to retrieve target model {workflow.event.app_name}.{workflow.event.model_name} PK {data['id']}: {str(e)}")
            return

        # 2. Invalidate/Cancel any existing pending approvals for this target record
        content_type = ContentType.objects.get_for_model(ModelClass)
        ApprovalRequest.objects.filter(
            content_type=content_type,
            object_id=data['id'],
            status='PENDING'
        ).update(status='CANCELLED')

        # Do not re-trigger an approval flow when the document was explicitly cancelled,
        # unless this is a Delete Approval workflow or an explicit Reapproval submission.
        event_code_upper = str(getattr(workflow.event, 'event_code', '') or '').upper().strip()
        is_delete_event = event_code_upper.endswith('_DELETED')
        is_force_reapproval = bool(data.get('_force_reapproval'))
        if not is_delete_event and not is_force_reapproval:
            incoming_status = str(data.get('approvalstatus', '') or '').upper().strip()
            current_status = str(getattr(target_record, 'approvalstatus', '') or '').upper().strip()
            if incoming_status == 'CANCELLED' or current_status == 'CANCELLED':
                logger.info(f"Approval System: Skipping approval workflow for cancelled PK {data['id']}")
                return

        # 3. Create new ApprovalRequest
        approval_request = ApprovalRequest.objects.create(
            workflow=workflow,
            content_type=content_type,
            object_id=data['id'],
            status='PENDING',
            current_step=1
        )

        # 4. Update approval fields on target record if they exist
        if hasattr(target_record, 'approvalflow') and hasattr(target_record, 'approvalstatus'):
            target_record.approvalflow = True
            target_record.approvalstatus = 'PENDING'
            target_record.save(update_fields=['approvalflow', 'approvalstatus'])
            from .approval_status_service import sync_related_schedule_approval
            sync_related_schedule_approval(target_record, approval_status='PENDING', approval_flow=True)
            logger.info(f"Approval System: Activated approvalflow and set status to PENDING for PK {data['id']}")

        # 5. Notify the level 1 approvers
        self._send_approval_notifications(approval_request, data)

    def _send_approval_notifications(self, approval_request, data: dict):
        from django.core.mail import send_mail
        from django.apps import apps
        from ..models.workflow import NotificationLog
        from ..models.notification import Notification
        from ..models.email_log import EmailLog
        from django.template import Template, Context
        
        workflow = approval_request.workflow
        step_number = approval_request.current_step
        
        # 1. Retrieve template (with fallback tolerance)
        try:
            template = workflow.template
        except Exception:
            template = None

        # 2. Retrieve recipients for current step
        recipients = workflow.recipients.filter(is_active=True, step_number=step_number)
        if not recipients.exists():
            logger.warning(f"No active approvers configured for workflow '{workflow.workflow_name}' at Step {step_number}.")
            return

        to_emails = [r.user.email for r in recipients if r.recipient_type == 'TO' and r.user and r.user.email]
        cc_emails = [r.user.email for r in recipients if r.recipient_type == 'CC' and r.user and r.user.email]
        bcc_emails = [r.user.email for r in recipients if r.recipient_type == 'BCC' and r.user and r.user.email]

        # 3. Build template context
        from adminapp.models import TblSystemsetup
        setup = TblSystemsetup.objects.first()
        base_url = (setup.system_base_url if (setup and setup.system_base_url) else "http://localhost:8000").rstrip('/')
        email_approval_enabled = setup.email_approval_enabled if (setup and setup.email_approval_enabled is not None) else True

        context_dict = dict(data)
        context_dict['base_url'] = base_url
        context_dict['email_approval_enabled'] = email_approval_enabled
        context_dict['approval_token'] = str(approval_request.secure_token)
        context_dict['approval_step'] = step_number
        context_dict['review_url'] = f"{base_url}/api/approval-request/secure-action/?token={approval_request.secure_token}"

        # Intelligent context extraction from target record (Who, For What, Document Reference, Amount)
        target_obj = None
        try:
            target_obj = approval_request.content_object
        except Exception:
            pass

        if target_obj:
            # 1. Requested By (Who)
            if not context_dict.get('created_by_name'):
                creator = getattr(target_obj, 'created_by', None)
                if creator:
                    if hasattr(creator, 'get_full_name') and creator.get_full_name():
                        context_dict['created_by_name'] = creator.get_full_name()
                    elif hasattr(creator, 'username') and creator.username:
                        context_dict['created_by_name'] = creator.username
                    elif hasattr(creator, 'email') and creator.email:
                        context_dict['created_by_name'] = creator.email
                elif hasattr(target_obj, 'creator_name'):
                    context_dict['created_by_name'] = target_obj.creator_name

            # 2. For What (Party / Customer / Supplier)
            if not context_dict.get('customer_name') and not context_dict.get('e_customer_id_name'):
                customer_obj = (
                    getattr(target_obj, 'e_customer_id', None) or
                    getattr(target_obj, 'customer', None) or
                    getattr(target_obj, 'supplier', None) or
                    getattr(target_obj, 'party', None)
                )
                if customer_obj:
                    party_name = (
                        getattr(customer_obj, 'customer_name', None) or
                        getattr(customer_obj, 'supplier_name', None) or
                        getattr(customer_obj, 'name', None) or
                        str(customer_obj)
                    )
                    context_dict['customer_name'] = party_name
                    context_dict['party_name'] = party_name

            # 3. Document Reference
            doc_ref = (
                getattr(target_obj, 'document_reference', None) or
                getattr(target_obj, 'schedule_code', None) or
                getattr(target_obj, 'cr_code', None) or
                getattr(target_obj, 'rfq_code', None) or
                getattr(target_obj, 'e_code', None) or
                getattr(target_obj, 'q_code', None) or
                getattr(target_obj, 'so_code', None) or
                getattr(target_obj, 'po_code', None) or
                getattr(target_obj, 's_code', None) or
                getattr(target_obj, 'sh_code', None) or
                getattr(target_obj, 'code', None) or
                context_dict.get('document_reference') or
                context_dict.get('schedule_code') or
                context_dict.get('cr_code') or
                context_dict.get('code')
            )
            if doc_ref:
                context_dict['document_reference'] = str(doc_ref)
                context_dict['code'] = str(doc_ref)

            # 4. Total Amount / Value
            if not context_dict.get('total_value'):
                total_val = (
                    getattr(target_obj, 'net_amount', None) or
                    getattr(target_obj, 'total_amount', None) or
                    getattr(target_obj, 'grand_total', None) or
                    getattr(target_obj, 'amount', None)
                )
                if total_val is not None:
                    context_dict['total_value'] = str(total_val)
        
        ctx = TolerantContext(context_dict)
        if template and template.subject:
            try:
                subject_tpl = Template(template.subject)
                subject = subject_tpl.render(ctx)
            except Exception as e:
                subject = template.subject
        else:
            event_name = workflow.event.event_name if (workflow.event and workflow.event.event_name) else workflow.workflow_name
            subject = f"Approval Required: {event_name} (Step {step_number})"
        
        body_content = ""
        if template and template.template_file:
            is_inline_template = (
                "<" in template.template_file or
                "{{" in template.template_file or
                "{%" in template.template_file or
                "\n" in template.template_file
            )

            if is_inline_template:
                try:
                    body_tpl = Template(template.template_file)
                    body_content = body_tpl.render(ctx)
                except Exception as inner_e:
                    logger.error(f"Failed to render inline approval template for workflow '{workflow.workflow_name}': {inner_e}")
                    body_content = ""
            else:
                try:
                    body_content = render_to_string(template.template_file, context_dict)
                except Exception:
                    try:
                        body_tpl = Template(template.template_file)
                        body_content = body_tpl.render(ctx)
                    except Exception as inner_e:
                        logger.error(f"Failed to render approval template file for workflow '{workflow.workflow_name}': {inner_e}")
                        body_content = ""

        # Guaranteed rich HTML approval fallback (Informational notice - user approves inside ERP)
        if not body_content:
            try:
                event_name = workflow.event.event_name if (workflow.event and workflow.event.event_name) else workflow.workflow_name
                event_code = workflow.event.event_code if (workflow.event and workflow.event.event_code) else "APPROVAL"
                fallback_html = get_standard_fallback_template(event_name, event_code, is_approval=True, email_approval_enabled=email_approval_enabled)
                body_content = Template(fallback_html).render(ctx)
            except Exception as fb_err:
                logger.error(f"Failed to render standard approval fallback template: {fb_err}")
                body_content = f"Approval Required: {subject}\n\nPlease log in to Indra ERP ({base_url}) to review the document and record your approval decision."

        # 4. Generate clean human-readable in-app / WebSocket notification message
        clean_message = generate_clean_notification_message(
            data=data,
            subject=subject,
            body_content=body_content,
            event_name=f"Approval Request (Step {step_number})"
        )

        # 5. INSTANT IN-APP & WEBSOCKET DISPATCH (ZERO DELAY)
        tenant_id = data.get('tenant_id')
        channel_layer = None
        try:
            channel_layer = get_channel_layer()
        except Exception as e:
            logger.warning(f"Failed to get channel layer: {str(e)}")

        now_iso = timezone.now().isoformat()
        for r in recipients:
            if r.user:
                user_id = r.user.id
                db_notif = None
                try:
                    db_notif = Notification.objects.create(
                        tenant_id=tenant_id,
                        user=r.user,
                        title=subject,
                        message=clean_message,
                        notification_type="APPROVAL_PENDING"
                    )
                    logger.info(f"Database Notification record created for approver {r.user.username} (ID: {user_id})")
                except Exception as db_e:
                    logger.error(f"Failed to create DB notification for approver {r.user.username}: {str(db_e)}")
                    continue

                if channel_layer and db_notif:
                    try:
                        group_name = f"user_{user_id}"
                        async_to_sync(channel_layer.group_send)(
                            group_name,
                            {
                                "type": "send_notification",
                                "notification_id": db_notif.id,
                                "id": db_notif.id,
                                "title": subject,
                                "message": clean_message,
                                "notification_type": "APPROVAL_PENDING",
                                "created_at": now_iso,
                                "data": data,
                            }
                        )
                        logger.info(f"WebSocket broadcast successfully sent to group {group_name}")
                    except Exception as ws_e:
                        logger.error(f"Failed to broadcast WebSocket for approver {r.user.username}: {str(ws_e)}")

        # 6. ASYNCHRONOUS EMAIL DISPATCH (NON-BLOCKING BACKGROUND THREAD)
        all_recipients = list(set(to_emails + cc_emails + bcc_emails))
        if all_recipients and body_content:
            def _send_approval_emails_bg():
                close_old_connections()
                try:
                    email_sent = False
                    error_msg = ""
                    try:
                        plain_summary = (
                            f"Approval Required: {clean_message} at step {step_number}.\n"
                            f"Approval Ref / Token: {approval_request.secure_token}\n"
                            f"Please log in to Indra ERP ({base_url}) to review the full details and record your approval decision."
                        )
                        from services.system_email_service import send_system_email
                        logger.info("Dispatching approval request email via System Setup SMTP configuration")
                        is_html = bool((template and template.html_enabled) or ("<html" in body_content.lower()) or ("<table" in body_content.lower()))
                        success, err = send_system_email(
                            to_emails=to_emails,
                            subject=subject,
                            body=plain_summary,
                            html_body=body_content if is_html else None,
                            cc_emails=cc_emails,
                            bcc_emails=bcc_emails,
                            setup=setup
                        )
                        email_sent = success
                        if not success:
                            error_msg = err
                    except Exception as e:
                        error_msg = str(e)
                        logger.error(f"Error sending approval email via System Setup: {error_msg}")
                    except Exception as e:
                        error_msg = str(e)
                        logger.error(f"Error sending approval email: {error_msg}")

                    for email in all_recipients:
                        try:
                            NotificationLog.objects.create(
                                workflow=workflow,
                                recipient=email,
                                subject=subject,
                                status="SENT" if email_sent else "FAILED",
                                error_message=error_msg
                            )
                        except Exception:
                            pass
                        try:
                            EmailLog.objects.create(
                                tenant_id=tenant_id,
                                recipient=email,
                                subject=subject,
                                body=body_content,
                                html_body=body_content if template.html_enabled else None,
                                status="SENT" if email_sent else "FAILED",
                                error_message=error_msg
                            )
                        except Exception as el_e:
                            logger.error(f"Failed to create EmailLog record: {str(el_e)}")
                finally:
                    close_old_connections()

            import sys
            from django.conf import settings
            if getattr(settings, 'IS_TESTING', False) or 'test' in sys.argv:
                _send_approval_emails_bg()
            else:
                threading.Thread(target=_send_approval_emails_bg, daemon=True).start()

