from decimal import Decimal
import logging

import boto3

logger = logging.getLogger(__name__)

TABLE_NAME = "cloud-resume"
COUNTER_KEY = {"id": "0"}
COUNTER_ATTR = "website_views"
ERROR_MESSAGE = "Error updating views"

dynamodb = None
table = None


def _get_table():
    global dynamodb, table
    if table is None:
        dynamodb = boto3.resource("dynamodb")
        table = dynamodb.Table(TABLE_NAME)
    return table


def _to_counter_int(value):
    if isinstance(value, bool) or not isinstance(value, (int, Decimal)):
        raise ValueError("Counter value is not numeric")
    if isinstance(value, Decimal) and (not value.is_finite() or value % 1 != 0):
        raise ValueError("Counter value is not a finite integer")
    return int(value)


def lambda_handler(event, context):
    try:
        response = _get_table().update_item(
            Key=COUNTER_KEY,
            UpdateExpression="SET #views = if_not_exists(#views, :start) + :inc",
            ExpressionAttributeNames={"#views": COUNTER_ATTR},
            ExpressionAttributeValues={
                ":start": 0,
                ":inc": 1,
            },
            ReturnValues="UPDATED_NEW",
        )
        attributes = response.get("Attributes") if isinstance(response, dict) else None
        if not isinstance(attributes, dict) or COUNTER_ATTR not in attributes:
            raise ValueError("Missing updated counter attribute")
        return _to_counter_int(attributes[COUNTER_ATTR])
    except Exception:
        logger.exception(ERROR_MESSAGE)
        return ERROR_MESSAGE
