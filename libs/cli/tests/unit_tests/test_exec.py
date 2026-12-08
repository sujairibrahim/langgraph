import asyncio
import os
import sys

import pytest

from langgraph_cli import exec as exec_module
from langgraph_cli.exec import subp_exec


async def test_verbose_prints_command_but_not_stdin(capsys):
    await subp_exec(
        sys.executable,
        "-c",
        "import sys; sys.stdin.read()",
        input="registry-push-token\n",
        verbose=True,
    )

    out = capsys.readouterr().out
    assert out.startswith(f"+ {sys.executable} -c"), out
    assert "registry-push-token" not in out, out


@pytest.mark.skipif(sys.platform == "win32", reason="SIGTERM is not ignorable here")
async def test_cancel_kills_process_that_ignores_sigterm(monkeypatch):
    monkeypatch.setattr(exec_module, "_TERMINATE_TIMEOUT", 0.5)
    started = asyncio.Event()
    pids: list[int] = []

    def on_stdout(line: str) -> None:
        if line.strip().isdigit():
            pids.append(int(line.strip()))
            started.set()

    code = (
        "import os, signal, time; "
        "signal.signal(signal.SIGTERM, signal.SIG_IGN); "
        "print(os.getpid(), flush=True); "
        "time.sleep(60)"
    )
    task = asyncio.create_task(
        subp_exec(sys.executable, "-u", "-c", code, on_stdout=on_stdout)
    )
    await asyncio.wait_for(started.wait(), timeout=10)
    task.cancel()
    with pytest.raises(asyncio.CancelledError):
        await task

    # the child was reaped, so the pid no longer exists
    with pytest.raises(ProcessLookupError):
        os.kill(pids[0], 0)
