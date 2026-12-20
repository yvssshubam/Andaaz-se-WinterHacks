"""Finish pipeline, step 1: puts the parts together.

Reads the saved labels of every part she kept, links a cue or a correction at the start of one part
to the end of the part before, and asks the second opinions a move needs. This is the only step of
the finish run that may ask a model (JOINER, SECOND_OPINION). Without one, or without an answer from
it, the same lines become questions.
"""

import logging
import os

import boto3
from andaaz import second_opinion, stages, store
from andaaz.contracts import to_plain
from andaaz.finishing import part_number_of, read_parts
from andaaz.join import join
from andaaz.recipe_items import read_current_meta
from andaaz.saved_parts import SavedRecipe, read_part, settings_for, times_of, to_saved
from andaaz.state import work_out
from andaaz.view import RecipeView

log = logging.getLogger()
log.setLevel(logging.INFO)


class PartsMissing(RuntimeError):
    pass


class Joining:
    def __init__(self, table, s3, bucket: str, join_parts=join, opinion=None):
        self.table, self.s3, self.bucket = table, s3, bucket
        self.join_parts, self.opinion = join_parts, opinion

    def run(self, event: dict) -> dict:
        recipe_id, wanted = event["recipe_id"], set(event["parts"])
        read_current_meta(self.table, recipe_id, event["attempt"])
        items = [item for item in read_parts(self.table, recipe_id) if part_number_of(item) in wanted]
        if {part_number_of(item) for item in items} != wanted:
            raise PartsMissing("a part this run should use is not there any more")
        recipe = SavedRecipe(parts=[], missing_parts=list(event["missing_parts"]))
        for item in items:
            part, held_back, ask_about, again = read_part(self.s3, self.bucket, item)
            recipe.parts.append(part)
            recipe.times.append(times_of(item))
            recipe.her_clips += [str(full_id) for full_id in item.get("aise_clips", [])]
            recipe.held_back += held_back
            recipe.ask_about += ask_about
            recipe.relabelled += [part.part_number] if again else []
        joined = self.join_parts(recipe.parts, recipe.held_back)
        recipe.parts = list(joined.parts)
        recipe.links = to_plain(joined.links)
        recipe.join_model_status = joined.model_status
        recipe.opinions = self._opinions(recipe)
        key = store.recipe_stage_key(recipe_id, "joined")
        stages.write_json(self.s3, self.bucket, key, to_saved(recipe))
        log.info("joined: parts=%d links=%d dropped=%d model=%s opinions=%d", len(recipe.parts),
                 len(joined.links), len(joined.dropped), joined.model_status, len(recipe.opinions))
        return {"joined_key": key, "link_count": len(joined.links)}

    def _opinions(self, recipe: SavedRecipe) -> dict[str, str]:
        """Saved with the recipe, so building it again never asks a model again."""
        view = RecipeView(recipe.parts, settings_for(recipe))
        opinion = self.opinion or second_opinion.from_setting()
        return {full_id: str(answer) for full_id, answer in work_out(view, opinion).timeline.opinions.items()}


_joining = None


def handler(event, context):
    global _joining
    if _joining is None:
        table = boto3.resource("dynamodb").Table(os.environ["TABLE_NAME"])
        _joining = Joining(table, boto3.client("s3"), os.environ["MEDIA_BUCKET"])
    return _joining.run(event)
