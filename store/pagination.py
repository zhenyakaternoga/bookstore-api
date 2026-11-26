from rest_framework.pagination import PageNumberPagination


class StandardPagination(PageNumberPagination):
    """?page=2&page_size=20 (максимум 100 записей на страницу)."""

    page_size = 10
    page_size_query_param = "page_size"
    max_page_size = 100
