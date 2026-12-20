"""Texture targets (measuring doc, "Texture and consistency targets").

Her own words are the target; the family tag only helps. "Aisa hona chahiye" carries no
texture word, so it needs her picture (S13) or her answer, and is never shown as a bare
"like this".
"""

from andaaz.contracts import Label, TextureFamily
from andaaz.rules import labeller_words as words
from andaaz.rules import number_words as numbers
from andaaz.view import RecipeView

AISE_CHOICES = ("soft", "crisp", "thick", "thin", "smooth", "skip")
ENDING_WORDS = (words.TEXTURE_VERBS | words.SHOULD | words.HO | words.LIKE | words.COPULA
                | words.NEGATION | words.AUX | numbers.PARTICLES)


def target_words(view: RecipeView, full_id: str, label: Label) -> tuple[int, ...]:
    """The words that say how it should be: "mulayam" in "mulayam lagna chahiye"."""
    keys = view.keys(full_id)
    return tuple(p for p in label.cue_words if keys[p - 1] not in ENDING_WORDS)


def families_of(keys: list[str]) -> set[str]:
    return {family for family, stems in words.TEXTURE_FAMILIES.items()
            if any(key.startswith(stems) for key in keys)}


def is_bare_aise(view: RecipeView, full_id: str, label: Label) -> bool:
    """ "Aisa ho jaana chahiye": what she means is only in her picture."""
    keys = view.keys(full_id)
    target = [keys[p - 1] for p in target_words(view, full_id, label)]
    return any(key in words.AISE for key in target) and all(key in words.AISE for key in target)


def nearby_texture_words(view: RecipeView, full_id: str) -> str | None:
    """A texture word in the same line or the ones beside it. It may only pre-fill."""
    index = view.index(full_id)
    for near in (index, index - 1, index + 1):
        if not 0 <= near < len(view.ids):
            continue
        heard = view.words(view.ids[near])
        for word, key in zip(heard, view.keys(view.ids[near]), strict=True):
            if families_of([key]):
                return word
    return None


def texture_for_card(
    view: RecipeView, full_id: str, answer: str | None = None, has_her_clip: bool = False
) -> str | None:
    """What the card may say. None: nothing to show yet, so the line is not published."""
    label = view.trusted[full_id]
    if is_bare_aise(view, full_id, label):
        if answer and answer != "skip":
            return answer
        return "like this (her clip)" if has_her_clip else None
    said = " ".join(word.text for word in view.segments[full_id].words_at(
        target_words(view, full_id, label)))
    family = label.texture_family
    if family in {TextureFamily.UNSURE, TextureFamily.NONE}:
        return said
    return f"{said} ({family.value.replace('_', ' ')})"


def texture_on_card(view: RecipeView, full_id: str, answer: str | None = None) -> str | None:
    """What the card says, with her own clip counted where the clips step cut one for this line."""
    return texture_for_card(view, full_id, answer, has_her_clip=full_id in view.settings.aise_clips)
