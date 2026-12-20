"""Texture targets: the target is in her words, and "aise" is never a bare "like this"."""

from collections.abc import Iterable

from andaaz.checker.view import Issue, Level, RecipeView
from andaaz.contracts import SegmentType, TextureFamily
from andaaz.texture import (
    AISE_CHOICES,
    families_of,
    is_bare_aise,
    nearby_texture_words,
    target_words,
)

NO_FAMILY = frozenset({TextureFamily.UNSURE, TextureFamily.NONE})


def texture(view: RecipeView) -> Iterable[Issue]:
    for full_id, _, label in view.labelled():
        if label.type is not SegmentType.TEXTURE_TARGET or not label.cue_words:
            continue  # label_is_complete reports a target with no words
        target = target_words(view, full_id, label)
        if not target:
            yield view.issue("texture_words_are_hers", Level.FAILED, full_id,
                             "cue_words point only at the ending. Point at the word that says how "
                             "it should be.", label.cue_words)
            continue
        keys = view.keys(full_id)
        hers = families_of([keys[p - 1] for p in target])
        if hers and label.texture_family not in NO_FAMILY and label.texture_family not in hers:
            yield view.issue("texture_family_fits", Level.FAILED, full_id,
                             f"texture_family is {label.texture_family.value}, but her words say "
                             f"{' or '.join(sorted(hers))}. Use that, or unsure.", target)
        elif is_bare_aise(view, full_id, label) and full_id not in view.settings.texture_answers \
                and full_id not in view.settings.aise_clips:
            # Her clip from this moment (S13) answers it. With no clip, always her answer.
            yield view.issue("aise_needs_an_answer", Level.QUESTION, full_id,
                             "You said 'aisa hona chahiye'. What should it be like?", target,
                             nearby_texture_words(view, full_id), choices=AISE_CHOICES,
                             words={"her_words": view.segments[full_id].text})
