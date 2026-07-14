"""Standard pagination for all list endpoints.

All paginated responses include count, page number, total pages,
and next/previous links in the standard envelope.
"""
import math

from rest_framework.pagination import PageNumberPagination
from rest_framework.response import Response


class StandardPagination(PageNumberPagination):
    """Standard pagination: 20 items per page."""
    page_size = 20
    page_size_query_param = 'page_size'
    max_page_size = 100

    def get_paginated_response(self, data):
        """Return paginated response in the standard envelope."""
        return Response({
            'status': 'success',
            'data': data,
            'pagination': {
                'count': self.page.paginator.count,
                'page': self.page.number,
                'pages': math.ceil(self.page.paginator.count / self.get_page_size(self.request)),
                'next': self.get_next_link(),
                'previous': self.get_previous_link(),
            },
        })
