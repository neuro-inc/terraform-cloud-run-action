from io import StringIO
from unittest.mock import call, patch

import httpx
import pytest

import main


@pytest.fixture()
def api():
    with (
        patch("httpx.Client.send", autospec=True) as send,
        patch("main.time.sleep") as sleep,
    ):
        yield send, sleep
        for request_call in send.call_args_list:
            request = request_call.args[1]
            assert request.extensions["timeout"] == dict.fromkeys(
                ("connect", "read", "write", "pool"), 60
            )


def response(status, data=None):
    return httpx.Response(
        status,
        json={"data": data},
        request=httpx.Request("GET", "https://example.invalid"),
    )


@pytest.mark.parametrize("timeouts", [0, 2])
def test_lookup(api, tmp_path, monkeypatch, timeouts):
    send, sleep = api
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    send.side_effect = [httpx.ReadTimeout("slow")] * timeouts + [
        response(200, {"id": "123"})
    ]

    main.get_tf_workspace_id.callback("a", "b", "c")

    assert output.read_text() == "workspace_id=123\n"
    assert send.call_count == timeouts + 1
    assert sleep.call_args_list == [call(2), call(4)][:timeouts]


def test_lookup_after_connect_error(api, tmp_path, monkeypatch):
    send, sleep = api
    output = tmp_path / "output"
    monkeypatch.setenv("GITHUB_OUTPUT", str(output))
    send.side_effect = [
        httpx.ConnectError("unavailable"),
        response(200, {"id": "123"}),
    ]

    main.get_tf_workspace_id.callback("a", "b", "c")

    assert output.read_text() == "workspace_id=123\n"
    assert send.call_count == 2
    assert sleep.call_args_list == [call(2)]


def test_transport_error_after_four_attempts(api):
    send, sleep = api
    error = httpx.ConnectError("unavailable")
    send.side_effect = [httpx.ReadTimeout("slow")] * 3 + [error]

    with pytest.raises(httpx.ConnectError) as caught:
        main.get_tf_workspace_id.callback("a", "b", "c")

    assert caught.value is error
    assert send.call_count == 4
    assert sleep.call_args_list == [call(2), call(4), call(8)]


@pytest.mark.parametrize("status", [429, 500, 502, 503, 504])
def test_update_retries_both_requests(api, status):
    send, sleep = api
    variable = {"id": "123", "type": "vars", "attributes": {"key": "X"}}
    send.side_effect = [
        response(status),
        response(200, [variable]),
        response(status),
        response(200),
    ]

    main.update_tf_variables.callback("a", "b", StringIO("X=1\n"))

    requests = [item.args[1] for item in send.call_args_list]
    assert [req.method for req in requests] == ["GET", "GET", "PATCH", "PATCH"]
    assert requests[2].content == requests[3].content
    assert sleep.call_args_list == [call(2), call(2)]


@pytest.mark.parametrize(("status", "attempts"), [(404, 1), (503, 4)])
def test_http_error(api, status, attempts):
    send, sleep = api
    send.return_value = response(status)

    with pytest.raises(httpx.HTTPStatusError) as caught:
        main.get_tf_workspace_id.callback("a", "b", "c")

    assert caught.value.response.status_code == status
    assert send.call_count == attempts
    assert sleep.call_args_list == [call(2), call(4), call(8)][: attempts - 1]


@pytest.mark.parametrize(
    ("result", "error"),
    [
        (httpx.ReadTimeout("slow"), httpx.ReadTimeout),
        (response(503), httpx.HTTPStatusError),
    ],
)
def test_post_never_retries(api, result, error):
    send, sleep = api
    send.side_effect = [result]

    with pytest.raises(error):
        main.trigger_tf_run.callback("a", "b", "c")

    send.assert_called_once()
    assert send.call_args.args[1].method == "POST"
    sleep.assert_not_called()
