"""`call_model`: the only way an agent can reach a model, and it always pays.

The agreed behaviour is in contracts/README.md.
"""

import time

import boto3
from botocore.config import Config
from botocore.exceptions import BotoCoreError, ClientError

from .ledger import MoneyOnHold
from .prices import MODELS, model_cost

# Bedrock answers these without running the model, so trying again costs nothing extra.
SAFE_TO_RETRY = {"ThrottlingException", "ServiceUnavailableException", "ModelNotReadyException"}
ATTEMPTS = 4

# After these, the model certainly did not run. AWS does not say whether it bills other
# errors, such as a model timeout, so those are charged in full.
NEVER_RAN = SAFE_TO_RETRY | {"AccessDeniedException", "ResourceNotFoundException", "ValidationException"}

# Room for the tokens that a model's own chat format adds around the prompt.
FORMAT_TOKENS = 200


class ModelFailed(Exception):
    """Bedrock gave no reply, even after retries."""


def bedrock_client():
    # boto3 must not retry by itself: a repeated call could be billed twice unseen.
    config = Config(connect_timeout=2, read_timeout=30, retries={"total_max_attempts": 1})
    return boto3.client("bedrock-runtime", region_name="us-east-1", config=config)


def most_input_tokens(prompt):
    """More tokens than the prompt can have, since a token covers at least one byte.

    This is about four times too high for English. It only delays or refuses a call
    when an agent is nearly out of money, because the real count is charged afterwards.
    """
    return len(prompt.encode()) + FORMAT_TOKENS


class CallModel:
    """The `call_model` of one job. Afterwards the runner reads its token counts."""

    def __init__(self, bedrock, job, genome, sleep=time.sleep):
        self.bedrock = bedrock
        self.job = job
        self.model = genome["model"]
        self.max_output_tokens = genome["max_output_tokens"]
        self.sleep = sleep
        self.input_tokens = 0
        self.output_tokens = 0

    def __call__(self, prompt):
        most = model_cost(self.model, most_input_tokens(prompt), self.max_output_tokens)
        self._reserve(most)
        try:
            response = self._converse(prompt)
        except ClientError as error:
            code = error.response["Error"]["Code"]
            self.job.settle(most, 0 if code in NEVER_RAN else most)
            raise ModelFailed(code) from error
        except BotoCoreError as error:
            # The connection broke. AWS may still have run and billed the call.
            self.job.settle(most, most)
            raise ModelFailed(type(error).__name__) from error
        used = response["usage"]
        self.input_tokens += used["inputTokens"]
        self.output_tokens += used["outputTokens"]
        self.job.settle(most, model_cost(self.model, used["inputTokens"], used["outputTokens"]))
        blocks = response["output"]["message"]["content"]
        return "".join(block.get("text", "") for block in blocks)  # leaves out reasoning

    def _reserve(self, amount):
        for attempt in range(ATTEMPTS):
            try:
                return self.job.reserve(amount)
            except MoneyOnHold:
                if attempt == ATTEMPTS - 1:
                    raise
            self.sleep(0.25 * 2**attempt)

    def _converse(self, prompt):
        for attempt in range(ATTEMPTS):
            try:
                return self.bedrock.converse(
                    modelId=MODELS[self.model][0],
                    messages=[{"role": "user", "content": [{"text": prompt}]}],
                    inferenceConfig={"maxTokens": self.max_output_tokens, "temperature": 0},
                )
            except ClientError as error:
                if error.response["Error"]["Code"] not in SAFE_TO_RETRY or attempt == ATTEMPTS - 1:
                    raise
            self.sleep(0.25 * 2**attempt)
