import pytest
from training.sft_data import tokenize_row


class Tokenizer:
    def apply_chat_template(self, messages, **kwargs):
        return [1, 2, 3] if kwargs['add_generation_prompt'] else [1, 2, 3, 4, 5]


def test_only_current_completion_receives_loss():
    result = tokenize_row({'prompt': [{'role': 'user', 'content': 'page'}],
                           'completion': [{'role': 'assistant', 'content': 'action'}], 'tools': []}, Tokenizer())
    assert result['labels'] == [-100, -100, -100, 4, 5]
    assert result['input_ids'] == [1, 2, 3, 4, 5]


def test_incompatible_chat_prefix_fails_closed():
    class BadTokenizer(Tokenizer):
        def apply_chat_template(self, messages, **kwargs):
            return [1, 2] if kwargs['add_generation_prompt'] else [1, 9, 3]
    with pytest.raises(ValueError, match='exact generation prefix'):
        tokenize_row({'prompt': [], 'completion': [], 'tools': []}, BadTokenizer())
