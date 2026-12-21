def issue_refund(refund, amount):
    refund.amount_cents = amount
    refund.status = "issued"
    refund.save(update_fields=["amount_cents", "status"])
    return refund
