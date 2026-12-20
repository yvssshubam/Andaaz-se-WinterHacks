"""How often the model may be asked. Groq allows 100 requests a day for everybody together, so the count
is kept on the recipe in DynamoDB (review_store.take_request), over all its runs and retries."""

from collections.abc import Callable

from andaaz.agent.tools import FIRST_RUN, REPLY_RUN
from andaaz.model_client import ModelUnavailable

MOST_REQUESTS_PER_RUN = {FIRST_RUN: 3, REPLY_RUN: 2}
MOST_REQUESTS_PER_RECIPE = 6
TakeRequest = Callable[[], bool]  # counts one on the recipe. False: there is none left


class RequestBudget:
    def __init__(self, most: int, take_from_recipe: TakeRequest):
        self.most, self.used, self._take_from_recipe = most, 0, take_from_recipe

    def take(self) -> None:
        """Counted before it is sent: a request whose answer never came was still a request."""
        if self.used >= self.most:
            raise ModelUnavailable("this run has used all its requests")
        if not self._take_from_recipe():
            raise ModelUnavailable("this recipe has used all its requests")
        self.used += 1
