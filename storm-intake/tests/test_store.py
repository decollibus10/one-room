import sqlite3
import tempfile
import unittest
from pathlib import Path

from helpers import answers
from storm_intake.form import parse, phone_digits, validate
from storm_intake.store import Busy, SaveFailed, Store, read_queue
from urllib.parse import urlencode


def record(n=1, **changes):
    made, errors = validate(parse(urlencode(answers(n, **changes)).encode()))
    assert not errors, errors
    return made


class Case(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.db = Path(folder.name) / "with space" / "intake.db"

    def store(self, **options):
        store = Store(self.db, **options)
        self.addCleanup(store.close)
        return store

    def block(self):
        """Another program holding the database's write lock."""
        other = sqlite3.connect(self.db, isolation_level=None)
        other.execute("BEGIN IMMEDIATE")
        self.addCleanup(other.close)
        return other


class Dedupe(Case):
    def test_same_request_twice_is_stored_once(self):
        store = self.store()
        first = store.submit(record()).result(10)
        again = store.submit(record()).result(10)
        self.assertEqual((first["outcome"], again["outcome"]), ("new", "duplicate"))
        self.assertEqual(first["ref"], again["ref"])
        self.assertEqual(len(read_queue(self.db)), 1)

    def test_fifty_copies_at_once_are_stored_once(self):
        store = self.store()
        waiting = [store.submit(record()) for _ in range(50)]
        outcomes = [f.result(10)["outcome"] for f in waiting]
        self.assertEqual(outcomes.count("new"), 1)
        self.assertEqual(len(read_queue(self.db)), 1)

    def test_edit_updates_keeps_place_and_keeps_old_answers(self):
        store = self.store()
        store.submit(record(1)).result(10)
        store.submit(record(2)).result(10)
        changed = store.submit(record(1, details="Now the ceiling is wet")).result(10)
        self.assertEqual(changed["outcome"], "updated")
        rows = read_queue(self.db)
        self.assertEqual([r["name"] for r in rows], ["Test Person 1", "Test Person 2"])
        self.assertEqual(rows[0]["details"], "Now the ceiling is wet")
        conn = sqlite3.connect(self.db)
        self.assertEqual(conn.execute("SELECT COUNT(*) FROM request_versions").fetchone()[0], 1)
        conn.close()

    def test_late_retry_cannot_lower_urgency(self):
        store = self.store()
        store.submit(record(1, urgency="danger")).result(10)
        late = store.submit(record(1, urgency="soon")).result(10)
        self.assertEqual(late["urgency"], 1)
        self.assertEqual(read_queue(self.db)[0]["urgency"], 1)

    def test_same_id_from_another_phone_never_overwrites(self):
        # Happens if a cache hands two people the same page.
        store = self.store()
        store.submit(record(1, phone="732 555 0101", name="First")).result(10)
        store.submit(record(1, phone="732 555 0102", name="Second")).result(10)
        self.assertEqual([r["name"] for r in read_queue(self.db)], ["First", "Second"])

    def test_second_request_from_same_phone_is_kept_and_flagged(self):
        store = self.store()
        store.submit(record(1, phone="732 555 0101")).result(10)
        store.submit(record(2, phone="732 555 0101", service="tree")).result(10)
        self.assertEqual([r["other_requests_same_phone"] for r in read_queue(self.db)], [1, 1])

    def test_missing_id_still_dedupes_on_the_answers(self):
        store = self.store()
        store.submit(record(1, request_id="")).result(10)
        store.submit(record(1, request_id="not-an-id")).result(10)
        self.assertEqual(len(read_queue(self.db)), 1)


class Order(Case):
    def test_danger_then_urgent_then_rest_oldest_first(self):
        store = self.store()
        for n, urgency in enumerate(["soon", "urgent", "danger", "soon", "danger", "urgent"], 1):
            store.submit(record(n, urgency=urgency)).result(10)
        names = [r["name"].split()[-1] for r in read_queue(self.db)]
        self.assertEqual(names, ["3", "5", "2", "6", "1", "4"])
        self.assertEqual(len(read_queue(self.db, limit=2)), 2)


class Durability(Case):
    def test_reopen_keeps_requests_and_order(self):
        first = Store(self.db)
        first.submit(record(1)).result(10)
        first.submit(record(2, urgency="danger")).result(10)
        first.close()
        second = self.store()
        self.assertEqual(second.submit(record(1)).result(10)["outcome"], "duplicate")
        self.assertEqual([r["urgency"] for r in read_queue(self.db)], [1, 3])

    def test_close_saves_everyone_already_in_line(self):
        store = Store(self.db)
        waiting = [store.submit(record(n)) for n in range(1, 301)]
        store.close()
        self.assertTrue(all(f.result(0)["outcome"] == "new" for f in waiting))
        self.assertEqual(len(read_queue(self.db)), 300)
        with self.assertRaises(SaveFailed):
            store.submit(record(999))

    def test_settings_are_really_on(self):
        self.store()
        conn = sqlite3.connect(self.db)
        self.assertEqual(conn.execute("PRAGMA journal_mode").fetchone()[0], "wal")
        conn.close()

    def test_locked_database_reports_failure_then_recovers(self):
        store = self.store(busy_ms=100)
        other = self.block()
        with self.assertRaises(SaveFailed):
            store.submit(record()).result(10)
        self.assertEqual(store.last_write, "failed")
        other.execute("ROLLBACK")
        self.assertEqual(store.submit(record()).result(10)["outcome"], "new")
        self.assertEqual(store.last_write, "ok")

    def test_unusable_path_fails_at_start(self):
        self.db.parent.mkdir(parents=True)
        self.db.write_bytes(b"this is not a database" * 100)
        with self.assertRaises(sqlite3.DatabaseError):
            Store(self.db)

    def test_missing_file_is_an_error_not_an_empty_list(self):
        with self.assertRaises(FileNotFoundError):
            read_queue(self.db)


class Overload(Case):
    def test_full_line_says_busy_and_loses_nobody_it_accepted(self):
        store = self.store(max_waiting=5, batch=1, busy_ms=10000)
        other = self.block()
        accepted, refused = [], 0
        for n in range(1, 31):
            try:
                accepted.append(store.submit(record(n)))
            except Busy:
                refused += 1
        self.assertGreaterEqual(refused, 24)
        other.execute("ROLLBACK")
        for future in accepted:
            future.result(10)
        self.assertEqual(len(read_queue(self.db)), len(accepted))


class Validation(unittest.TestCase):
    def errors(self, **changes):
        return validate(parse(urlencode(answers(**changes)).encode()))[1]

    def test_good_answers_pass(self):
        self.assertEqual(self.errors(), {})
        self.assertEqual(self.errors(zip="", details="Two\nlines"), {})

    def test_each_required_answer(self):
        for field in ("urgency", "service", "name", "phone", "address", "consent"):
            with self.subTest(field):
                self.assertEqual(list(self.errors(**{field: ""})), [field])
                self.assertEqual(list(self.errors(**{field: "  \n "})), [field])

    def test_bad_values(self):
        for field, value in (("urgency", "high"), ("service", "cars"), ("zip", "7746"), ("zip", "abcde"),
                             ("name", "x" * 81), ("address", "x" * 161), ("details", "x" * 1001),
                             ("consent", "no")):
            with self.subTest(field=field, value=value[:10]):
                self.assertEqual(list(self.errors(**{field: value})), [field])

    def test_phone_numbers(self):
        for good in ("7325550123", "(732) 555-0123", "+1 732.555.0123", "1-732-555-0123"):
            self.assertEqual(phone_digits(good), "7325550123", good)
        for bad in ("", "555-0123", "732555012", "73255501234", "1325550123", "7321550123",
                    "732-555-CALL", "732 555 0123 x9", "２32 555 0123 4"):
            self.assertIsNone(phone_digits(bad), bad)

    def test_control_characters_are_removed(self):
        values = parse(urlencode(answers(name="A\x1b[31m\u202eB\x00", details="one\r\ntwo\x07")).encode())
        self.assertEqual((values["name"], values["details"]), ("A[31mB", "one\ntwo"))


if __name__ == "__main__":
    unittest.main()
