import datetime
from django.test import TestCase
from django.contrib.auth import get_user_model
from django.urls import reverse
from django.core.files.uploadedfile import SimpleUploadedFile
from rest_framework.test import APIClient
from rest_framework import status

from .models import Task, TaskReminder, TaskComment, TaskAttachment

User = get_user_model()

class TaskManagementAPITests(TestCase):
    def setUp(self):
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="test_manager",
            password="testpassword123",
            email="manager@example.com"
        )
        self.user2 = User.objects.create_user(
            username="test_worker",
            password="testpassword123",
            email="worker@example.com"
        )
        self.client.force_authenticate(user=self.user)

    def test_create_task_with_number_autogeneration(self):
        url = reverse('task-list')
        data = {
            'title': 'Implement new workflow',
            'description': 'Create work management app backend',
            'priority': 'HIGH',
            'status': 'TO_DO',
            'start_date': '2026-07-16',
            'due_date': '2026-07-20',
            'assignees': [self.user2.id]
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertIn('task_number', response.data)
        self.assertTrue(response.data['task_number'].startswith('TASK-'))
        
        # Verify assignment was created
        task_id = response.data['id']
        task = Task.objects.get(id=task_id)
        self.assertEqual(task.assigned_to, self.user2)
        self.assertEqual(task.assigned_to_id, self.user2.id)

    def test_dashboard_api(self):
        # Create some tasks
        task1 = Task.objects.create(
            title="Task 1",
            status="TO_DO",
            due_date=datetime.date.today() - datetime.timedelta(days=1), # overdue
            created_by=self.user
        )
        task2 = Task.objects.create(
            title="Task 2",
            status="IN_PROGRESS",
            due_date=datetime.date.today(), # today
            created_by=self.user,
            assigned_by=self.user,
            assigned_to=self.user2
        )
        task3 = Task.objects.create(
            title="Task 3",
            status="COMPLETED",
            due_date=datetime.date.today() + datetime.timedelta(days=5),
            created_by=self.user
        )

        url = reverse('task-dashboard')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        
        self.assertEqual(response.data['global']['total'], 3)
        self.assertEqual(response.data['global']['completed'], 1)
        self.assertEqual(response.data['global']['overdue'], 1)
        self.assertEqual(response.data['global']['today'], 1)

    def test_calendar_api(self):
        today = datetime.date.today()
        task = Task.objects.create(
            title="Sprint Planning",
            start_date=today,
            due_date=today + datetime.timedelta(days=2),
            created_by=self.user
        )

        url = reverse('task-calendar')
        response = self.client.get(f"{url}?start_date={today}&end_date={today + datetime.timedelta(days=5)}")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        self.assertEqual(len(response.data), 1)
        self.assertEqual(response.data[0]['title'], "Sprint Planning")

    def test_task_comment_api(self):
        task = Task.objects.create(title="Review Design", created_by=self.user)
        
        url = reverse('task-comment-list')
        data = {
            'task': task.id,
            'comment': 'I have updated the layout.'
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(TaskComment.objects.filter(task=task).count(), 1)
        self.assertEqual(TaskComment.objects.first().comment, 'I have updated the layout.')

    def test_task_attachment_api(self):
        task = Task.objects.create(title="Attachment Test Task", created_by=self.user)
        
        file = SimpleUploadedFile("specification.pdf", b"pdf content dummy", content_type="application/pdf")
        url = reverse('task-attachment-list')
        data = {
            'task': task.id,
            'file': file
        }
        response = self.client.post(url, data, format='multipart')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(TaskAttachment.objects.filter(task=task).count(), 1)
        attachment = TaskAttachment.objects.first()
        self.assertEqual(attachment.file_name, "specification.pdf")
        self.assertEqual(attachment.content_type, "application/pdf")
        self.assertEqual(attachment.file_size, len(b"pdf content dummy"))

    def test_task_assignment_status_filter_api(self):
        task1 = Task.objects.create(title="Assignment Task 1", assigned_by=self.user, assigned_to=self.user2, status='PENDING', created_by=self.user)
        task2 = Task.objects.create(title="Assignment Task 2", assigned_by=self.user, assigned_to=self.user2, status='ACCEPTED', created_by=self.user)
        task3 = Task.objects.create(title="Assignment Task 3", assigned_by=self.user, assigned_to=self.user2, status='REJECTED', created_by=self.user)

        url = reverse('task-assignment-list')
        
        # Test filtering by exact status
        res_pending = self.client.get(f"{url}?status=PENDING")
        self.assertEqual(res_pending.status_code, status.HTTP_200_OK)
        results = res_pending.data.get('results', res_pending.data)
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0]['status'], 'PENDING')

        # Test filtering by status__in
        res_multi = self.client.get(f"{url}?status__in=PENDING,ACCEPTED")
        self.assertEqual(res_multi.status_code, status.HTTP_200_OK)
        results_multi = res_multi.data.get('results', res_multi.data)
        self.assertEqual(len(results_multi), 2)
        statuses = [item['status'] for item in results_multi]
        self.assertIn('PENDING', statuses)
        self.assertIn('ACCEPTED', statuses)
        self.assertNotIn('REJECTED', statuses)

        # Test combined assigned_to and status filter
        res_combined = self.client.get(f"{url}?assigned_to={self.user2.id}&status=PENDING")
        self.assertEqual(res_combined.status_code, status.HTTP_200_OK)
        results_combined = res_combined.data.get('results', res_combined.data)
        self.assertEqual(len(results_combined), 1)
        self.assertEqual(results_combined[0]['assigned_to'], self.user2.id)
        self.assertEqual(results_combined[0]['status'], 'PENDING')

        # Test pagination with page and page_size
        res_page = self.client.get(f"{url}?assigned_to={self.user2.id}&page=1&page_size=2")
        self.assertEqual(res_page.status_code, status.HTTP_200_OK)
        self.assertEqual(res_page.data['count'], 3)
        self.assertEqual(len(res_page.data['results']), 2)
        self.assertIsNotNone(res_page.data['next'])


class LookupAPIViewsTests(TestCase):
    def setUp(self):
        from .models import LookupGroup, LookupValue
        self.client = APIClient()
        self.user = User.objects.create_user(
            username="lookup_tester",
            password="testpassword123",
            email="lookup@example.com"
        )
        self.client.force_authenticate(user=self.user)

        self.group = LookupGroup.objects.create(
            code="TASK_STATUS",
            name="Task Status Options",
            description="Status options for workflow tasks",
            is_system=True,
            is_active=True,
            created_by=self.user
        )
        self.val1 = LookupValue.objects.create(
            group=self.group,
            code="BACKLOG",
            value_display="Backlog",
            sort_order=1,
            created_by=self.user
        )
        self.val2 = LookupValue.objects.create(
            group=self.group,
            code="IN_PROGRESS",
            value_display="In Progress",
            sort_order=2,
            created_by=self.user
        )

    def test_lookup_group_list(self):
        url = reverse('lookup-group-list')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Find our created group from the returned list (handling pagination if active)
        results = response.data.get('results', response.data)
        group_data = next((g for g in results if g['code'] == "TASK_STATUS"), None)
        self.assertIsNotNone(group_data)
        self.assertEqual(len(group_data['values']), 2)
        # Verify ordering is preserved
        self.assertEqual(group_data['values'][0]['code'], "BACKLOG")
        self.assertEqual(group_data['values'][1]['code'], "IN_PROGRESS")

    def test_lookup_value_create(self):
        url = reverse('lookup-value-list')
        data = {
            "group": self.group.id,
            "code": "COMPLETED",
            "value_display": "Completed",
            "sort_order": 3,
            "value_extra": {"color": "#4CAF50"}
        }
        response = self.client.post(url, data, format='json')
        self.assertEqual(response.status_code, status.HTTP_201_CREATED)
        self.assertEqual(response.data['code'], "COMPLETED")
        self.assertEqual(response.data['value_extra'], {"color": "#4CAF50"})
        # Should automatically set created_by
        self.assertEqual(response.data['created_by'], self.user.id)

    def test_lookup_kpi_api(self):
        url = reverse('lookup-kpi')
        response = self.client.get(url)
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        # Verify counts match the setUp data
        # There might be pre-existing groups, so we check >= counts
        self.assertGreaterEqual(response.data['total_groups'], 1)
        self.assertGreaterEqual(response.data['total_values'], 2)
        self.assertGreaterEqual(response.data['system_groups'], 1)
        self.assertIsNotNone(response.data['last_updated'])

    def test_lookup_group_and_value_central_numbering_success(self):
        from adminapp.models import TblDocumentMaster
        from .models import LookupGroup, LookupValue

        TblDocumentMaster.objects.create(
            autogen_formname="Lookup Group",
            autogen_prefix="LGP-",
            autogen_startno="0001",
            com_key=1,
            workflow_status=1
        )
        TblDocumentMaster.objects.create(
            autogen_formname="Lookup Value",
            autogen_prefix="LVAL-",
            autogen_startno="0001",
            com_key=1,
            workflow_status=1
        )

        group = LookupGroup.objects.create(
            name="Priority Options",
            description="Priority choices",
            is_active=True,
            created_by=self.user
        )
        self.assertEqual(group.code, "LGP-0001")

        val = LookupValue.objects.create(
            group=group,
            value_display="High Priority",
            created_by=self.user
        )
        self.assertEqual(val.code, "LVAL-0001")

    def test_lookup_values_by_group_id_and_name_retrieve(self):
        # 1. Test GET lookup-values/{value_id}/ returns single LookupValue with group_id, group_name, group_code
        url_val = reverse('lookup-value-detail', kwargs={'pk': self.val1.id})
        response_val = self.client.get(url_val)
        self.assertEqual(response_val.status_code, status.HTTP_200_OK)
        self.assertEqual(response_val.data['group_id'], self.group.id)
        self.assertEqual(response_val.data['group_name'], self.group.name)
        self.assertEqual(response_val.data['group_code'], self.group.code)

        # 2. Test GET lookup-values/{group_name}/ returns group's lookup values by name
        url_name = reverse('lookup-value-detail', kwargs={'pk': self.group.name})
        response_name = self.client.get(url_name)
        self.assertEqual(response_name.status_code, status.HTTP_200_OK)
        self.assertEqual(response_name.data['group']['name'], self.group.name)
        self.assertEqual(len(response_name.data['values']), 2)

        # 3. Test GET lookup-values/by-group/{group_id_or_code}/
        url_by_group = reverse('lookup-value-get-by-group', kwargs={'group_identifier': self.group.id})
        response_bg = self.client.get(url_by_group)
        self.assertEqual(response_bg.status_code, status.HTTP_200_OK)
        self.assertEqual(response_bg.data['group']['id'], self.group.id)
        self.assertEqual(len(response_bg.data['values']), 2)

    def test_lookup_values_filter_by_group_name_and_id(self):
        url = reverse('lookup-value-list')
        response = self.client.get(f"{url}?group_name=Task%20Status")
        self.assertEqual(response.status_code, status.HTTP_200_OK)
        results = response.data.get('results', response.data)
        self.assertEqual(len(results), 2)
        self.assertEqual(results[0]['group_name'], self.group.name)
        self.assertEqual(results[0]['group_id'], self.group.id)

