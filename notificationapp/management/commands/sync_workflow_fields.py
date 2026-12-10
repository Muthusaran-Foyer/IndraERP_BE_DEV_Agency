import json
from django.core.management.base import BaseCommand
from django.apps import apps
from django.db import transaction
from notificationapp.models.workflow import NotificationEvent, WorkflowField

class Command(BaseCommand):
    help = (
        "Inspects Django models for NotificationEvents, prints available fields "
        "to the console, and optionally registers standard filterable fields in the WorkflowField table."
    )

    def add_arguments(self, parser):
        parser.add_argument(
            '--sync',
            action='store_true',
            help='Automatically register standard filterable fields in the database for active events.'
        )

    def handle(self, *args, **options):
        sync = options['sync']
        events = NotificationEvent.objects.filter(is_active=True, app_name='agencyapp')

        if not events.exists():
            self.stdout.write(self.style.WARNING("No active NotificationEvents found in the database."))
            return

        for event in events:
            self.stdout.write(self.style.MIGRATE_HEADING(
                f"\nNotificationEvent: {event.event_name} (Code: {event.event_code})"
            ))
            self.stdout.write(f"  App: {event.app_name} | Model: {event.model_name}")

            try:
                # Load django model dynamically
                ModelClass = apps.get_model(event.app_name, event.model_name)
            except Exception as e:
                self.stdout.write(self.style.ERROR(
                    f"  Failed to load model {event.app_name}.{event.model_name}: {str(e)}"
                ))
                continue

            self.stdout.write("  Available Django fields:")
            
            # Read django model fields
            fields_to_sync = []
            for field in ModelClass._meta.get_fields():
                # Ignore reverse relationships
                if field.one_to_many or field.many_to_many or not field.concrete:
                    continue

                field_name = field.name
                field_type = field.__class__.__name__
                display_name = getattr(field, 'verbose_name', field_name).title().replace('_', ' ')

                # Determine standard operators
                if field_type in ('CharField', 'TextField'):
                    operators = ["=", "!=", "contains", "startswith"]
                elif field_type in ('IntegerField', 'DecimalField', 'FloatField', 'PositiveIntegerField'):
                    operators = ["=", "!=", ">", "<", ">=", "<="]
                elif field_type in ('BooleanField',):
                    operators = ["=", "!="]
                elif field_type in ('DateField', 'DateTimeField'):
                    operators = ["=", "!=", ">", "<", ">=", "<="]
                elif field_type in ('ForeignKey', 'OneToOneField'):
                    operators = ["=", "!="]
                else:
                    operators = ["=", "!="]

                # Determine lookup_api for ForeignKey relations if possible
                lookup_api = None
                if field.is_relation and field.related_model:
                    related_name = field.related_model._meta.model_name
                    if 'customer' in related_name:
                        lookup_api = "/api/agencyapp/company/customer-dropdown/"
                    elif 'supplier' in related_name:
                        lookup_api = "/api/agencyapp/company/supplier-dropdown/"
                    elif 'user' in related_name or 'employee' in related_name:
                        lookup_api = "/api/agencyapp/dropdown/users/"
                    elif 'product' in related_name:
                        lookup_api = "/api/agencyapp/dropdown/products/"

                # Decide if this is a standard filterable field
                # Exclude auto fields, metadata fields, and system stamps
                is_standard = True
                if field_type in ('AutoField', 'BigAutoField', 'UUIDField'):
                    is_standard = False
                elif field_name in (
                    'id', 'deleted', 'deleted_at', 'created_at', 'updated_at', 
                    'last_updated_at', 'created_by', 'updated_by', 'deleted_by', 
                    'last_updated_by', 'com_key', 'tenant_id'
                ):
                    is_standard = False

                self.stdout.write(
                    f"    - {field_name} ({field_type}) - "
                    f"Label: '{display_name}' | Operators: {operators} "
                    f"{'| Standard Filterable' if is_standard else ''}"
                )

                if is_standard:
                    fields_to_sync.append({
                        'field_name': field_name,
                        'display_name': display_name,
                        'field_type': field_type,
                        'lookup_api': lookup_api,
                        'operator_choices': operators
                    })

            if sync:
                # Syncing fields to DB
                self.stdout.write(self.style.SUCCESS(
                    f"  Syncing standard filterable fields to WorkflowField table..."
                ))
                with transaction.atomic():
                    created_count = 0
                    updated_count = 0
                    for idx, f_data in enumerate(fields_to_sync, start=1):
                        obj, created = WorkflowField.objects.update_or_create(
                            event=event,
                            field_name=f_data['field_name'],
                            defaults={
                                'display_name': f_data['display_name'],
                                'field_type': f_data['field_type'],
                                'operator_choices': f_data['operator_choices'],
                                'is_active': True
                            }
                        )
                        if created:
                            created_count += 1
                        else:
                            updated_count += 1
                    self.stdout.write(self.style.SUCCESS(
                        f"    Success: Created {created_count} fields, updated {updated_count} fields."
                    ))

        if not sync:
            self.stdout.write(self.style.WARNING(
                "\nDry-run complete. Run with '--sync' to insert/register these standard fields in the database."
            ))
