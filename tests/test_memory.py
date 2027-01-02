import pytest
from pydantic import ValidationError

from backend.schemas import SessionChat
from backend.support.contracts import Submission
from evaluation.context import EXAMPLES, check


@pytest.mark.parametrize(("references", "message", "target"), EXAMPLES)
def test_resolved_reference(references, message, target):
    assert check(references, message) == target


@pytest.mark.parametrize(
    "text",
    ["f" * 64, "Bearer demo-credential", "password: example", "0000 0000 0000 0000"],
)
def test_block_credential_shapes(text):
    with pytest.raises(ValidationError):
        SessionChat(message=text)
    with pytest.raises(ValidationError):
        Submission(reason=text, order_id="ORD-1041", confirmed=True)
