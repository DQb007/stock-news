from __future__ import annotations

import json
import logging

from stock_news.logging import configure_logging


def test_configure_logging_outputs_json(capsys) -> None:
    configure_logging("INFO")
    logging.getLogger("stock_news.test").info(
        "pipeline event",
        extra={"job_id": "job-1", "task_name": "normalize_raw_item"},
    )

    captured = capsys.readouterr()
    payload = json.loads(captured.err)
    assert payload["level"] == "INFO"
    assert payload["logger"] == "stock_news.test"
    assert payload["message"] == "pipeline event"
    assert payload["job_id"] == "job-1"
    assert payload["task_name"] == "normalize_raw_item"
