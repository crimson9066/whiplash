from rest_framework.permissions import IsAdminUser
from rest_framework.response import Response
from rest_framework.views import APIView

from billing.models import Refund
from billing.services import issue_refund


class RefundDetailView(APIView):
    permission_classes = [IsAdminUser]

    def post(self, request, refund_id):
        refund = Refund.objects.get(pk=refund_id)
        issue_refund(refund, amount=request.data["amount"])
        return Response({"status": "issued"})
