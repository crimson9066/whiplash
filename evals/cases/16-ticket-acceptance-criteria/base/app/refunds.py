from app.orders import process_refund


def refund(order, requested, purchased_at, now):
    return process_refund(order, requested)
