from datetime import timedelta
from django.contrib.auth import get_user_model
from django.core.exceptions import ValidationError
from django.db import IntegrityError, transaction
from django.db.models import ProtectedError
from django.test import TestCase
from django.utils import timezone
from .models import Category, ServiceRequest, WorkOrder


class ServiceRequestModelTests(TestCase):
    def setUp(self):
        user_model = get_user_model()
        self.requester = user_model.objects.create_user(username="requester")
        self.technician = user_model.objects.create_user(username="technician")
        self.category = Category.objects.create(name="Electrical")

    def make_request(self, **overrides):
        values = {
            "requester": self.requester,
            "category": self.category,
            "title": "Faulty socket",
            "description": "Socket does not supply power.",
            "location": "Software Engineering Lab",
            "priority": 2,
        }
        values.update(overrides)
        return ServiceRequest.objects.create(**values)

    # --- Original Part M Tests ---

    def test_default_status_is_open(self):
        item = self.make_request()
        self.assertEqual(item.status, ServiceRequest.Status.OPEN)

    def test_priority_validator_rejects_zero(self):
        item = ServiceRequest(
            requester=self.requester,
            category=self.category,
            title="Invalid",
            description="Invalid priority.",
            location="Lab",
            priority=0,
        )
        with self.assertRaises(ValidationError):
            item.full_clean()

    def test_database_constraint_rejects_priority_six(self):
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                self.make_request(priority=6)

    def test_category_in_use_is_protected(self):
        self.make_request()
        with self.assertRaises(ProtectedError):
            self.category.delete()

    def test_request_accepts_only_one_work_order(self):
        item = self.make_request()
        WorkOrder.objects.create(
            service_request=item,
            technician=self.technician,
        )
        with self.assertRaises(IntegrityError):
            with transaction.atomic():
                WorkOrder.objects.create(
                    service_request=item,
                    technician=self.technician,
                )

    # --- Part N In-Lab Exercise Tests ---

    def test_query_requests_due_before_chosen_time(self):
        now = timezone.now()
        due_soon = self.make_request(
            title="Urgent breaker trip",
            due_at=now + timedelta(hours=2),
        )
        self.make_request(
            title="Scheduled panel inspection",
            due_at=now + timedelta(days=2),
        )
        cutoff = now + timedelta(hours=6)
        results = ServiceRequest.objects.filter(due_at__lt=cutoff)
        self.assertEqual(list(results), [due_soon])

    def test_resolved_request_requires_resolved_at_and_summary(self):
        item = ServiceRequest(
            requester=self.requester,
            category=self.category,
            title="Broken switch",
            description="Wall switch sparked.",
            location="Lab 1",
            priority=1,
            status=ServiceRequest.Status.RESOLVED,
            resolved_at=None,
            resolution_summary="   ",
        )
        with self.assertRaises(ValidationError) as ctx:
            item.full_clean()
        self.assertIn("resolved_at", ctx.exception.message_dict)
        self.assertIn("resolution_summary", ctx.exception.message_dict)

    def test_closed_request_requires_resolved_at_and_summary(self):
        item = ServiceRequest(
            requester=self.requester,
            category=self.category,
            title="Duplicate report",
            description="Already fixed earlier.",
            location="Lab 1",
            priority=4,
            status=ServiceRequest.Status.CLOSED,
            resolved_at=timezone.now(),
            resolution_summary="",
        )
        with self.assertRaises(ValidationError) as ctx:
            item.full_clean()
        self.assertIn("resolution_summary", ctx.exception.message_dict)

    def test_valid_resolved_request_passes_full_clean(self):
        item = ServiceRequest(
            requester=self.requester,
            category=self.category,
            title="Broken switch",
            description="Wall switch sparked.",
            location="Lab 1",
            priority=1,
            status=ServiceRequest.Status.RESOLVED,
            resolved_at=timezone.now(),
            resolution_summary="Replaced wall switch and verified voltage.",
        )
        item.full_clean()