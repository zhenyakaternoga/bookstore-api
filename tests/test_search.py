"""Тесты поиска и фильтрации: на сайте (каталог) и в REST API.

Важно: на SQLite поиск без учёта регистра работает только для латиницы, поэтому
проверки регистра сделаны на английских названиях; для русских — совпадение регистра точное.
"""
from django.test import TestCase
from rest_framework.test import APITestCase

from .helpers import api_client, make_author, make_book, make_genre, make_user


class SiteSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.programming = make_genre("Programming")
        cls.databases = make_genre("Databases")
        cls.python = make_book("Python Basics", make_author("Mark", "Lutz"), genres=[cls.programming])
        cls.django = make_book("Django Guide", make_author("Adrian", "Holovaty"), genres=[cls.programming])
        cls.sql = make_book("Learning SQL", make_author("Alan", "Beaulieu"), genres=[cls.databases])

    def titles(self, **params):
        response = self.client.get("/", params)
        self.assertEqual(response.status_code, 200)
        return sorted(book.title for book in response.context["page"])

    ALL = ["Django Guide", "Learning SQL", "Python Basics"]

    def test_without_query_shows_everything(self):
        self.assertEqual(self.titles(), self.ALL)

    def test_search_by_title(self):
        self.assertEqual(self.titles(q="Python"), ["Python Basics"])

    def test_search_is_case_insensitive(self):
        for query in ("python", "PYTHON", "pYtHoN"):
            with self.subTest(query=query):
                self.assertEqual(self.titles(q=query), ["Python Basics"])

    def test_search_by_part_of_title(self):
        self.assertEqual(self.titles(q="earn"), ["Learning SQL"])

    def test_search_by_author_last_name(self):
        self.assertEqual(self.titles(q="Holovaty"), ["Django Guide"])
        self.assertEqual(self.titles(q="lutz"), ["Python Basics"])

    def test_search_by_author_first_name(self):
        self.assertEqual(self.titles(q="Alan"), ["Learning SQL"])

    def test_search_by_isbn(self):
        self.assertEqual(self.titles(q=self.django.isbn), ["Django Guide"])

    def test_nothing_found(self):
        response = self.client.get("/", {"q": "zzzzzz"})
        self.assertEqual(list(response.context["page"]), [])
        self.assertContains(response, "Ничего не найдено")

    def test_blank_query_is_ignored(self):
        self.assertEqual(self.titles(q="   "), self.ALL)

    def test_query_is_kept_in_search_field(self):
        response = self.client.get("/", {"q": "Python"})
        self.assertContains(response, 'value="Python"')

    def test_filter_by_genre(self):
        self.assertEqual(self.titles(genre=self.databases.pk), ["Learning SQL"])
        self.assertEqual(self.titles(genre=self.programming.pk), ["Django Guide", "Python Basics"])

    def test_search_combined_with_genre(self):
        self.assertEqual(self.titles(q="Django", genre=self.programming.pk), ["Django Guide"])
        self.assertEqual(self.titles(q="Django", genre=self.databases.pk), [])

    def test_unknown_genre_gives_empty_result(self):
        self.assertEqual(self.titles(genre=999999), [])

    def test_invalid_genre_value_is_ignored(self):
        for value in ("abc", "-1", "1.5", ""):
            with self.subTest(genre=value):
                self.assertEqual(self.titles(genre=value), self.ALL)


class RussianSearchTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        cls.war = make_book("Война и мир", make_author("Лев", "Толстой"))
        cls.crime = make_book("Преступление и наказание", make_author("Фёдор", "Достоевский"))

    def titles(self, query):
        return sorted(book.title for book in self.client.get("/", {"q": query}).context["page"])

    def test_by_title_word(self):
        self.assertEqual(self.titles("Война"), ["Война и мир"])
        self.assertEqual(self.titles("наказание"), ["Преступление и наказание"])

    def test_by_author(self):
        self.assertEqual(self.titles("Толстой"), ["Война и мир"])
        self.assertEqual(self.titles("Достоевский"), ["Преступление и наказание"])

    def test_word_in_both_titles(self):
        self.assertEqual(len(self.titles(" и ")), 2)


class SearchPaginationTests(TestCase):
    @classmethod
    def setUpTestData(cls):
        for number in range(10):
            make_book(f"Python Book {number}")
        make_book("Django Guide")

    def test_results_are_split_into_pages(self):
        first = self.client.get("/", {"q": "Python"})
        second = self.client.get("/", {"q": "Python", "page": 2})
        self.assertEqual(first.context["page"].paginator.count, 10)
        self.assertEqual(len(first.context["page"]), 8)
        self.assertEqual(len(second.context["page"]), 2)

    def test_page_links_keep_the_query(self):
        first = self.client.get("/", {"q": "Python"})
        second = self.client.get("/", {"q": "Python", "page": 2})
        self.assertContains(first, "q=Python&page=2")
        self.assertContains(second, "q=Python&page=1")

    def test_bad_page_numbers_do_not_break_the_page(self):
        response = self.client.get("/", {"page": "abc"})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page"].number, 1)
        response = self.client.get("/", {"page": 999})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.context["page"].number, response.context["page"].paginator.num_pages)


class ApiSearchTests(APITestCase):
    def setUp(self):
        self.client = api_client(make_user())
        self.programming = make_genre("Programming")
        self.databases = make_genre("Databases")
        self.python = make_book(
            "Python Basics", make_author("Mark", "Lutz"), price="30.00",
            genres=[self.programming], published_year=2013,
        )
        self.django = make_book(
            "Django Guide", make_author("Adrian", "Holovaty"), price="10.00",
            genres=[self.programming], published_year=2020,
        )
        self.sql = make_book(
            "Learning SQL", make_author("Alan", "Beaulieu"), price="20.00",
            genres=[self.databases], published_year=2020, description="Relational databases for beginners",
        )

    def titles(self, url, **params):
        response = self.client.get(url, params)
        self.assertEqual(response.status_code, 200, response.data)
        return [item["title"] for item in response.data["results"]]

    def test_search_by_title(self):
        self.assertEqual(self.titles("/api/books/", search="Python"), ["Python Basics"])

    def test_search_by_author(self):
        self.assertEqual(self.titles("/api/books/", search="Holovaty"), ["Django Guide"])

    def test_search_by_isbn(self):
        self.assertEqual(self.titles("/api/books/", search=self.sql.isbn), ["Learning SQL"])

    def test_search_by_description(self):
        self.assertEqual(self.titles("/api/books/", search="relational"), ["Learning SQL"])

    def test_search_without_results(self):
        response = self.client.get("/api/books/", {"search": "zzzzzz"})
        self.assertEqual(response.data["count"], 0)
        self.assertEqual(response.data["results"], [])

    def test_filter_by_author(self):
        self.assertEqual(self.titles("/api/books/", author=self.django.author_id), ["Django Guide"])

    def test_filter_by_genre(self):
        self.assertEqual(
            self.titles("/api/books/", genres=self.programming.pk), ["Django Guide", "Python Basics"]
        )

    def test_filter_by_year(self):
        self.assertEqual(self.titles("/api/books/", published_year=2020), ["Django Guide", "Learning SQL"])

    def test_filters_can_be_combined(self):
        self.assertEqual(
            self.titles("/api/books/", published_year=2020, genres=self.databases.pk), ["Learning SQL"]
        )
        self.assertEqual(self.titles("/api/books/", published_year=2020, search="Python"), [])

    def test_ordering_by_price(self):
        self.assertEqual(
            self.titles("/api/books/", ordering="price"), ["Django Guide", "Learning SQL", "Python Basics"]
        )
        self.assertEqual(
            self.titles("/api/books/", ordering="-price"), ["Python Basics", "Learning SQL", "Django Guide"]
        )

    def test_default_ordering_is_by_title(self):
        self.assertEqual(self.titles("/api/books/"), ["Django Guide", "Learning SQL", "Python Basics"])

    def test_invalid_filter_value_gives_400(self):
        self.assertEqual(self.client.get("/api/books/", {"author": "abc"}).status_code, 400)
        self.assertEqual(self.client.get("/api/books/", {"published_year": "abc"}).status_code, 400)

    def test_search_authors_and_genres(self):
        self.assertEqual(self.client.get("/api/authors/", {"search": "Holovaty"}).data["count"], 1)
        self.assertEqual(self.client.get("/api/genres/", {"search": "Data"}).data["count"], 1)
