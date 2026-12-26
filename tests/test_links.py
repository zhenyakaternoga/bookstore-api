"""Проверка «битых» ссылок: все внутренние ссылки на страницах открываются без ошибок."""
from html.parser import HTMLParser
from urllib.parse import urljoin, urlparse

from django.test import TestCase

from .helpers import ADMIN_PASSWORD, USER_PASSWORD, client_for, make_admin, make_book, make_order, make_user


class _AnchorParser(HTMLParser):
    """Собирает адреса из всех тегов <a href="...">."""

    def __init__(self):
        super().__init__()
        self.hrefs = []

    def handle_starttag(self, tag, attrs):
        if tag == "a":
            href = dict(attrs).get("href")
            if href:
                self.hrefs.append(href)


def internal_links(page_url, html):
    """Внутренние ссылки страницы (внешние, якоря и mailto пропускаются)."""
    parser = _AnchorParser()
    parser.feed(html)
    links = set()
    for href in parser.hrefs:
        if href.startswith(("#", "mailto:", "tel:", "javascript:")):
            continue
        parsed = urlparse(urljoin(page_url, href))
        if parsed.netloc:  # ссылка на другой сайт
            continue
        links.add(parsed.path + (f"?{parsed.query}" if parsed.query else ""))
    return links


class BrokenLinksTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.user = make_user()
        cls.admin = make_admin()
        cls.book = make_book()
        for number in range(10):  # чтобы в каталоге появилась пагинация
            make_book(f"Книга {number}")
        make_order(cls.user, cls.book)

    def crawl(self, client, start_pages):
        """Открывает стартовые страницы и каждую найденную на них внутреннюю ссылку."""
        checked = set()
        for start in start_pages:
            response = client.get(start)
            self.assertEqual(response.status_code, 200, start)
            for link in internal_links(start, response.content.decode()):
                if link in checked:
                    continue
                checked.add(link)
                with self.subTest(page=start, link=link):
                    result = client.get(link)
                    self.assertLess(result.status_code, 400, f"{link} -> {result.status_code}")
        return checked

    def test_guest_has_no_broken_links(self):
        checked = self.crawl(
            client_for(), ["/", f"/books/{self.book.pk}/", "/login/", "/register/"]
        )
        self.assertIn("/login/", checked)
        self.assertIn("/register/", checked)
        self.assertIn("/?page=2", checked)  # ссылки пагинации тоже проверены

    def test_user_has_no_broken_links(self):
        checked = self.crawl(
            client_for(self.user, USER_PASSWORD), ["/", f"/books/{self.book.pk}/", "/orders/"]
        )
        self.assertIn("/orders/", checked)

    def test_admin_has_no_broken_links(self):
        checked = self.crawl(
            client_for(self.admin, ADMIN_PASSWORD), ["/", "/admin/", "/admin/report/", "/orders/"]
        )
        self.assertIn("/admin/report/", checked)
        self.assertIn("/admin/store/book/", checked)

    def test_api_documentation_links_work(self):
        client = client_for()
        for url in ("/api/docs/", "/api/redoc/", "/api/schema/"):
            with self.subTest(url=url):
                self.assertEqual(client.get(url).status_code, 200)
