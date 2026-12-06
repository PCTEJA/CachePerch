import traceback
from pluggy import Result
def failing_hook():
    raise ValueError("sample")
result = Result.from_call(failing_hook)
traces = []
for _ in range(3):
    try:
        result.get_result()
    except ValueError as exc:
        traces.append(traceback.extract_tb(exc.__traceback__))
assert len(traces) == 3
if not len(traces[0]) == len(traces[1]) == len(traces[2]):
    print("Last traceback from Result.get_result:")
    print("".join(traceback.format_list(traces[-1])))
    raise AssertionError(f"Repeated reads grew traceback: {[len(t) for t in traces]}")
assert all(t[-1].name == "failing_hook" for t in traces)
assert Result.from_call(lambda: 7).get_result() == 7
result.force_result(9)
assert result.get_result() == 9 and result.excinfo is None
fresh = RuntimeError("replacement")
try:
    raise fresh
except RuntimeError:
    original = fresh.__traceback__
    result.force_exception(fresh)
for _ in range(2):
    try:
        result.get_result()
    except RuntimeError as exc:
        assert exc is fresh and exc.__traceback__.tb_next.tb_next is original
    else:
        raise AssertionError("forced exception was not raised")
assert result.excinfo[2] is original
