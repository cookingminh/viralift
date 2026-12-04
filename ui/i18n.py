# Translation/text accessor for the Streamlit UI.
# Display strings live in ui/ui_text.py (UI_TEXT); this module exposes the
# lookup helper _t so callers don't depend on the dict shape directly.
from ui.ui_text import UI_TEXT


def _t(key: str, **kwargs) -> str:
    template = UI_TEXT["en"].get(key, key)
    return template.format(**kwargs) if kwargs else template


def _tn(key: str, n: int, /, **kwargs) -> str:
    """_t for a sentence about `n` things: the text under key + "_one" when
    n is 1 (and that text exists), else the text under key."""
    one = key + "_one"
    return _t(one if n == 1 and one in UI_TEXT["en"] else key, **kwargs)
