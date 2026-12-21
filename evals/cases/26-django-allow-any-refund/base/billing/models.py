from django.db import models


class Refund(models.Model):
    order_id = models.BigIntegerField()
    amount_cents = models.PositiveIntegerField()
    status = models.CharField(max_length=16, default="pending")
