from concurrent.futures import ThreadPoolExecutor
from decimal import Decimal
import importlib.util
import json
from pathlib import Path
import sys
import threading
import types
import unittest
from unittest.mock import MagicMock, patch

FUNC_PATH = Path(__file__).resolve().parents[1] / "terraform" / "lambda" / "func.py"


def load_func_module(boto3_module=None):
    if boto3_module is None:
        boto3_module = types.ModuleType("boto3")
        boto3_module.resource = MagicMock(
            side_effect=AssertionError("boto3.resource should not be called directly")
        )

    spec = importlib.util.spec_from_file_location("lambda_func_under_test", FUNC_PATH)
    module = importlib.util.module_from_spec(spec)
    with patch.dict(sys.modules, {"boto3": boto3_module}):
        spec.loader.exec_module(module)
    return module


class FakeDynamoTable:
    """In-memory stub simulating DynamoDB atomic update_item semantics."""

    def __init__(self, initial_item=None):
        self._lock = threading.Lock()
        self.items = {}
        if initial_item is not None:
            self.items[initial_item["id"]] = dict(initial_item)
        self.update_calls = []

    def get_item(self, *args, **kwargs):
        raise AssertionError("Non-atomic get_item should not be called")

    def put_item(self, *args, **kwargs):
        raise AssertionError("Non-atomic put_item should not be called")

    def update_item(
        self,
        *,
        Key,
        UpdateExpression,
        ExpressionAttributeNames,
        ExpressionAttributeValues,
        ReturnValues,
    ):
        assert UpdateExpression == "SET #views = if_not_exists(#views, :start) + :inc"
        assert ExpressionAttributeNames == {"#views": "website_views"}
        assert ExpressionAttributeValues == {":start": 0, ":inc": 1}
        assert ReturnValues == "UPDATED_NEW"

        with self._lock:
            self.update_calls.append(dict(Key))
            item_id = Key["id"]
            item = self.items.setdefault(item_id, {"id": item_id})
            attr_name = ExpressionAttributeNames["#views"]
            current = item.get(attr_name, Decimal(ExpressionAttributeValues[":start"]))
            if isinstance(current, bool) or not isinstance(current, (int, Decimal)):
                raise RuntimeError("ValidationException: incompatible operand type")
            updated = Decimal(current) + Decimal(ExpressionAttributeValues[":inc"])
            item[attr_name] = updated
            return {"Attributes": {attr_name: updated}}


class TestVisitorCounterLambda(unittest.TestCase):
    def test_increments_existing_counter_and_preserves_other_attributes(self):
        func = load_func_module()
        fake_table = FakeDynamoTable({"id": "0", "website_views": Decimal("42"), "note": "keep"})
        func.table = fake_table

        result = func.lambda_handler({}, None)

        self.assertIs(type(result), int)
        self.assertEqual(result, 43)
        self.assertEqual(json.loads(json.dumps(result)), 43)
        self.assertEqual(fake_table.items["0"]["note"], "keep")
        self.assertEqual(fake_table.items["0"]["website_views"], Decimal("43"))
        self.assertEqual(fake_table.update_calls, [{"id": "0"}])

    def test_initializes_missing_item(self):
        func = load_func_module()
        fake_table = FakeDynamoTable()
        func.table = fake_table

        result = func.lambda_handler({}, None)

        self.assertIs(type(result), int)
        self.assertEqual(result, 1)
        self.assertEqual(fake_table.items["0"], {"id": "0", "website_views": Decimal("1")})

    def test_initializes_missing_attribute_on_existing_item(self):
        func = load_func_module()
        fake_table = FakeDynamoTable({"id": "0", "note": "existing"})
        func.table = fake_table

        result = func.lambda_handler({}, None)

        self.assertIs(type(result), int)
        self.assertEqual(result, 1)
        self.assertEqual(fake_table.items["0"], {"id": "0", "note": "existing", "website_views": Decimal("1")})

    def test_preserves_all_concurrent_increments(self):
        func = load_func_module()
        fake_table = FakeDynamoTable({"id": "0", "website_views": Decimal("10")})
        func.table = fake_table
        worker_count = 50

        with ThreadPoolExecutor(max_workers=10) as executor:
            results = list(executor.map(lambda _: func.lambda_handler({}, None), range(worker_count)))

        self.assertTrue(all(type(r) is int for r in results))
        self.assertEqual(sorted(results), list(range(11, 11 + worker_count)))
        self.assertEqual(fake_table.items["0"]["website_views"], Decimal(10 + worker_count))

    def test_lazy_initializes_and_reuses_dynamodb_table(self):
        mock_table = MagicMock()
        mock_table.update_item.return_value = {"Attributes": {"website_views": Decimal("7")}}
        mock_dynamodb = MagicMock()
        mock_dynamodb.Table.return_value = mock_table
        fake_boto3 = types.ModuleType("boto3")
        fake_boto3.resource = MagicMock(return_value=mock_dynamodb)

        func = load_func_module(boto3_module=fake_boto3)

        self.assertEqual(func.lambda_handler({}, None), 7)
        mock_table.update_item.return_value = {"Attributes": {"website_views": Decimal("8")}}
        self.assertEqual(func.lambda_handler({}, None), 8)

        fake_boto3.resource.assert_called_once_with("dynamodb")
        mock_dynamodb.Table.assert_called_once_with("cloud-resume")

    def test_handles_dynamodb_failure_without_leaking_details(self):
        func = load_func_module()
        mock_table = MagicMock()
        mock_table.update_item.side_effect = RuntimeError("AccessDeniedException: internal role detail")
        func.table = mock_table

        with self.assertLogs(func.logger, level="ERROR") as logs:
            result = func.lambda_handler({}, None)

        self.assertEqual(result, "Error updating views")
        self.assertNotIn("AccessDeniedException", result)
        self.assertNotIn("internal role detail", result)
        self.assertEqual(json.loads(json.dumps(result)), "Error updating views")
        self.assertTrue(any("internal role detail" in line for line in logs.output))

    def test_handles_missing_or_invalid_updated_attributes_safely(self):
        invalid_responses = [
            None,
            {},
            {"Attributes": {}},
            {"Attributes": {"website_views": None}},
            {"Attributes": {"website_views": "43"}},
            {"Attributes": {"website_views": True}},
            {"Attributes": {"website_views": Decimal("43.5")}},
            {"Attributes": {"website_views": Decimal("NaN")}},
            {"Attributes": {"website_views": Decimal("Infinity")}},
        ]
        for payload in invalid_responses:
            with self.subTest(payload=payload):
                func = load_func_module()
                mock_table = MagicMock()
                mock_table.update_item.return_value = payload
                func.table = mock_table

                with self.assertLogs(func.logger, level="ERROR"):
                    result = func.lambda_handler({}, None)

                self.assertEqual(result, "Error updating views")

    def test_handles_decimal_integer_value(self):
        func = load_func_module()
        mock_table = MagicMock()
        mock_table.update_item.return_value = {"Attributes": {"website_views": Decimal("100.0")}}
        func.table = mock_table

        result = func.lambda_handler({}, None)

        self.assertIs(type(result), int)
        self.assertEqual(result, 100)


if __name__ == "__main__":
    unittest.main()
