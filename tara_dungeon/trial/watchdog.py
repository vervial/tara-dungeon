"""Process boundary for live trials whose cooperative cancellation may stall."""

import multiprocessing
import time
import traceback


def _worker(send, target, args, kwargs):
    try:
        send.send((True, target(*args, **kwargs)))
    except BaseException:
        send.send((False, traceback.format_exc()))
    finally:
        send.close()


def supervised(target, args=(), kwargs=None, *, seconds):
    """Return a worker result, or terminate it without fabricating a sealed result.

    A wall-clock deadline also notices laptop sleep on platforms whose monotonic
    clock pauses during sleep. No evaluated model or tool runs in the supervisor.
    """
    context = multiprocessing.get_context("spawn")
    receive, send = context.Pipe(duplex=False)
    process = context.Process(target=_worker, args=(send, target, args, kwargs or {}))
    mono_end = time.monotonic() + seconds
    wall_end = time.time() + seconds
    process.start()
    send.close()
    try:
        while True:
            if time.monotonic() >= mono_end or time.time() >= wall_end:
                raise TimeoutError(
                    "Trial watchdog deadline exceeded; worker stopped. Infrastructure failure; "
                    "any unsealed bundle is incomplete, not a dungeon outcome."
                )
            if receive.poll(0.1):
                try:
                    ok, payload = receive.recv()
                except EOFError as error:
                    raise RuntimeError("Trial worker exited without a result") from error
                if not ok:
                    raise RuntimeError(f"Trial worker failed:\n{payload}")
                return payload
            if not process.is_alive():
                raise RuntimeError(f"Trial worker exited without a result ({process.exitcode})")
    finally:
        if process.is_alive():
            process.terminate()
        process.join(timeout=2)
        if process.is_alive():
            process.kill()
            process.join(timeout=2)
        receive.close()
